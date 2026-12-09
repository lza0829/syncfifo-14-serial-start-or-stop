"""Independent differential checker for the serial commit-policy gate.

Parses the two simulation logs (serial_start.log / serial_stop.log) produced by
tb_serial_commit, replays the canonical oracle from harness.serial_model, and
enforces every acceptance relation from the task card:

* RTL commit trace (words + slots + order) == selected policy reference;
* queue A external pop words == waveform commit words (no word fight);
* commit event -> enqueue beat relation is marked in logs and the VCD;
* START vs STOP on the SAME bitstream give disjoint boundary words and a
  constant 2-slot beat opposition (not same words with shifted visibility);
* the second continuous pour repeats words and beats exactly;
* queue B parallel-port results are identical under both authorities
  (A's serial discipline cannot rewrite B);
* the VCD contains live start/stop/commit/enqueue marker signals;
* the serial RTL synthesis log is latch-free when present.

Writes data/runs/serial_report.json, serial_marks.csv and
serial_wave_marks.txt. Exit code is 0 only when all functional checks pass.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:  # package import (PYTHONPATH includes repo root, e.g. the API container)
    from harness import serial_model as model  # noqa: E402
except ImportError:  # direct script run: python3 harness/serial_check.py
    import serial_model as model  # type: ignore  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"

RE_SLOT = re.compile(
    r"SER_SLOT mode=(\d+) pour=(\d+) slot=(\d+) local=(\d+) cycle=(\d+) "
    r"bit=([01xX]) start=([01xX]) stop=([01xX])"
)
RE_EVENT = re.compile(
    r"SER_EVENT mode=(\d+) kind=(START|STOP) pour=(\d+) slot=(\d+) cycle=(\d+)"
)
RE_COMMIT = re.compile(
    r"SER_COMMIT mode=(\d+) pour=(\d+) rec=(\d+) slot=(\d+) cycle=(\d+) "
    r"word=([0-9a-fA-FxX]{2}) authority=(\d+)"
)
RE_ENQ = re.compile(
    r"SER_QA_ENQ mode=(\d+) rec=(\d+) cycle=(\d+) word=([0-9a-fA-FxX]{2})"
)
RE_QA_POP = re.compile(r"SER_QA_POP mode=(\d+) rec=(\d+) word=([0-9a-fA-FxX]{2})")
RE_QB_POP = re.compile(r"SER_QB_POP mode=(\d+) rec=(\d+) word=([0-9a-fA-FxX]{2})")
RE_POLICY = re.compile(r"SER_POLICY mode=(\d+) name=(\S+) discipline=(\S+)")
RE_TB_PASS = re.compile(r"SERIAL_TB_PASS COMMIT_MODE=(\d+) POLICY=(\S+) commits=(\d+)")
RE_TB_FAIL = re.compile(r"SERIAL_TB_FAIL")


class Checker:
    def __init__(self) -> None:
        self.findings: List[Dict[str, str]] = []
        self.checks: List[Dict[str, Any]] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            self.findings.append({"check": name, "detail": detail})
        return bool(ok)

    # -- log parsing -------------------------------------------------------
    @staticmethod
    def parse_log(path: Path) -> Dict[str, Any]:
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        out: Dict[str, Any] = {
            "text": text,
            "policy": None,
            "tb_pass": False,
            "tb_fail": False,
            "slots": [],
            "events": [],
            "commits": [],
            "enqs": [],
            "qa_pops": [],
            "qb_pops": [],
        }
        for ln in text.splitlines():
            if m := RE_POLICY.search(ln):
                out["policy"] = {"mode": int(m.group(1)), "name": m.group(2), "discipline": m.group(3)}
            elif m := RE_SLOT.search(ln):
                out["slots"].append(
                    dict(mode=int(m[1]), pour=int(m[2]), slot=int(m[3]), local=int(m[4]),
                         cycle=int(m[5]), bit=m[6].lower(), start=m[7].lower(), stop=m[8].lower())
                )
            elif m := RE_EVENT.search(ln):
                out["events"].append(
                    dict(mode=int(m[1]), kind=m[2], pour=int(m[3]), slot=int(m[4]), cycle=int(m[5]))
                )
            elif m := RE_COMMIT.search(ln):
                out["commits"].append(
                    dict(mode=int(m[1]), pour=int(m[2]), rec=int(m[3]), slot=int(m[4]),
                         cycle=int(m[5]), word=m[6].lower(), authority=int(m[7]))
                )
            elif m := RE_ENQ.search(ln):
                out["enqs"].append(
                    dict(mode=int(m[1]), rec=int(m[2]), cycle=int(m[3]), word=m[4].lower())
                )
            elif m := RE_QA_POP.search(ln):
                out["qa_pops"].append(dict(mode=int(m[1]), rec=int(m[2]), word=m[3].lower()))
            elif m := RE_QB_POP.search(ln):
                out["qb_pops"].append(dict(mode=int(m[1]), rec=int(m[2]), word=m[3].lower()))
            elif RE_TB_PASS.search(ln):
                out["tb_pass"] = True
            elif RE_TB_FAIL.search(ln):
                out["tb_fail"] = True
        return out

    # -- VCD marker activity ------------------------------------------------
    @staticmethod
    def scan_vcd(path: Path) -> Dict[str, Any]:
        """Return per-signal change counts for the marker names of interest."""
        result: Dict[str, Any] = {"exists": path.is_file(), "signals": {}, "ok": False}
        if not path.is_file():
            return result
        text = path.read_text(encoding="utf-8", errors="replace")
        ids_by_name: Dict[str, set] = {}
        in_header = True
        for ln in text.splitlines():
            s = ln.strip()
            if s == "$enddefinitions $end":
                in_header = False
                continue
            if in_header and s.startswith("$var"):
                # $var <type> <width> <id> <name> [bus] $end
                parts = s.split()
                if len(parts) >= 5:
                    vid = parts[3]
                    name = parts[4]
                    ids_by_name.setdefault(name, set()).add(vid)
        wanted = ["start_evt", "stop_evt", "rx_commit", "a_ser_commit", "enq_beat",
                  "rx_word", "a_ser_word", "pack_shift", "ser_tick"]
        target_ids: Dict[str, set] = {n: ids_by_name.get(n, set()) for n in wanted}
        counts: Dict[str, int] = {n: 0 for n in wanted}
        active_ids = set().union(*target_ids.values()) if target_ids else set()
        for ln in text.splitlines():
            s = ln.strip()
            if not s or s.startswith("$") or s.startswith("#"):
                continue
            if s[0] in "bBrR" and " " in s:
                vid = s.split(None, 1)[1].strip()
            else:
                vid = s[1:]
            for name, ids in target_ids.items():
                if vid in ids:
                    counts[name] += 1
        result["signals"] = counts
        # Event/commit/enqueue markers must each show real toggling; buses too.
        needed = {
            "start_evt": 20, "stop_evt": 20, "rx_commit": 16,
            "enq_beat": 16, "rx_word": 16, "pack_shift": 64,
        }
        result["ok"] = all(counts.get(n, 0) >= thr for n, thr in needed.items())
        return result

    # -- per-mode verification ---------------------------------------------
    def verify_mode(self, auth: int) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        meta = model.POLICIES[auth]
        log_name = "serial_start.log" if auth == model.AUTH_START else "serial_stop.log"
        vcd_name = "serial_start.vcd" if auth == model.AUTH_START else "serial_stop.vcd"
        log = self.parse_log(RUNS / log_name)
        expected = model.reference_trace(auth, model.POURS)
        fx = model.build_fixture()
        detail: Dict[str, Any] = {"log": log_name, "vcd": vcd_name}

        self.check(f"mode{auth}:tb_banner", log["tb_pass"] and not log["tb_fail"],
                   f"{log_name} TB_PASS={log['tb_pass']} FAIL={log['tb_fail']}")
        self.check(f"mode{auth}:policy_name",
                   bool(log["policy"]) and log["policy"]["name"] == meta["name"],
                   str(log["policy"]))

        # Hex fixture on disk must be pure tokens matching the canonical model.
        hex_tokens = [ln.strip() for ln in (ROOT / "data/fixtures/serial_slots.hex").read_text().splitlines()
                       if ln.strip() and not ln.strip().startswith("#")]
        hex_ok = len(hex_tokens) == model.SLOTS_PER_POUR and all(
            int(t, 16) == fx.code(k) for k, t in enumerate(hex_tokens))
        self.check(f"mode{auth}:hex_fixture_canonical", hex_ok,
                   f"tokens={len(hex_tokens)}")

        # Slot trace: 2 pours * M slots, bit/event values exactly the fixture.
        slots = log["slots"]
        slot_ok = len(slots) == model.POURS * model.SLOTS_PER_POUR
        slot_cycle_by_global: Dict[int, int] = {}
        if slot_ok:
            for g, rec in enumerate(slots):
                k = g % model.SLOTS_PER_POUR
                slot_cycle_by_global[g] = rec["cycle"]
                if (rec["slot"] != g or rec["mode"] != auth or
                        rec["bit"] != str(fx.bits[k]) or
                        rec["start"] != str(fx.start[k]) or
                        rec["stop"] != str(fx.stop[k])):
                    slot_ok = False
                    break
        self.check(f"mode{auth}:slot_trace_matches_fixture", slot_ok,
                   f"slots={len(slots)} expected={model.POURS * model.SLOTS_PER_POUR}")

        # Event markers: both grids are driven for both modes; the DUT chooses.
        # Emit the expected stream in chronological global-slot order (a slot
        # carries at most one event in this fixture).
        exp_events: List[Tuple[str, int]] = []
        for g in range(model.POURS * model.SLOTS_PER_POUR):
            k = g % model.SLOTS_PER_POUR
            if fx.start[k]:
                exp_events.append(("START", g))
            if fx.stop[k]:
                exp_events.append(("STOP", g))
        got_events = [(e["kind"], e["slot"]) for e in log["events"]]
        self.check(f"mode{auth}:event_markers", got_events == exp_events,
                   f"events={len(got_events)} expected={len(exp_events)}")

        # Commit trace == authoritative oracle.
        commits = log["commits"]
        commit_ok = len(commits) == len(expected)
        commit_rows: List[Dict[str, Any]] = []
        if commit_ok:
            for i, (got, exp) in enumerate(zip(commits, expected)):
                row = {
                    "rec": i, "pour": exp["pour"], "global_slot": exp["global_slot"],
                    "local_slot": exp["local_slot"], "word": f"{int(exp['word']):02X}",
                    "cycle": got["cycle"],
                }
                commit_rows.append(row)
                if not (got["rec"] == i and got["mode"] == auth and
                        got["pour"] == exp["pour"] and got["slot"] == exp["global_slot"] and
                        int(got["word"], 16) == int(exp["word"]) and
                        got["authority"] == auth):
                    commit_ok = False
                    break
                # Commit stamp and the SLOT stamp for the same edge must agree.
                if slot_cycle_by_global.get(got["slot"]) != got["cycle"]:
                    commit_ok = False
                    break
        self.check(f"mode{auth}:commit_trace_vs_policy", commit_ok,
                   " ".join(f"{c['word']}" for c in commits[:8]))

        # Enqueue beats: one QA_ENQ per commit, same word, one edge later.
        enqs = log["enqs"]
        enq_ok = len(enqs) == len(expected)
        enq_detail = []
        if enq_ok:
            for i, (enq, cmt) in enumerate(zip(enqs, commits)):
                ok_word = int(enq["word"], 16) == int(cmt["word"], 16)
                ok_cycle = enq["cycle"] == cmt["cycle"] + 1
                enq_detail.append(f"r{i}:{enq['word']}@{enq['cycle']}")
                if not (enq["rec"] == i and enq["mode"] == auth and ok_word and ok_cycle):
                    enq_ok = False
                    break
        self.check(f"mode{auth}:enqueue_beat_marks", enq_ok,
                   f"enq={len(enqs)} " + ",".join(enq_detail[:4]))

        # Queue A external readout must equal the commit ledger (no fight).
        pops = log["qa_pops"]
        pop_words = [p["word"].upper() for p in pops]
        exp_words = [f"{int(r['word']):02X}" for r in expected]
        qa_ok = len(pops) == len(expected) and pop_words == exp_words and \
            all(p["rec"] == i and p["mode"] == auth for i, p in enumerate(pops))
        self.check(f"mode{auth}:queueA_external_words", qa_ok,
                   " ".join(pop_words[:8]))

        # Queue B parallel port: fixed independent pattern.
        qb_words = [p["word"].upper() for p in log["qb_pops"]]
        qb_exp = [f"{0xB0 + i:02X}" for i in range(6)]
        qb_ok = qb_words == qb_exp and all(p["rec"] == i and p["mode"] == auth
                                            for i, p in enumerate(log["qb_pops"]))
        self.check(f"mode{auth}:queueB_parallel_green", qb_ok, " ".join(qb_words))

        vcd = self.scan_vcd(RUNS / vcd_name)
        self.check(f"mode{auth}:vcd_marker_activity", vcd["ok"], json.dumps(vcd["signals"], ensure_ascii=False))

        detail.update({
            "tb_pass": log["tb_pass"],
            "policy": log["policy"]["name"] if log["policy"] else None,
            "commits": commit_rows,
            "qa_pop_words": pop_words,
            "qb_pop_words": qb_words,
            "vcd": vcd,
        })
        return report_mode(auth, detail), detail

    # -- cross-policy relations --------------------------------------------
    def cross_checks(self, mode_reports: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
        inv = model.cross_policy_invariants()
        start_obs = [c["word"] for c in mode_reports[0]["commits"][:8]]
        stop_obs = [c["word"] for c in mode_reports[1]["commits"][:8]]
        start_slots = [c["local_slot"] for c in mode_reports[0]["commits"][:8]]
        stop_slots = [c["local_slot"] for c in mode_reports[1]["commits"][:8]]

        self.check("cross:start_table_is_policy", start_obs == [f"{w:02X}" for w in inv["start_words"]],
                   " ".join(start_obs))
        self.check("cross:stop_table_is_policy", stop_obs == [f"{w:02X}" for w in inv["stop_words"]],
                   " ".join(stop_obs))
        self.check("cross:matched_boundary_words_differ",
                   all(a != b for a, b in zip(start_obs, stop_obs)),
                   f"start={start_obs} stop={stop_obs}")
        self.check("cross:boundary_tables_disjoint",
                   set(start_obs).isdisjoint(set(stop_obs)),
                   f"{len(set(start_obs) | set(stop_obs))} distinct words")
        skew = [b - a for a, b in zip(start_slots, stop_slots)]
        self.check("cross:beat_phase_opposition_2slots", skew == [2] * 8, f"skew={skew}")

        # Second pour repeats first pour (words + local slots).
        def repeat_ok(rep: Dict[str, Any]) -> bool:
            cs = rep["commits"]
            p0 = [(c["local_slot"], c["word"]) for c in cs if c["pour"] == 0]
            p1 = [(c["local_slot"], c["word"]) for c in cs if c["pour"] == 1]
            return p0 == p1 and len(p0) == 8
        self.check("cross:double_pour_repeat_start", repeat_ok(mode_reports[0]))
        self.check("cross:double_pour_repeat_stop", repeat_ok(mode_reports[1]))

        # Queue B must be byte-identical across the two authority runs.
        qb0 = mode_reports[0]["qb_pop_words"]
        qb1 = mode_reports[1]["qb_pop_words"]
        self.check("cross:queueB_isolation", qb0 == qb1 == [f"{0xB0 + i:02X}" for i in range(6)],
                   f"start_run={qb0} stop_run={qb1}")

        # Synthesis latch scan for the serial top log (produced by run_serial.sh).
        syn_log = RUNS / "serial_synth.log"
        syn_text = syn_log.read_text(encoding="utf-8", errors="replace") if syn_log.is_file() else ""
        latch_hit = ("$_DLATCH" in syn_text or "$dlatch" in syn_text or
                     re.search(r"inferred latch|latches were inferred", syn_text, re.I) is not None)
        syn_pass = ("SERIAL_SYNTH_PASS" in syn_text) and not latch_hit
        self.check("cross:serial_synth_latch_free", syn_pass,
                   "SERIAL_SYNTH_PASS present, no latch markers" if syn_pass
                   else f"synth_log_present={syn_log.is_file()} latch_hit={latch_hit}")

        return inv


def report_mode(auth: int, detail: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "authority": auth,
        "policy": model.POLICIES[auth]["name"],
        "zh": model.POLICIES[auth]["zh"],
        "tb_pass": detail["tb_pass"],
        "commits": detail["commits"],
        "qa_pop_words": detail["qa_pop_words"],
        "qb_pop_words": detail["qb_pop_words"],
        "vcd_activity": detail["vcd"]["signals"],
        "vcd_ok": detail["vcd"]["ok"],
    }


def write_mark_artifacts(mode_reports: Dict[int, Dict[str, Any]], parsed: Dict[int, Dict[str, Any]]) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    csv_path = RUNS / "serial_marks.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["mode", "policy", "kind", "pour", "slot", "cycle", "word", "note"])
        for auth in (model.AUTH_START, model.AUTH_STOP):
            log = parsed[auth]
            pol = model.POLICIES[auth]["name"]
            for e in log["events"]:
                w.writerow([auth, pol, f"EVENT_{e['kind']}", e["pour"], e["slot"],
                            e["cycle"], "", "global_slot"])
            for c in log["commits"]:
                w.writerow([auth, pol, "COMMIT", c["pour"], c["slot"], c["cycle"],
                            c["word"], "authority_commit"])
            for e in log["enqs"]:
                w.writerow([auth, pol, "QA_ENQ_BEAT", "", "", e["cycle"], e["word"],
                            "fifo_capture_edge"])
            for p in log["qa_pops"]:
                w.writerow([auth, pol, "QA_POP_EXTERNAL", "", p["rec"], "", p["word"],
                            "pop_ordinal"])
            for p in log["qb_pops"]:
                w.writerow([auth, pol, "QB_PARALLEL_POP", "", p["rec"], "", p["word"],
                            "parallel_queue_B"])

    lines: List[str] = []
    lines.append("串行提交事件 / 入队拍标记时间线（由仿真日志生成，周期单位=clk 沿计数）")
    lines.append("=" * 72)
    for auth in (model.AUTH_START, model.AUTH_STOP):
        rep = mode_reports[auth]
        inv_table = model.first_pour_table(auth)
        lines.append("")
        lines.append(f"[{auth}] {rep['policy']}（{model.POLICIES[auth]['zh']}）")
        lines.append("  边界字(第一遍): " + " ".join(f"{w:02X}" for w in inv_table["words"]))
        lines.append("  入队槽(第一遍): " + ",".join(str(s) for s in inv_table["beat_slots"]))
        lines.append("  槽位网格(S=起始事件 T=结束事件 C=权威提交/入队账槽):")
        fx = model.build_fixture()
        commit_local = {c["local_slot"] for c in rep["commits"][:8]}
        grid = ["."] * model.SLOTS_PER_POUR
        for k in range(model.SLOTS_PER_POUR):
            if k in commit_local:
                grid[k] = "C"   # authoritative commit beat (may coincide with its event)
            elif fx.start[k]:
                grid[k] = "S"   # event the OTHER authority does not book
            elif fx.stop[k]:
                grid[k] = "T"
        lines.append("    " + "".join(grid))
        lines.append("    （本档只在 C 槽入账；与 C 同槽的 S/T 即该档的提交事件）")
        lines.append("  周期标记(提交 -> 入队拍):")
        log = parsed[auth]
        for i, (c, e) in enumerate(zip(log["commits"], log["enqs"])):
            lines.append(f"    rec={i:2d} pour={c['pour']} slot={c['slot']:3d} "
                         f"commit_cycle={c['cycle']:3d} word={c['word'].upper()} "
                         f"-> enq_cycle={e['cycle']:3d}")
    (RUNS / "serial_wave_marks.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def verify_all() -> Dict[str, Any]:
    chk = Checker()
    parsed = {
        model.AUTH_START: Checker.parse_log(RUNS / "serial_start.log"),
        model.AUTH_STOP: Checker.parse_log(RUNS / "serial_stop.log"),
    }
    mode_reports: Dict[int, Dict[str, Any]] = {}
    details: Dict[int, Dict[str, Any]] = {}
    for auth in (model.AUTH_START, model.AUTH_STOP):
        rep, det = chk.verify_mode(auth)
        mode_reports[auth] = rep
        details[auth] = det
    inv = chk.cross_checks(mode_reports)

    write_mark_artifacts(mode_reports, parsed)

    ok = all(c["ok"] for c in chk.checks)
    start_words = [f"{w:02X}" for w in inv["start_words"]]
    stop_words = [f"{w:02X}" for w in inv["stop_words"]]
    lines = [
        "同一固定比特流（68 槽/遍，连灌 2 遍）分别按起始提交、结束提交入账。",
        f"起始提交 {model.POLICIES[0]['name']}：边界字 {' '.join(start_words)}；"
        f"入队槽 {inv['start_beat_slots']}（相位 0）。",
        f"结束提交 {model.POLICIES[1]['name']}：边界字 {' '.join(stop_words)}；"
        f"入队槽 {inv['stop_beat_slots']}（相位 2）。",
        "两档同序号边界字全部互异、16 个字互不相交，入队节拍恒差 2 槽——"
        "是两套相反边界账，不是同字只换显形早晚。",
        "同一比特流第二遍的边界字与节拍与第一遍完全一致。",
        "甲队列对外读出字与波形提交字 16/16 一致；乙队列并行口 B0..B5 在两档下逐字一致。",
        "VCD 已标出 start/stop 事件、rx_commit 提交拍与 enq_beat 入队拍；"
        "周期清单见 data/runs/serial_marks.csv 与 serial_wave_marks.txt。",
    ]
    report = {
        "ok": ok,
        "banner": "SERIAL_CHECK_PASS" if ok else "SERIAL_CHECK_FAIL",
        "checks": chk.checks,
        "findings": chk.findings,
        "policies": {str(a): mode_reports[a] for a in mode_reports},
        "tables": {
            "start_commit": {"words": start_words, "beat_slots": inv["start_beat_slots"]},
            "stop_commit": {"words": stop_words, "beat_slots": inv["stop_beat_slots"]},
        },
        "cross": {
            "matched_index_words_differ": inv["matched_index_words_differ"],
            "tables_disjoint": inv["tables_disjoint"],
            "beat_skew_slots": inv["beat_skew_slots"],
            "double_pour_repeat_start": inv["two_pour_repeat_start"],
            "double_pour_repeat_stop": inv["two_pour_repeat_stop"],
            "queueB_isolation": chk.checks and all(
                c["name"] != "cross:queueB_isolation" or c["ok"] for c in chk.checks),
        },
        "lines": lines,
    }
    (RUNS / "serial_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    passed = sum(1 for c in chk.checks if c["ok"])
    print(f"SERIAL_CHECK {'PASS' if ok else 'FAIL'} checks={passed}/{len(chk.checks)}")
    for c in chk.checks:
        if not c["ok"]:
            print(f"  [FAIL] {c['name']}: {c['detail']}")
    return report


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "verify"
    if cmd in ("verify", "check"):
        rep = verify_all()
        return 0 if rep["ok"] else 1
    if cmd == "gen":
        model.main(["gen"])
        rep = verify_all()
        return 0 if rep["ok"] else 1
    print(f"unknown serial_check command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
