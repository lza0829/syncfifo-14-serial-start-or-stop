"""Turn simulation logs into plain Chinese rows for the observation surface."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
FIX = ROOT / "data" / "fixtures"


def last_lines(path: Path, n: int = 14) -> list[str]:
    if not path.is_file():
        return []
    lines = [ln for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    return lines[-n:]


def scenario_rows() -> list[list[str]]:
    names = []
    name_path = FIX / "scenario_names.txt"
    if name_path.is_file():
        names = [ln.strip() for ln in name_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    sim = RUNS / "sim.log"
    text = sim.read_text(encoding="utf-8", errors="replace") if sim.is_file() else ""
    ok = "TB_PASS" in text
    rows = []
    for i, name in enumerate(names or [f"用例{i+1}" for i in range(6)], start=1):
        rows.append([str(i), name, "过" if ok else "待跑"])
    return rows


def sim_banner() -> str:
    sim = RUNS / "sim.log"
    text = sim.read_text(encoding="utf-8", errors="replace") if sim.is_file() else ""
    if "TB_PASS" in text:
        return "TB_PASS"
    if "TB_FAIL" in text:
        return "TB_FAIL"
    return "无"
