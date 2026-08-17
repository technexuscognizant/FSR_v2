"""
backend/api/routers/analytics.py
================================
Planning analytics endpoints.

OWNERSHIP: Person A. Add analytics endpoints here and nowhere else.
Person B does not edit this file.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Query

from backend.analytics.planning import PlanningAnalytics
from backend.api import store
from backend.api.deps import require_session
from backend.api.schemas import ErrorResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/{session_id}", responses={404: {"model": ErrorResponse}})
def analytics(session_id: str) -> Dict[str, Any]:
    """
    Full planning analytics for the loaded company: vertical (common-size)
    analysis, horizontal (year-on-year) analysis with variance flags,
    recomputed ratios with trend verdicts, and the profit bridge.

    Everything here is derived from this company's own statements. No peer
    company is involved.
    """
    require_session(session_id)
    return store.cached(session_id, "analytics",
                        lambda d: PlanningAnalytics(d).run())


@router.get("/{session_id}/flagged", responses={404: {"model": ErrorResponse}})
def flagged(session_id: str,
            limit: int = Query(20, ge=1, le=200)) -> Dict[str, Any]:
    """
    Just the movements worth asking about, largest first.

    Separate from the full report because this is what a reviewer opens
    first — and it keeps the response small enough to poll cheaply.
    """
    require_session(session_id)
    report = store.cached(session_id, "analytics",
                          lambda d: PlanningAnalytics(d).run())
    return {
        "company_name": report["company_name"],
        "thresholds": report["thresholds"],
        "summary": report["summary"],
        "flagged_movements": report["flagged_movements"][:limit],
    }


@router.get("/{session_id}/bridge", responses={404: {"model": ErrorResponse}})
def bridge(session_id: str,
           from_period: str = Query(None, description="defaults to second-latest year"),
           to_period: str = Query(None, description="defaults to latest year"),
           ) -> Dict[str, Any]:
    """
    Profit bridge between any two years.

    Exposed separately from the full report so the UI can let a user pick the
    pair of years without recomputing everything else.
    """
    session = require_session(session_id)
    engine = PlanningAnalytics(session["data"])
    return engine.profit_bridge(from_period, to_period)
