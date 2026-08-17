"""
tests/test_planning.py
======================
Planning analytics — vertical, horizontal, ratios, variance flags, bridge.

OWNERSHIP: Person A. Person B does not edit this file.

The assertions that matter here are about JUDGEMENT, not arithmetic: that the
bridge reconciles exactly, that trend verdicts invert correctly for
lower-is-better ratios, and that variance flagging stays quiet on noise.
"""

import json
import os

import pytest

from backend.analytics.planning import (
    INVESTIGATE,
    INVESTIGATE_THRESHOLD,
    NORMAL,
    WATCH,
    PlanningAnalytics,
    _divide,
    analyse,
)
from backend.ingestion.loader import load_statements

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CLEAN = os.path.join(DATA, "clean", "MeridianBank_FY2026_CLEAN.xlsx")
PEER = os.path.join(DATA, "clean", "SterlingBank_FY2026_CLEAN.xlsx")
REVIEW = os.path.join(DATA, "review", "MeridianBank_FY2026.xlsx")

dataset_exists = pytest.mark.skipif(
    not os.path.exists(CLEAN), reason="Run tools/make_dataset.py first.")


@pytest.fixture(scope="module")
def report():
    return analyse(CLEAN)


# ── guards ───────────────────────────────────────────────────────────────────

def test_divide_returns_none_never_zero():
    """A ratio with a zero denominator is unknown, not zero."""
    assert _divide(10, 0) is None
    assert _divide(None, 5) is None
    assert _divide(10, 4) == 2.5


@dataset_exists
def test_report_is_json_serialisable(report):
    json.dumps(report)


@dataset_exists
def test_report_has_the_agreed_keys(report):
    for key in ("company_name", "currency_unit", "years", "latest_year",
                "thresholds", "vertical", "horizontal", "flagged_movements",
                "ratios", "profit_bridge", "summary"):
        assert key in report


# ── vertical (common-size) ───────────────────────────────────────────────────

@dataset_exists
def test_income_shares_are_relative_to_total_income(report):
    block = report["vertical"]["income"]
    assert block["base_line"] == "Total income"
    total = next(r for r in block["rows"] if r["line"] == "Total income")
    for year in report["years"]:
        assert total["share"][year] == pytest.approx(1.0, abs=1e-9)


@dataset_exists
def test_balance_shares_are_relative_to_total_assets(report):
    block = report["vertical"]["balance"]
    assert block["base_line"] == "Total assets"
    total = next(r for r in block["rows"] if r["line"] == "Total assets")
    for year in report["years"]:
        assert total["share"][year] == pytest.approx(1.0, abs=1e-9)


@dataset_exists
def test_cost_and_profit_shares_reconcile(report):
    """
    Operating expenses plus operating profit must account for all income —
    if they do not, the common-size table is lying about the cost structure.
    """
    rows = {r["line"]: r for r in report["vertical"]["income"]["rows"]}
    for year in report["years"]:
        opex = rows["Total operating expenses"]["share"][year]
        operating = rows["Operating profit before provisions"]["share"][year]
        assert opex + operating == pytest.approx(1.0, abs=1e-9)


@dataset_exists
def test_per_share_lines_are_excluded_from_common_size(report):
    """'EPS as a percentage of total income' is a meaningless number."""
    lines = {r["line"] for r in report["vertical"]["income"]["rows"]}
    assert "Basic earnings per share" not in lines
    assert "Number of equity shares (crore)" not in lines


# ── horizontal (year on year) ────────────────────────────────────────────────

@dataset_exists
def test_change_is_computed_for_every_year_but_the_first(report):
    years = report["years"]
    for row in report["horizontal"]["income"]["rows"]:
        assert set(row["periods"]) == set(years[1:])


@dataset_exists
def test_change_matches_a_hand_calculation(report):
    row = next(r for r in report["horizontal"]["income"]["rows"]
               if r["line"] == "Interest income")
    movement = row["periods"]["FY2026"]
    assert movement["from"] == 54700
    assert movement["to"] == 61350
    assert movement["change"] == 6650
    assert movement["change_pct"] == pytest.approx(6650 / 54700, abs=1e-6)


# ── variance flagging ────────────────────────────────────────────────────────

@dataset_exists
def test_subtotals_are_never_flagged(report):
    """
    Flagging both a component and the subtotal it feeds makes a reviewer
    chase the same movement twice.
    """
    for item in report["flagged_movements"]:
        assert item["line"] not in ("Total income", "Total operating expenses",
                                    "Total assets", "Profit for the year")


@dataset_exists
def test_flagged_movements_are_sorted_largest_first(report):
    magnitudes = [abs(i["change_pct"] or 0) for i in report["flagged_movements"]]
    assert magnitudes == sorted(magnitudes, reverse=True)


@dataset_exists
def test_flag_thresholds_are_respected(report):
    for item in report["flagged_movements"]:
        magnitude = abs(item["change_pct"])
        expected = INVESTIGATE if magnitude >= INVESTIGATE_THRESHOLD else WATCH
        assert item["flag"] == expected


def test_small_lines_are_not_flagged_however_large_the_percentage():
    """
    A line going from 2 to 6 crore is +200% and completely irrelevant.
    Percentage moves on a tiny base are noise, and a reviewer that reports
    them stops being read.
    """
    engine = PlanningAnalytics(load_statements(CLEAN))
    assert engine._flag("Fixed assets", 6.0, 2.0) == NORMAL
    assert engine._flag("Fixed assets", 5000.0, 0.5) == INVESTIGATE


