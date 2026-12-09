"""Multi-goal gate: wave sim pass AND synth latch-free AND scoreboard/lamps agree."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List

from harness import level_table, synth_parse, wave_parse

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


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
    return {
        "title": "波形节选",
        "summary": "六组激励与水位刻度激励均通过" if ok else "波形节选未通过",
        "lines": lines or ["（无输出）"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["主激励", "通过" if ok else "失败"],
                ["水位刻度激励", "通过" if ok else "失败"],
                ["标记", wave_parse.sim_banner()],
            ],
        },
        "ok": ok,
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


def run_suite() -> dict:
    sim = run_simulation()
    syn = run_synth()
    board = scoreboard_view()
    flags = flags_view()
    levels = level_view()
    parts: List[str] = [
        f"波形节选：{'过' if sim['ok'] else '否'}",
        f"综合体检：{'过' if syn['ok'] else '否'}",
        f"读写对拍：{'过' if board['ok'] else '否'}",
        f"满空灯位：{'过' if flags['ok'] else '否'}",
        f"水位刻度：{'过' if levels['ok'] else '否'}",
    ]
    ok = bool(sim["ok"] and syn["ok"] and board["ok"] and flags["ok"] and levels["ok"])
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
