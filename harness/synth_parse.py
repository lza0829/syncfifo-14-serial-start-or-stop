"""Scan synthesis log for latch traces; emit table-ready Chinese summaries."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


def latch_hit(text: str) -> bool:
    if re.search(r"\$_DLATCH|\$dlatch", text):
        return True
    if re.search(r"inferred latch|latches were inferred", text, re.I):
        return True
    return False


def synth_status() -> dict:
    path = RUNS / "synth.log"
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    hit = latch_hit(text)
    ok = ("SYNTH_PASS" in text) and (not hit)
    lines = [ln for ln in text.splitlines() if ln.strip()][-12:]
    return {
        "ok": ok,
        "latch_hit": hit,
        "lines": lines,
        "banner": "SYNTH_PASS" if ok else ("SYNTH_FAIL" if text else "无"),
    }
