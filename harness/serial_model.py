"""Canonical serial-bit fixture and the two commit-authority reference ledgers.

The same fixed bit string is poured through the serial port under two mutually
exclusive accounting disciplines:

* authority=0 ``serial_start_commit`` (起始提交): a START event anchors an
  8-bit window made of the *following* slots. The word is committed when the
  eighth post-start bit is sampled; a STOP event never amends the account.
* authority=1 ``serial_stop_commit`` (结束提交): bits roll through an 8-deep
  window; only a STOP event commits the eight slots *preceding* it. A START
  event never books an entry early.

The fixture places the START event grid on slot phase 0 (period 8) and the
STOP grid on phase 2 (period 8) over one continuous bit string. Because the
two authorities anchor different windows, the same bits produce two disjoint
boundary-word tables whose enqueue beats are a fixed 2-slot phase opposition.
Flipping ``authority`` and re-pouring swaps both tables and beats together.

This module is the independent oracle used by ``harness/serial_check.py`` and
the generator for the Verilog fixture / per-policy expected traces. It uses
only the Python standard library so it runs under ``python3 -I``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Dict, Any

ROOT = Path(__file__).resolve().parents[1]
FIXT = ROOT / "data" / "fixtures"
POLICY_ROOT = ROOT / "harness" / "policies"

DATA_W = 8
SLOTS_PER_POUR = 68
POURS = 2

# Event grids (local slot index within one pour).
START_FIRST = 0
START_PERIOD = 8
START_COUNT = 8
STOP_FIRST = 10          # phase 2 relative to the START grid (10 mod 8 == 2)
STOP_PERIOD = 8
STOP_COUNT = 8

# The START-anchored windows partition slots 1..64 into eight LSB-first bytes.
# Complement-pair pattern keeps the fixed fixture readable on a waveform.
START_WORDS = [0xA5, 0x5A, 0xC3, 0x3C, 0xF0, 0x0F, 0x96, 0x69]

AUTH_START = 0
AUTH_STOP = 1

POLICIES: Dict[int, Dict[str, Any]] = {
    AUTH_START: {
        "authority": AUTH_START,
        "name": "serial_start_commit",
        "zh": "起始提交",
        "src": "START",
        "dir": "serial_start_commit",
        "rule": (
            "起始事件成立即锚定其后的 8 个比特窗；第 8 个后置比特采样时拼字入队，"
            "结束事件不得改这笔账。"
        ),
        "beat_phase_mod8": 0,
        "skew_to_other": -2,
    },
    AUTH_STOP: {
        "authority": AUTH_STOP,
        "name": "serial_stop_commit",
        "zh": "结束提交",
        "src": "STOP",
        "dir": "serial_stop_commit",
        "rule": (
            "比特滚动进入 8 深窗；只有结束事件成立时，才把该结束槽之前的 8 个槽"
            "拼成字节入队；起始事件不得提前入账。"
        ),
        "beat_phase_mod8": 2,
        "skew_to_other": 2,
    },
}


@dataclass(frozen=True)
class Fixture:
    bits: List[int]
    start: List[int]
    stop: List[int]

    def code(self, k: int) -> int:
        """Pack one slot for the TB ``$readmemh`` byte: {start[2],stop[1],bit[0]}."""
        return ((self.start[k] & 1) << 2) | ((self.stop[k] & 1) << 1) | (self.bits[k] & 1)


def build_fixture() -> Fixture:
    """Construct the one fixed bit string shared by both authorities."""
    m = SLOTS_PER_POUR
    bits = [0] * m
    start = [0] * m
    stop = [0] * m

    for j in range(START_COUNT):
        start[START_FIRST + j * START_PERIOD] = 1
    for l in range(STOP_COUNT):
        stop[STOP_FIRST + l * STOP_PERIOD] = 1

    # START window j: start slot 8j anchors slots 8j+1..8j+8, LSB first.
    for j, word in enumerate(START_WORDS):
        for b in range(DATA_W):
            bits[START_FIRST + j * START_PERIOD + 1 + b] = (word >> b) & 1

    # Slot 0 is the first START marker slot (its own bit is outside the window);
    # all otherwise-unused tail slots stay zero. These zero bits still flow
    # through the STOP rolling window and are accounted for by the reference.
    bits[0] = 0
    return Fixture(bits=bits, start=start, stop=stop)


def _shift_lsb(acc: int, b: int) -> int:
    """RTL ``{ser_bit, pack_shift[DATA_W-1:1]}`` for LSB-first assembly."""
    return ((b & 1) << (DATA_W - 1)) | ((acc >> 1) & ((1 << (DATA_W - 1)) - 1))


def reference_trace(authority: int, pours: int = POURS, fx: Fixture | None = None) -> List[Dict[str, int | str]]:
    """Edge-accurate mirror of ``serial_commit_rx`` for the chosen authority.

    Returns one record per enqueue commit in chronological order. Each record
    carries ``pour`` (0-based), ``local_slot`` (within the 68-slot pattern),
    ``global_slot`` (continuous slot index across repeated pours), ``word``
    and ``src``. The same pattern is re-driven back-to-back with no reset.
    """
    if authority not in POLICIES:
        raise ValueError(f"unknown authority={authority}")
    fx = fx or build_fixture()
    m = SLOTS_PER_POUR
    records: List[Dict[str, int | str]] = []

    for pour in range(pours):
        offset = pour * m
        if authority == AUTH_START:
            pack = 0
            cnt = 0
            for k in range(m):
                b = fx.bits[k]
                is_start = fx.start[k] == 1
                if is_start:
                    # Dual-role edge: the previous start-anchored window's 8th
                    # bit may be this same slot. Close that account with the bit
                    # sampled now, then re-anchor and exclude this marker slot
                    # from the new window.
                    if cnt == 7:
                        word = _shift_lsb(pack, b)
                        records.append(_rec(pour, k, offset + k, word, POLICIES[AUTH_START]["src"]))
                    pack = 0
                    cnt = 0
                elif cnt < 8:
                    pack = _shift_lsb(pack, b)
                    cnt += 1
                    if cnt == 8:
                        records.append(_rec(pour, k, offset + k, pack, POLICIES[AUTH_START]["src"]))
                        cnt = 8
        else:
            pack = 0
            for k in range(m):
                b = fx.bits[k]
                if fx.stop[k] == 1:
                    # pack is the window of the eight slots BEFORE this stop
                    # slot (the shift below only takes effect after commit).
                    records.append(_rec(pour, k, offset + k, pack & 0xFF, POLICIES[AUTH_STOP]["src"]))
                pack = _shift_lsb(pack, b)

    return records


def _rec(pour: int, local_slot: int, global_slot: int, word: int, src: str) -> Dict[str, int | str]:
    return {
        "pour": pour,
        "local_slot": local_slot,
        "global_slot": global_slot,
        "word": word & 0xFF,
        "src": src,
    }


def first_pour_table(authority: int) -> Dict[str, List[int]]:
    recs = [r for r in reference_trace(authority, 1) if r["pour"] == 0]
    return {
        "words": [int(r["word"]) for r in recs],
        "beat_slots": [int(r["local_slot"]) for r in recs],
    }


def cross_policy_invariants() -> Dict[str, Any]:
    """The acceptance relations the differential gate must enforce."""
    s = first_pour_table(AUTH_START)
    t = first_pour_table(AUTH_STOP)
    matched_diff = [a != b for a, b in zip(s["words"], t["words"])]
    beat_skew = [tb - sb for sb, tb in zip(s["beat_slots"], t["beat_slots"])]
    return {
        "start_words": s["words"],
        "stop_words": t["words"],
        "start_beat_slots": s["beat_slots"],
        "stop_beat_slots": t["beat_slots"],
        "matched_index_words_differ": all(matched_diff),
        "sequences_differ": s["words"] != t["words"],
        "tables_disjoint": set(s["words"]).isdisjoint(set(t["words"])),
        "beat_skew_slots": beat_skew,
        "beat_skew_constant_2": beat_skew == [2] * len(beat_skew),
        "two_pour_repeat_start": _repeat_ok(AUTH_START),
        "two_pour_repeat_stop": _repeat_ok(AUTH_STOP),
    }


def _repeat_ok(authority: int) -> bool:
    recs = reference_trace(authority, POURS)
    half = len(recs) // 2
    p0 = [(r["local_slot"], r["word"]) for r in recs[:half]]
    p1 = [(r["local_slot"], r["word"]) for r in recs[half:]]
    return p0 == p1


def write_generated_artifacts() -> Dict[str, Path]:
    """Emit the Verilog hex fixture, human-readable table and policy traces."""
    FIXT.mkdir(parents=True, exist_ok=True)
    fx = build_fixture()
    written: Dict[str, Path] = {}

    hex_path = FIXT / "serial_slots.hex"
    # Pure hex tokens only (one slot code per line) so $readmemh is portable.
    hex_path.write_text(
        "\n".join(f"{fx.code(k):02X}" for k in range(SLOTS_PER_POUR)) + "\n",
        encoding="utf-8",
    )
    written["hex"] = hex_path

    txt_path = FIXT / "serial_bitstream.txt"
    inv = cross_policy_invariants()
    lines = [
        "# 串行固定比特流夹具（两档提交权威共用同一串比特）",
        f"# 每灌 {SLOTS_PER_POUR} 个比特槽为一遍，TB 连灌 {POURS} 遍（中间不复位）。",
        "# 编码列：slot 槽号 bit 本槽比特 start 起始事件 stop 结束事件 code(hex)",
        "# 起始事件槽：" + ",".join(str(START_FIRST + j * START_PERIOD) for j in range(START_COUNT)),
        "# 结束事件槽：" + ",".join(str(STOP_FIRST + l * STOP_PERIOD) for l in range(STOP_COUNT)),
        "# 起始提交边界字：" + " ".join(f"{w:02X}" for w in inv["start_words"]),
        "# 起始提交入队槽：" + ",".join(str(k) for k in inv["start_beat_slots"]),
        "# 结束提交边界字：" + " ".join(f"{w:02X}" for w in inv["stop_words"]),
        "# 结束提交入队槽：" + ",".join(str(k) for k in inv["stop_beat_slots"]),
        "# 两档同序号边界字互异、字表不相交、节拍恒差 2 槽。",
        "slot bit start stop code",
    ]
    for k in range(SLOTS_PER_POUR):
        lines.append(
            f"{k:4d} {fx.bits[k]}    {fx.start[k]}      {fx.stop[k]}      {fx.code(k):02X}"
        )
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    written["txt"] = txt_path

    tables_path = FIXT / "serial_policy_tables.txt"
    tables_path.write_text(
        "串行提交两档台账（同一比特流）\n"
        f"起始提交 serial_start_commit : words={' '.join(f'{w:02X}' for w in inv['start_words'])} "
        f"beats={inv['start_beat_slots']}\n"
        f"结束提交 serial_stop_commit  : words={' '.join(f'{w:02X}' for w in inv['stop_words'])} "
        f"beats={inv['stop_beat_slots']}\n"
        f"matched-differ={inv['matched_index_words_differ']} disjoint={inv['tables_disjoint']} "
        f"skew={inv['beat_skew_slots']}\n",
        encoding="utf-8",
    )
    written["tables"] = tables_path

    for auth, meta in POLICIES.items():
        recs = reference_trace(auth, POURS, fx)
        fp = POLICY_ROOT / meta["dir"] / "expected_trace.json"
        fp.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "policy": meta["name"],
            "zh": meta["zh"],
            "authority": auth,
            "src_label": meta["src"],
            "rule": meta["rule"],
            "fixture_hex": "data/fixtures/serial_slots.hex",
            "fixture_txt": "data/fixtures/serial_bitstream.txt",
            "slots_per_pour": SLOTS_PER_POUR,
            "pours": POURS,
            "beat_phase_mod8": meta["beat_phase_mod8"],
            "boundary_words_first_pour": first_pour_table(auth)["words"],
            "beat_local_slots_first_pour": first_pour_table(auth)["beat_slots"],
            "records": recs,
        }
        fp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written[meta["dir"]] = fp

    return written


def load_expected(authority: int) -> Dict[str, Any]:
    meta = POLICIES[authority]
    path = POLICY_ROOT / meta["dir"] / "expected_trace.json"
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: List[str] | None = None) -> int:
    import sys

    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "gen"
    if cmd == "gen":
        written = write_generated_artifacts()
        for key, path in written.items():
            print(f"SERIAL_GEN {key} -> {path.relative_to(ROOT)}")
        inv = cross_policy_invariants()
        print(
            "SERIAL_MODEL_TABLES start="
            + " ".join(f"{w:02X}" for w in inv["start_words"])
            + " stop="
            + " ".join(f"{w:02X}" for w in inv["stop_words"])
        )
        ok = (
            inv["matched_index_words_differ"]
            and inv["sequences_differ"]
            and inv["tables_disjoint"]
            and inv["beat_skew_constant_2"]
            and inv["two_pour_repeat_start"]
            and inv["two_pour_repeat_stop"]
        )
        print("SERIAL_MODEL_INVARIANTS", "OK" if ok else "FAIL")
        return 0 if ok else 1
    if cmd == "tables":
        print(json.dumps(cross_policy_invariants(), ensure_ascii=False, indent=2))
        return 0
    print(f"unknown command: {cmd}", file=__import__("sys").stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
