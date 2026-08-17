"""
backend/api/deps.py
===================
Shared request helpers. Small on purpose: anything that grows here should
probably live in the router that needs it.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import HTTPException

from backend.api import store


def require_session(session_id: str) -> Dict[str, Any]:
    """
    Fetch a session or fail with a message the user can act on.

    Sessions expire, so "not found" is a normal outcome rather than an error
    condition — the message says what to do about it.
    """
    session = store.get(session_id)
    if session is None:
        raise HTTPException(
            404, f"Session '{session_id}' not found. It may have expired — "
                 f"upload the file again.")
    return session
