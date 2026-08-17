"""
backend/api/routers/core.py
===========================
The endpoints that existed before Phase 2: upload, review, narrative,
compare, WP-514 download.

OWNERSHIP: shared, and effectively frozen. If you need a change here, raise
it with the other developer first — both feature branches depend on it.
"""

from __future__ import annotations

import os
import tempfile
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from backend.api import store
from backend.api.deps import require_session
from backend.api.schemas import ErrorResponse
from backend.ingestion.loader import load_statements, supported_formats
from backend.ingestion.statements import StatementError
from backend.review.engine import StatementReviewEngine
from backend.review.narrative import StatementNarrativeAgent
from backend.review.peer import compare_statements
from backend.review.wp514 import StatementWP514Generator

router = APIRouter(tags=["core"])

# Refuse anything larger before reading it into memory. A statement workbook
# is a few hundred KB; 10 MB is generous and still stops an accidental huge
# upload from taking the demo down.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.get("/health")
def health() -> Dict[str, str]:
    from backend.api.main import VERSION
    return {"status": "ok", "service": "statement-reviewer", "version": VERSION}


@router.get("/formats")
def formats() -> Dict[str, Any]:
    """What the UI should say it accepts. Never hardcode this in the frontend."""
    return {"readers": supported_formats(),
            "extensions": [".xlsx", ".xlsm", ".csv"]}


@router.post("/upload", responses={400: {"model": ErrorResponse}})
async def upload(files: List[UploadFile] = File(...)) -> Dict[str, Any]:
    """
    Accept one Excel workbook OR several CSV files (one per statement).

    The uploaded files are deleted as soon as they are parsed — we keep the
    numbers, not the upload.
    """
    temp_paths: List[str] = []
    try:
        for item in files:
            name = os.path.basename(item.filename or "upload")
            extension = os.path.splitext(name)[1].lower()
            contents = await item.read()
            if len(contents) > MAX_UPLOAD_BYTES:
                raise HTTPException(413, f"'{name}' exceeds the size limit.")
            if not contents:
                raise StatementError(f"'{name}' is empty.")
            with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as handle:
                handle.write(contents)
                temp_paths.append(handle.name)

        data = load_statements(temp_paths if len(temp_paths) > 1 else temp_paths[0])

        # The reader names the company from the path it was given, which for
        # an upload is a random temp file. Use what the user actually sent.
        original_names = [os.path.basename(f.filename or "upload") for f in files]
        data["source_file"] = ", ".join(original_names)
        if len(original_names) == 1:
            from backend.ingestion.readers.meridian_xlsx import _read_company
            data["company_name"] = _read_company(None, set(), original_names[0])
        else:
            stems = [os.path.splitext(n)[0] for n in original_names]
            prefix = os.path.commonprefix(stems).strip("_- ")
            data["company_name"] = (prefix.replace("_", " ") if len(prefix) >= 4
                                    else "Uploaded Statements")
    finally:
        # Cleanup must never be why a request fails. On Windows a stray open
        # handle raises here even though the parse already succeeded.
        for path in temp_paths:
            try:
                if os.path.exists(path):
                    os.unlink(path)
            except OSError:
                pass

    session_id = store.create(data)
    return {
        "session_id": session_id,
        "company_name": data["company_name"],
        "source_file": data["source_file"],
        "source_format": data["source_format"],
        "years": data["years"],
        "label_issues_found": len(data["label_issues"]),
    }


@router.get("/sessions")
def list_sessions() -> Dict[str, Any]:
    return {"sessions": store.list_all()}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str) -> Dict[str, Any]:
    return {"session_id": session_id, "deleted": store.delete(session_id)}


@router.post("/review/{session_id}", responses={404: {"model": ErrorResponse}})
def review(session_id: str) -> Dict[str, Any]:
    """Run every consistency check. Cached, so a second call is free."""
    require_session(session_id)
    return store.cached(session_id, "review",
                        lambda d: StatementReviewEngine(d).run())


@router.post("/narrative/{session_id}", responses={404: {"model": ErrorResponse}})
def narrative(session_id: str) -> Dict[str, Any]:
    """
    Commentary on the findings. Only computed numbers reach the model, never
    the spreadsheet. Works without an API key using engine-written text.
    """
    require_session(session_id)
    report = store.cached(session_id, "review",
                          lambda d: StatementReviewEngine(d).run())
    return store.cached(session_id, "narrative",
                        lambda d: StatementNarrativeAgent().run(report))


@router.get("/compare", responses={400: {"model": ErrorResponse},
                                   404: {"model": ErrorResponse}})
def compare(
    a: str = Query(..., description="session_id of the first company"),
    b: str = Query(..., description="session_id of the second company"),
) -> Dict[str, Any]:
    """Benchmark two uploaded companies on their latest year."""
    if a == b:
        raise HTTPException(400, "Pick two different sessions to compare.")
    try:
        return compare_statements(require_session(a)["data"],
                                  require_session(b)["data"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/wp514/{session_id}", responses={404: {"model": ErrorResponse}})
def wp514(session_id: str):
    """Build the WP-514 workpaper and stream it back as an .xlsx download."""
    require_session(session_id)
    report = store.cached(session_id, "review",
                          lambda d: StatementReviewEngine(d).run())
    commentary = store.cached(session_id, "narrative",
                              lambda d: StatementNarrativeAgent().run(report))

    generator = StatementWP514Generator(report, commentary)
    directory = tempfile.mkdtemp(prefix="wp514_")
    path = generator.save(directory)
    return FileResponse(
        path, filename=os.path.basename(path),
        media_type=("application/vnd.openxmlformats-officedocument"
                    ".spreadsheetml.sheet"),
    )
