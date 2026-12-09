"""Load fixture truth table for occupancy lamps."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"
RUNS = ROOT / "data" / "runs"


def truth_rows() -> list[list[str]]:
    path = FIX / "level_truth.txt"
    rows: list[list[str]] = []
    if not path.is_file():
        return rows
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split()
        if len(parts) != 5:
            continue
        level, empty, ae, af, full = parts
        rows.append([level, empty, ae, af, full])
    return rows


def marks_ok() -> bool:
    marks = RUNS / "marks.log"
    text = marks.read_text(encoding="utf-8", errors="replace") if marks.is_file() else ""
    sim = RUNS / "sim.log"
    sim_text = sim.read_text(encoding="utf-8", errors="replace") if sim.is_file() else ""
    return ("MARKS_PASS" in text) or ("LEVEL_MARKS_OK=1" in sim_text)