def test_growth_off_a_negative_base_reports_no_percentage():
    """Defined mathematically, meaningless economically — so we omit it."""
    engine = PlanningAnalytics(load_statements(CLEAN))
    assert engine._flag("Other assets", 100.0, None) == NORMAL


@dataset_exists
def test_a_clean_file_produces_no_investigate_flags(report):
    """
    Meridian grows steadily. If a clean, well-behaved bank triggers
    'investigate' the thresholds are wrong and the feature is noise.
    """
    assert report["summary"]["investigate"] == 0


# ── ratios ───────────────────────────────────────────────────────────────────

@dataset_exists
def test_every_ratio_is_present_for_every_year(report):
    keys = {r["key"] for r in report["ratios"]["series"]}
    for year in report["years"]:
        assert set(report["ratios"]["by_year"][year]) == keys


@dataset_exists
def test_ratios_are_fractions_not_whole_numbers(report):
    """0.1929 means 19.29%. Formatting happens in the UI, not here."""
    latest = report["ratios"]["by_year"][report["latest_year"]]
    assert 0 < latest["return_on_equity"] < 1
    assert 0 < latest["cost_to_income"] < 1


@dataset_exists
def test_ratios_are_recomputed_from_the_statements(report):
    data = load_statements(CLEAN)
    income = data["statements"]["income"]
    balance = data["statements"]["balance"]
    expected = (income.loc["Profit for the year", "FY2026"]
                / balance.loc["Total equity", "FY2026"])
    # Ratios are stored rounded to 6 dp — quoting one to 15 decimal places
    # would be false precision, so the tolerance matches what we store.
    assert report["ratios"]["by_year"]["FY2026"]["return_on_equity"] == \
        pytest.approx(expected, abs=1e-6)


@dataset_exists
def test_trend_verdict_inverts_for_lower_is_better_ratios():
    """
    The same downward move is 'worsening' for return on equity and
    'improving' for credit cost. Getting this backwards would tell a reviewer
    the opposite of the truth.
    """
    report = analyse(CLEAN)
    series = {r["key"]: r for r in report["ratios"]["series"]}

    credit_cost = series["credit_cost"]
    assert credit_cost["higher_is_better"] is False
    assert credit_cost["direction"] == "down"
    assert credit_cost["verdict"] == "improving"

    equity = series["equity_to_assets"]
    assert equity["higher_is_better"] is True
    assert equity["direction"] == "up"
    assert equity["verdict"] == "improving"


@dataset_exists
def test_unscored_ratios_get_a_neutral_verdict():
    """A rising tax rate is neither good nor bad — do not claim otherwise."""
    series = {r["key"]: r for r in analyse(CLEAN)["ratios"]["series"]}
    for key in ("effective_tax_rate", "credit_to_deposit"):
        assert series[key]["higher_is_better"] is None
        assert series[key]["verdict"] in ("stable", "changed")


# ── profit bridge ────────────────────────────────────────────────────────────

@dataset_exists
def test_bridge_reconciles_exactly(report):
    """
    A waterfall whose bars do not add up to the total is worse than no
    waterfall. Every component is a real income statement line, so this must
    close to the rupee.
    """
    bridge = report["profit_bridge"]
    assert bridge["reconciles"] is True
    assert bridge["unexplained"] == pytest.approx(0.0, abs=0.01)
    assert bridge["explained_change"] == pytest.approx(bridge["total_change"],
                                                       abs=0.01)


@dataset_exists
def test_bridge_opens_and_closes_on_reported_profit(report):
    data = load_statements(CLEAN)
    income = data["statements"]["income"]
    bridge = report["profit_bridge"]
    assert bridge["opening_profit"] == income.loc["Profit for the year", "FY2025"]
    assert bridge["closing_profit"] == income.loc["Profit for the year", "FY2026"]


@dataset_exists
def test_bridge_signs_point_the_right_way(report):
    """
    Rising costs must reduce profit. A cost increase showing as a positive
    contribution would invert the whole chart.
    """
    steps = {s["label"]: s for s in report["profit_bridge"]["steps"]}
    assert steps["Operating expenses"]["line_change"] > 0
    assert steps["Operating expenses"]["effect"] < 0
    assert steps["Net interest income"]["line_change"] > 0
    assert steps["Net interest income"]["effect"] > 0


@dataset_exists
def test_bridge_accepts_an_explicit_year_pair():
    engine = PlanningAnalytics(load_statements(CLEAN))
    bridge = engine.profit_bridge("FY2024", "FY2026")
    assert bridge["from_period"] == "FY2024"
    assert bridge["to_period"] == "FY2026"
    assert bridge["reconciles"] is True


@dataset_exists
def test_bridge_on_a_corrupted_file_reports_the_gap():
    """
    Meridian's review copy has a broken opex subtotal, so the bridge cannot
    close. Reporting the residual is the honest outcome — silently hiding it
    would make the chart look fine while being wrong.
    """
    bridge = analyse(REVIEW)["profit_bridge"]
    assert bridge["unexplained"] is not None


# ── works for any company ────────────────────────────────────────────────────

@dataset_exists
@pytest.mark.parametrize("path", [CLEAN, PEER])
def test_analytics_runs_for_every_generated_company(path):
    report = analyse(path)
    assert report["profit_bridge"]["reconciles"] is True
    assert len(report["ratios"]["series"]) == 10
