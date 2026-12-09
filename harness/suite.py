"""Multi-goal gate: wave sim pass AND synth latch-free AND scoreboard/lamps agree."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import List

from harness import level_table, synth_parse, wave_parse

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
SERIAL_REPORT = RUNS / "serial_report.json"


def _run(script: str) -> tuple[bool, str]:
    path = ROOT / "scripts" / script
    RUNS.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["sh", str(path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    text = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    return proc.returncode == 0, text


def run_simulation() -> dict:
    ok, log = _run("run_sim.sh")
    lines = [ln for ln in log.splitlines() if ln.strip()][-14:]
    serial_banner = "SERIAL_SUITE_PASS" in log
    return {
        "title": "波形节选",
        "summary": "六组激励、水位刻度与串行提交双档对拍均通过" if ok else "波形节选未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["主激励", "通过" if ok else "失败"],
                ["水位刻度激励", "通过" if ok else "失败"],
                ["串行提交双档对拍", "通过" if serial_banner else "未检出横幅"],
                ["标记", wave_parse.sim_banner()],
            ],
        },
        "ok": ok and serial_banner,
        "log": log,
    }


def run_synth() -> dict:
    ok, log = _run("run_synth.sh")
    status = synth_parse.synth_status()
    # Prefer live log when just ran
    latch_hit = synth_parse.latch_hit(log) if log else status["latch_hit"]
    ok = ok and (not latch_hit) and ("SYNTH_PASS" in log)
    lines = [ln for ln in log.splitlines() if ln.strip()][-12:] or status["lines"]
    return {
        "title": "综合体检",
        "summary": "未发现锁存器痕迹" if ok else "综合体检未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["综合脚本", "通过" if ok else "失败"],
                ["锁存器痕迹", "有" if latch_hit else "无"],
            ],
        },
        "ok": ok,
        "log": log,
    }


def scoreboard_view() -> dict:
    rows = wave_parse.scenario_rows()
    ok = all(r[2] == "过" for r in rows) if rows else False
    banner = wave_parse.sim_banner()
    return {
        "title": "读写对拍",
        "summary": "激励与期望队列对齐" if ok else "尚未通过对拍（请先跑波形节选）",
        "lines": [
            "对拍内容覆盖顺序灌排、交替读写、空读满写、中途复位、阈值灯位与同拍读写。",
            f"最近仿真标记：{banner}",
        ],
        "table": {"headers": ["序号", "用例", "状态"], "rows": rows},
        "ok": ok,
    }


def flags_view() -> dict:
    ok = level_table.marks_ok()
    return {
        "title": "满空灯位",
        "summary": "满/空/将满/将空与水位自洽" if ok else "灯位尚未由仿真确认",
        "lines": [
            "满灯：水位到顶时应亮，不能再写入。",
            "空灯：水位归零时应亮，不能再读出。",
            "将满/将空：按阈值点亮，主激励与刻度激励都会走一遍。",
        ],
        "table": {
            "headers": ["灯位", "含义"],
            "rows": [
                ["满", "不能再写入"],
                ["空", "不能再读出"],
                ["将满", "水位高于或等于阈值"],
                ["将空", "水位低于或等于阈值"],
            ],
        },
        "ok": ok,
    }


def level_view() -> dict:
    rows = level_table.truth_rows()
    ok = level_table.marks_ok() and bool(rows)
    return {
        "title": "水位刻度",
        "summary": f"对照表共 {len(rows)} 档水位" if rows else "缺少水位对照表",
        "lines": [
            "刻度从空到满逐档列出空灯、将空、将满、满灯的期望。",
            "跑完波形节选后，刻度激励会核对这些期望。",
        ],
        "table": {
            "headers": ["水位", "空", "将空", "将满", "满"],
            "rows": rows,
        },
        "ok": ok,
    }


def catalog_view() -> dict:
    rtl = sorted((ROOT / "rtl").glob("*.v"))
    hdr = sorted((ROOT / "rtl").glob("*.vh"))
    tb = sorted((ROOT / "tb").glob("*.v"))
    rows = (
        [[p.name, "器件"] for p in rtl]
        + [[p.name, "参数头"] for p in hdr]
        + [[p.name, "激励"] for p in tb]
    )
    return {
        "title": "器件一览",
        "summary": f"共 {len(rtl)} 个器件、{len(hdr)} 个参数头、{len(tb)} 套激励",
        "lines": [f"{name}（{kind}）" for name, kind in rows],
        "table": {"headers": ["文件", "类别"], "rows": rows},
        "ok": len(rtl) >= 4 and len(tb) >= 2,
    }


def contrast_view() -> dict:
    return {
        "title": "对照说明",
        "summary": "仿真过不等于综合过；两边都要绿才算多项总评完成",
        "lines": [
            "只跑波形、不跑综合：锁存器问题不会暴露。",
            "只跑综合、不跑波形：读写对拍与满空灯位无法核。",
            "多项总评要求：波形节选、综合体检、读写对拍、满空灯位同时通过。",
        ],
        "table": {
            "headers": ["只做一半", "后果"],
            "rows": [
                ["只仿真", "可能漏掉锁存器"],
                ["只综合", "可能漏掉功能对拍"],
                ["不看水位刻度", "阈值灯位可能漂"],
            ],
        },
        "ok": True,
    }


def _cn_bool(v: object) -> str:
    return "是" if bool(v) else "否"


def serial_view() -> dict:
    """Serial start-commit vs stop-commit differential gate view.

    Reads the machine report written by harness/serial_check.py. The report is
    produced by scripts/run_serial.sh (also invoked from run_sim.sh).
    """
    if not SERIAL_REPORT.exists():
        return {
            "title": "串行提交对拍",
            "summary": "尚未运行串行对拍（点“重跑串行对拍”，或执行 scripts/run_serial.sh）",
            "lines": [
                "同一固定比特流（68 槽/遍，连灌 2 遍）从串行口灌入，并行整字口本题不动。",
                "起始提交：起始事件锚定其后 8 个比特窗，窗满即按该账入队，结束事件不得改账。",
                "结束提交：只有结束事件成立才把窗前 8 比特拼字入队，起始事件不得提前入账。",
                "两档边界字与入队节拍必须互斥相反；跑完后这里给出两张表、节拍偏移与隔离结论。",
            ],
            "table": {
                "headers": ["提交权威", "边界字（第一遍）", "入队槽位"],
                "rows": [
                    ["起始提交 serial_start_commit",
                     "A5 5A C3 3C F0 0F 96 69",
                     "8,16,24,32,40,48,56,64（相位 0）"],
                    ["结束提交 serial_stop_commit",
                     "52 AD 61 1E F8 07 CB 34",
                     "10,18,26,34,42,50,58,66（相位 2）"],
                ],
            },
            "ok": False,
        }

    rep = json.loads(SERIAL_REPORT.read_text(encoding="utf-8"))
    tables = rep.get("tables") or {}
    policies = rep.get("policies") or {}
    cross = rep.get("cross") or {}
    checks = rep.get("checks") or []
    passed = sum(1 for c in checks if c.get("ok"))
    total = len(checks)

    rows: List[List[str]] = []
    for auth_key, pol_key, label in (
        ("start_commit", "0", "起始提交 serial_start_commit"),
        ("stop_commit", "1", "结束提交 serial_stop_commit"),
    ):
        tab = tables.get(auth_key) or {}
        pol = policies.get(pol_key) or {}
        words = " ".join(tab.get("words") or [])
        beats = ",".join(str(s) for s in (tab.get("beat_slots") or []))
        qa_words = " ".join(pol.get("qa_pop_words") or [])
        rows.append([
            label,
            words,
            f"{beats}（相位{'0' if auth_key == 'start_commit' else '2'}）",
            f"队列甲对外读出两遍共 {len(pol.get('qa_pop_words') or [])} 字：{qa_words}",
        ])

    skew = cross.get("beat_skew_slots") or []
    lines = list(rep.get("lines") or [])
    lines.append(
        f"机器检查 {passed}/{total} 通过（横幅 {rep.get('banner', '?')}）；"
        f" findings={len(rep.get('findings') or [])}。"
    )
    if cross:
        lines.append(
            "跨档不变量：同序号边界字全部互异="
            f"{_cn_bool(cross.get('matched_index_words_differ'))}，"
            f"两表 16 字互不相交={_cn_bool(cross.get('tables_disjoint'))}，"
            f"逐拍偏移槽={skew}，"
            f"双遍重复（起/结）={_cn_bool(cross.get('double_pour_repeat_start'))}/"
            f"{_cn_bool(cross.get('double_pour_repeat_stop'))}，"
            f"乙队列并行口隔离={_cn_bool(cross.get('queueB_isolation'))}。"
        )
    lines.append(
        "波形标记：data/runs/serial_start.vcd 与 serial_stop.vcd 标出 start/stop 事件、"
        "rx_commit 提交拍与 enq_beat 入队拍；逐拍台账见 data/runs/serial_marks.csv、"
        "serial_wave_marks.txt；综合无锁存见 data/runs/serial_synth.log。"
    )

    check_report = "串行提交对拍检查清单\n" + "\n".join(
        f"[{'过' if c.get('ok') else '否'}] {c.get('name', '')} — {c.get('detail', '')}"
        for c in checks
    )

    ok = bool(rep.get("ok")) and passed == total and not rep.get("findings")
    return {
        "title": "串行提交对拍",
        "summary": (
            f"双档边界字互斥、节拍恒差 2 槽；{passed}/{total} 项机器检查通过"
            if ok else f"串行对拍存在未通过项（{passed}/{total}），请看检查清单"
        ),
        "lines": lines,
        "table": {
            "headers": ["提交权威（纪律）", "两套边界字（第一遍 8 字）",
                        "入队节拍槽位（第一遍）", "队列甲对外读出（连灌两遍）"],
            "rows": rows,
        },
        "report": check_report,
        "ok": ok,
    }


def run_serial_gate() -> dict:
    """Run scripts/run_serial.sh end-to-end and return the fresh serial view."""
    ok, log = _run("run_serial.sh")
    view = serial_view()
    view["ok"] = bool(ok and view.get("ok"))
    if not ok:
        tail = [ln for ln in log.splitlines() if ln.strip()][-10:]
        view["summary"] = "串行提交对拍脚本运行失败，请看下方日志末尾"
        view["lines"] = list(view.get("lines") or []) + ["—— 脚本输出末尾 ——"] + tail
    return view


def run_suite() -> dict:
    sim = run_simulation()
    syn = run_synth()
    board = scoreboard_view()
    flags = flags_view()
    levels = level_view()
    serial = serial_view()
    parts: List[str] = [
        f"波形节选：{'过' if sim['ok'] else '否'}",
        f"综合体检：{'过' if syn['ok'] else '否'}",
        f"读写对拍：{'过' if board['ok'] else '否'}",
        f"满空灯位：{'过' if flags['ok'] else '否'}",
        f"水位刻度：{'过' if levels['ok'] else '否'}",
        f"串行提交对拍：{'过' if serial['ok'] else '否'}",
    ]
    ok = bool(
        sim["ok"] and syn["ok"] and board["ok"] and flags["ok"]
        and levels["ok"] and serial["ok"]
    )
    return {
        "title": "合取总评",
        "summary": "全部通过" if ok else "未全部通过",
        "lines": parts,
        "report": "多项总评报告\n" + "\n".join(parts) + ("\n总评：通过" if ok else "\n总评：未通过"),
        "table": {
            "headers": ["门禁", "结果"],
            "rows": [[a.split("：")[0], a.split("：")[1]] for a in parts],
        },
        "ok": ok,
    }
