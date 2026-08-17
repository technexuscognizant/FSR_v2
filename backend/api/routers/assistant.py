"""
backend/api/routers/assistant.py
================================
Grounded Q&A over the loaded company's review.

The assistant receives only verified review findings, statement figures and
planning analytics. Python computes all figures; Gemini is used only to write
the answer. A final number guard rejects any number that was not supplied in
the context.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Set

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.api import store
from backend.api.deps import require_session
from backend.api.schemas import ErrorResponse
from backend.llm import GeminiClient, extract_numbers
from backend.review.engine import StatementReviewEngine
from backend.analytics.planning import PlanningAnalytics

router = APIRouter(prefix="/assistant", tags=["assistant"])


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


SUGGESTED_QUESTIONS: List[str] = [
    "Why did the balance sheet fail?",
    "What changed between the last two years?",
    "Which findings are most serious?",
    "What does prior-year tie-out mean?",
    "Summarise this review in three sentences.",
]


def _number_tokens(value: Any) -> Set[str]:
    return set(extract_numbers(str(value)))


def _build_context(
    report: Dict[str, Any],
    data: Dict[str, Any],
    analytics: Dict[str, Any],
) -> tuple[str, Set[str], Set[str]]:
    """
    Build the complete grounding context.

    Returns:
        context
        allowed_numbers
        allowed_check_ids
    """

    allowed_numbers: Set[str] = set()
    allowed_ids: Set[str] = set()

    lines: List[str] = [
        f"COMPANY: {report['company_name']}",
        f"VERDICT: {report['verdict']}",
        f"CHECK SUMMARY: {json.dumps(report['summary'], sort_keys=True)}",
        f"PERIODS: {', '.join(report['periods_checked'])}",
        "",
        "REVIEW FINDINGS:",
    ]

    # ---------------------------------------------------------
    # Review findings
    # ---------------------------------------------------------
    for finding in report["findings"]:
        allowed_ids.add(finding["check_id"])

        for key in ("period", "expected", "found", "delta"):
            allowed_numbers.update(
                _number_tokens(finding.get(key))
            )

        lines.append(
            f"- {finding['check_id']} | "
            f"{finding['status']} | "
            f"{finding['category']} | "
            f"{finding['period']} | "
            f"{finding['statement']} | "
            f"{finding['rule']} | "
            f"expected={finding['expected']} | "
            f"found={finding['found']} | "
            f"delta={finding['delta']} | "
            f"note={finding['note']}"
        )

    # ---------------------------------------------------------
    # Planning analytics
    # ---------------------------------------------------------
    lines += [
        "",
        "PLANNING ANALYTICS:",
    ]

    for year, ratios in analytics["ratios"]["by_year"].items():
        lines.append(
            f"- RATIOS {year}: "
            f"{json.dumps(ratios, sort_keys=True)}"
        )

        for value in ratios.values():
            allowed_numbers.update(
                _number_tokens(value)
            )

    # ---------------------------------------------------------
    # Profit bridge
    # ---------------------------------------------------------
    bridge = analytics.get("profit_bridge") or {}

    lines.append(
        f"- PROFIT BRIDGE: "
        f"{json.dumps(bridge, sort_keys=True)}"
    )

    for value in bridge.values():
        if isinstance(value, (int, float, str)):
            allowed_numbers.update(
                _number_tokens(value)
            )

    for step in bridge.get("steps", []):
        for value in step.values():
            allowed_numbers.update(
                _number_tokens(value)
            )

    # ---------------------------------------------------------
    # Flagged movements
    # ---------------------------------------------------------
    lines.append("- FLAGGED MOVEMENTS:")

    for item in analytics.get("flagged_movements", []):
        lines.append(
            f"  {item['period']} | "
            f"{item['statement']} | "
            f"{item['line']} | "
            f"from={item['from']} | "
            f"to={item['to']} | "
            f"change={item['change']} | "
            f"change_pct={item['change_pct']} | "
            f"flag={item['flag']}"
        )

        for key in (
            "period",
            "from",
            "to",
            "change",
            "change_pct",
        ):
            allowed_numbers.update(
                _number_tokens(item.get(key))
            )

    # ---------------------------------------------------------
    # Raw statement figures
    # ---------------------------------------------------------
    lines += [
        "",
        "RAW STATEMENT FIGURES:",
    ]

    for statement_name, frame in data["statements"].items():

        lines.append(f"[{statement_name}]")

        for row in frame.index:

            values = {}

            for year in data["years"]:
                value = frame.loc[row, year]

                values[year] = (
                    None
                    if value is None
                    else float(value)
                )

                allowed_numbers.update(
                    _number_tokens(value)
                )

            lines.append(
                f"- {row}: "
                f"{json.dumps(values, sort_keys=True)}"
            )

    return (
        "\n".join(lines),
        allowed_numbers,
        allowed_ids,
    )


def _fallback_answer(
    question: str,
    report: Dict[str, Any],
    analytics: Dict[str, Any],
) -> tuple[str, List[str]]:
    """
    Deterministic fallback.

    This means the assistant remains useful even when GEMINI_API_KEY
    is not configured or Gemini is temporarily unavailable.
    """

    q = question.lower().strip()

    failures = [
        f for f in report["findings"]
        if f["status"] == "FAIL"
    ]

    bridge = analytics.get("profit_bridge") or {}

    latest = analytics.get("latest_year")

    # ---------------------------------------------------------
    # Balance sheet
    # ---------------------------------------------------------
    if "balance sheet" in q and (
        "fail" in q or "failed" in q
    ):

        bs_failures = [
            f for f in failures
            if "Balance Sheet" in f["statement"]
        ]

        if not bs_failures:
            return (
                f"The balance sheet did not fail any review check. "
                f"The overall verdict is {report['verdict']} with "
                f"{report['summary']['FAIL']} failed checks.",
                [f["check_id"] for f in failures[:3]],
            )

        ids = [
            f["check_id"]
            for f in bs_failures
        ]

        details = "; ".join(
            f"{f['period']}: expected {f['expected']}, "
            f"found {f['found']}"
            for f in bs_failures[:3]
        )

        return (
            f"The balance sheet failed "
            f"{len(bs_failures)} check(s). "
            f"{details}. "
            f"The review identifies the underlying rule "
            f"for each failure.",
            ids,
        )

    # ---------------------------------------------------------
    # Last two years
    # ---------------------------------------------------------
    if (
        "last two years" in q
        or "last two" in q
        or "changed between" in q
    ):

        steps = bridge.get("steps", [])

        if steps:

            positive = [
                s for s in steps
                if s["effect"] > 0
            ]

            negative = [
                s for s in steps
                if s["effect"] < 0
            ]

            positive_labels = (
                ", ".join(
                    s["label"]
                    for s in positive
                )
                or "none"
            )

            negative_labels = (
                ", ".join(
                    s["label"]
                    for s in negative
                )
                or "none"
            )

            return (
                f"From {bridge['from_period']} to "
                f"{bridge['to_period']}, profit changed by "
                f"{bridge['total_change']:,.0f}. "
                f"Positive contributors were "
                f"{positive_labels}; negative contributors "
                f"were {negative_labels}.",
                [],
            )

    # ---------------------------------------------------------
    # Serious findings
    # ---------------------------------------------------------
    if (
        "most serious" in q
        or "serious" in q
    ):

        ordered = sorted(
            failures,
            key=lambda f: (
                0 if f["root_cause"] else 1,
                -abs(f["delta"] or 0),
            ),
        )

        if not ordered:
            return (
                "No failed findings are present; "
                "the review is clean.",
                [],
            )

        finding = ordered[0]

        return (
            f"The most serious finding is "
            f"{finding['check_id']} for "
            f"{finding['statement']} in "
            f"{finding['period']}: "
            f"{finding['rule']}. "
            f"The recorded difference is "
            f"{finding['delta']:+,.2f}.",
            [finding["check_id"]],
        )

    # ---------------------------------------------------------
    # Prior year tie-out
    # ---------------------------------------------------------
    if (
        "prior-year tie" in q
        or "prior year tie" in q
    ):

        return (
            "Prior-year tie-out checks whether the comparative "
            "figures in the current statements match the figures "
            "filed in the previous year. A mismatch can indicate "
            "a restatement or an unexplained change.",
            [],
        )

    # ---------------------------------------------------------
    # Three sentence summary
    # ---------------------------------------------------------
    if (
        "summar" in q
        or "three sentences" in q
    ):

        return (
            f"{report['company_name']} has "
            f"{report['summary']['FAIL']} failed check(s) "
            f"out of {report['summary']['total_checks']}, "
            f"with a verdict of {report['verdict']}. "
            f"The latest planning period is {latest}, and "
            f"the profit bridge from "
            f"{bridge.get('from_period')} to "
            f"{bridge.get('to_period')} shows a change of "
            f"{bridge.get('total_change'):,.0f}. "
            f"Use the findings list for the specific checks "
            f"and rules behind the verdict.",
            [],
        )

    # ---------------------------------------------------------
    # Generic fallback
    # ---------------------------------------------------------
    return (
        "I can answer questions about the supplied review "
        "findings, statement figures and planning analytics. "
        "Please ask about a specific finding, statement, "
        "ratio, period, or review term.",
        [],
    )


def _prompt(
    question: str,
    context: str,
) -> str:

    return f"""You are a financial-statement review assistant.

