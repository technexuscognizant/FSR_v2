"""
backend/api/main.py
===================
FastAPI application setup. Nothing else.

Run it:
    uvicorn backend.api.main:app --reload --port 8000

Then open http://localhost:8000/docs — FastAPI generates an interactive API
browser from the type hints, so the frontend can be built against real
endpoints before any UI code is written.

────────────────────────────────────────────────────────────────────────────
THIS FILE IS FROZEN
────────────────────────────────────────────────────────────────────────────
Do not add endpoints here. Add them to your own router:

    routers/core.py        shared, effectively frozen
    routers/analytics.py   Person A
    routers/assistant.py   Person B

Two people adding endpoints to one file is the fastest way to spend a week
resolving merge conflicts on the file that must never break. Keeping this
file at forty lines is the whole point.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.routers import analytics, assistant, core
from backend.api.schemas import ErrorResponse
from backend.ingestion.statements import StatementError

VERSION = "1.1.0"

app = FastAPI(
    title="Financial Statement Reviewer & Planning Analytics Engine",
    version=VERSION,
    description=(
        "Automated review of financial statements — mathematical accuracy, "
        "internal consistency, prior-year tie-outs, ratio verification, "
        "spelling and grammar — plus planning analytics and a WP-514 "
        "workpaper. Every figure is computed in Python. The language model "
        "only writes commentary about pre-verified numbers."
    ),
)

# Streamlit runs on a different port, so the browser treats it as a different
# origin and blocks the calls without this. Wide open is fine for a local
# demo; a real deployment would name the exact origins.
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=False,
    allow_methods=["*"], allow_headers=["*"],
)


@app.exception_handler(StatementError)
async def handle_statement_error(_request, exc: StatementError) -> JSONResponse:
    """A bad upload is the user's problem to fix, not a server crash."""
    return JSONResponse(
        status_code=400,
        content=ErrorResponse(
            error="unreadable_file",
            detail=str(exc),
            hint="Upload a workbook matching the standard statement layout, "
                 "or one CSV per statement.",
        ).model_dump(),
    )


app.include_router(core.router)
app.include_router(analytics.router)
app.include_router(assistant.router)
