"""
tests/test_assistant.py
=======================
Grounded assistant tests.

The assistant must:
- return the agreed response shape;
- work without Gemini;
- answer the standard suggested questions;
- never silently accept an invented number;
- only expose real review check IDs as grounding references.
"""

import os

import pytest

from backend.analytics.planning import PlanningAnalytics
from backend.api.routers.assistant import (
    Question,
    _build_context,
    _fallback_answer,
    _safe_answer,
)
from backend.ingestion.loader import load_statements
from backend.llm import GeminiClient
from backend.review.engine import StatementReviewEngine


ROOT = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

CLEAN = os.path.join(
    ROOT,
    "data",
    "clean",
    "MeridianBank_FY2026_CLEAN.xlsx",
)


@pytest.fixture(scope="module")
def data():
    return load_statements(CLEAN)


@pytest.fixture(scope="module")
def review(data):
    return StatementReviewEngine(data).run()


@pytest.fixture(scope="module")
def analytics(data):
    return PlanningAnalytics(data).run()


def test_question_rejects_empty_question():
    with pytest.raises(Exception):
        Question(question="")


def test_context_contains_review_and_statement_data(
    data,
    review,
    analytics,
):
    context, allowed_numbers, allowed_ids = _build_context(
        review,
        data,
        analytics,
    )

    assert review["company_name"] in context
    assert "REVIEW FINDINGS:" in context
    assert "PLANNING ANALYTICS:" in context
    assert "RAW STATEMENT FIGURES:" in context

    assert len(allowed_ids) > 0
    assert len(allowed_numbers) > 0


def test_fallback_prior_year_tie_out(
    review,
    analytics,
):
    answer, grounded = _fallback_answer(
        "What does prior-year tie-out mean?",
        review,
        analytics,
    )

    assert "comparative" in answer.lower()
    assert "filed" in answer.lower()
    assert grounded == []


def test_fallback_summary_contains_real_company(
    review,
    analytics,
):
    answer, _ = _fallback_answer(
        "Summarise this review in three sentences.",
        review,
        analytics,
    )

    assert review["company_name"] in answer
    assert review["verdict"] in answer


def test_fallback_serious_finding_uses_real_check_id(
    review,
    analytics,
):
    answer, grounded = _fallback_answer(
        "Which findings are most serious?",
        review,
        analytics,
    )

    assert len(answer) > 0

    valid_ids = {
        f["check_id"]
        for f in review["findings"]
    }

    assert set(grounded).issubset(valid_ids)


def test_safe_answer_without_gemini_has_final_shape(
    data,
    review,
    analytics,
):
    client = GeminiClient(
        api_key=""
    )

    result = _safe_answer(
        "What does prior-year tie-out mean?",
        review,
        data,
        analytics,
        client,
    )

    assert set(result) == {
        "question",
        "answer",
        "grounded_in",
        "number_check",
        "unverified_numbers",
        "source",
    }

    assert result["answer"]
    assert result["number_check"] == "PASS"
    assert result["unverified_numbers"] == []


def test_safe_answer_grounding_ids_are_real(
    data,
    review,
    analytics,
):
    client = GeminiClient(
        api_key=""
    )

    result = _safe_answer(
        "Which findings are most serious?",
        review,
        data,
        analytics,
        client,
    )

    valid_ids = {
        f["check_id"]
        for f in review["findings"]
    }

    assert set(result["grounded_in"]).issubset(
        valid_ids
    )


def test_number_guard_flags_invented_numbers(
    data,
    review,
    analytics,
    monkeypatch,
):
    class FakeClient:

        enabled = True
        model = "fake"

        def generate_json(self, prompt):
            return {
                "answer": "The company has 999999 failed checks.",
                "grounded_in": [],
            }

    result = _safe_answer(
        "Give me a summary.",
        review,
        data,
        analytics,
        FakeClient(),
    )

    assert result["number_check"] == "FLAGGED"
    assert "999999" in result["unverified_numbers"]


def test_number_guard_accepts_supplied_numbers(
    data,
    review,
    analytics,
):
    class FakeClient:

        enabled = True
        model = "fake"

        def generate_json(self, prompt):
            return {
                "answer": (
                    f"The review contains "
                    f"{review['summary']['FAIL']} failed checks."
                ),
                "grounded_in": [],
            }

    result = _safe_answer(
        "How many checks failed?",
        review,
        data,
        analytics,
        FakeClient(),
    )

    assert result["number_check"] == "PASS"
    assert result["unverified_numbers"] == []