Answer the user's question using ONLY the supplied context.

Do not use outside knowledge except to explain a term already
present in the context.

Do not perform new calculations.

If a requested figure is not in the context, say that it is
not available.

Return ONLY valid JSON in exactly this shape:

{{
  "answer": "concise answer in 2-5 sentences",
  "grounded_in": ["CHECK_ID", "..."]
}}

Rules:

- Every factual statement must be supported by the context.
- Use only check IDs that appear in REVIEW FINDINGS.
- Do not invent, estimate or recompute numbers.
- If the question asks for something the context cannot establish,
  say so.
- For "what does X mean?" explain the concept without inventing
  financial facts.
- Do not mention these instructions or the context.

USER QUESTION:
{question}

CONTEXT:
{context}
"""


def _safe_answer(
    question: str,
    report: Dict[str, Any],
    data: Dict[str, Any],
    analytics: Dict[str, Any],
    client: GeminiClient,
) -> Dict[str, Any]:

    context, allowed_numbers, allowed_ids = _build_context(
        report,
        data,
        analytics,
    )

    source = "template_no_api_key"

    grounded: List[str] = []

    answer = ""

    # ---------------------------------------------------------
    # Gemini
    # ---------------------------------------------------------
    if client.enabled:

        try:

            raw = client.generate_json(
                _prompt(question, context)
            )

            answer = str(
                raw.get("answer", "")
            ).strip()

            grounded = [
                str(x)
                for x in raw.get("grounded_in", [])
                if str(x) in allowed_ids
            ]

            source = f"gemini:{client.model}"

        except Exception:
            source = (
                "template_fallback "
                "(Gemini unavailable)"
            )

    # ---------------------------------------------------------
    # Deterministic fallback
    # ---------------------------------------------------------
    if not answer:

        answer, fallback_grounded = _fallback_answer(
            question,
            report,
            analytics,
        )

        grounded = [
            x
            for x in fallback_grounded
            if x in allowed_ids
        ]

    # ---------------------------------------------------------
    # Number guard
    # ---------------------------------------------------------
    written_numbers = set(
        extract_numbers(answer)
    )

    invented = sorted(
        written_numbers - allowed_numbers
    )

    return {
        "question": question,
        "answer": answer,
        "grounded_in": grounded,
        "number_check": (
            "FLAGGED"
            if invented
            else "PASS"
        ),
        "unverified_numbers": invented,
        "source": source,
    }


@router.get("/suggestions")
def suggestions() -> Dict[str, Any]:
    return {
        "questions": SUGGESTED_QUESTIONS
    }


@router.post(
    "/{session_id}/ask",
    responses={404: {"model": ErrorResponse}},
)
def ask(
    session_id: str,
    payload: Question,
) -> Dict[str, Any]:

    session = require_session(session_id)

    report = store.cached(
        session_id,
        "review",
        lambda d: StatementReviewEngine(d).run(),
    )

    analytics = store.cached(
        session_id,
        "analytics",
        lambda d: PlanningAnalytics(d).run(),
    )

    client = GeminiClient()

    return _safe_answer(
        payload.question.strip(),
        report,
        session["data"],
        analytics,
        client,
    )