"""
纹深控制面：只回 title/summary/lines/table/report，禁止把原始结构包甩给页面。
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from harness import suite

app = FastAPI(title="纹深", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def ui_only(payload: dict) -> dict:
    """Strip anything the page must not render as a raw dump."""
    out: dict[str, Any] = {
        "title": payload.get("title") or "",
        "summary": payload.get("summary") or "",
        "lines": list(payload.get("lines") or []),
    }
    if payload.get("table") is not None:
        out["table"] = payload["table"]
    if payload.get("report"):
        out["report"] = payload["report"]
    if "ok" in payload:
        out["ok"] = bool(payload["ok"])
    # Never forward keys like log / raw / dump / payload / json
    return out


@app.get("/api/health")
def health():
    return ui_only(
        {
            "title": "健康",
            "summary": "纹深控制面可用",
            "lines": ["同步队列器件观测就绪"],
            "ok": True,
        }
    )


@app.get("/api/catalog")
def api_catalog():
    return ui_only(suite.catalog_view())


@app.post("/api/wave")
def api_wave():
    return ui_only(suite.run_simulation())


@app.get("/api/scoreboard")
def api_scoreboard():
    return ui_only(suite.scoreboard_view())


@app.get("/api/serial")
def api_serial():
    return ui_only(suite.serial_view())


@app.post("/api/serial")
def api_serial_run():
    return ui_only(suite.run_serial_gate())


@app.get("/api/flags")
def api_flags():
    return ui_only(suite.flags_view())


@app.get("/api/levels")
def api_levels():
    return ui_only(suite.level_view())


@app.post("/api/synth")
def api_synth():
    return ui_only(suite.run_synth())


@app.post("/api/suite")
def api_suite():
    return ui_only(suite.run_suite())


@app.get("/api/contrast")
def api_contrast():
    return ui_only(suite.contrast_view())
