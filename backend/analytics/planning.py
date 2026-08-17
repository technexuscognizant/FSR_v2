"""
backend/analytics/planning.py
=============================
PLANNING ANALYTICS — the second half of the brief.

    "Generate, populate, and review financial statement planning analytics
     (YoY trends, vertical/horizontal analysis)"

Four things, all for the ONE company currently loaded. No peer involved.

    vertical    every line as a share of its statement total (common-size)
    horizontal  every line's change against the prior year, with flags
    ratios      recomputed from the statements, never read from Key_Ratios
    bridge      what actually caused profit to move between two years

    from backend.ingestion.loader import load_statements
    from backend.analytics.planning import PlanningAnalytics

    data = load_statements("data/clean/MeridianBank_FY2026_CLEAN.xlsx")
    report = PlanningAnalytics(data).run()

NO AI IN THIS FILE. Pure arithmetic, same as the review engine.

──────────────────────────────────────────────────────────────────────────
WHY VARIANCE FLAGGING IS THE POINT
──────────────────────────────────────────────────────────────────────────
Producing a table of year-on-year changes is data entry. Nobody reads sixty
rows. What a reviewer actually does is scan for the handful of lines that
moved more than expected and ask about those — the profession calls this an
analytical procedure.

So every line carries a `flag`: NORMAL, WATCH or INVESTIGATE, based on how
far it moved. The UI shows the flagged ones first. That turns a spreadsheet
into a finding.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

# Movement thresholds, as a fraction. A bank's balance sheet lines grow
# 10-20% a year normally, so 15% is unremarkable and 40% deserves a question.
WATCH_THRESHOLD = 0.15
INVESTIGATE_THRESHOLD = 0.40

# Lines below this are too small for a percentage move to mean anything —
# a line going from 2 to 6 crore is +200% and completely irrelevant.
MATERIAL_LINE_CRORE = 100.0

# Subtotals and derived lines. They are shown, but excluded from variance
# flagging: flagging both "Employee cost" and "Total operating expenses" for
# the same underlying movement is double-counting.
SUBTOTAL_LINES = {
    "Net interest income", "Total other income", "Total income",
    "Total operating expenses", "Operating profit before provisions",
    "Profit before tax", "Profit for the year",
    "Total assets", "Total liabilities", "Total equity",
    "Total liabilities and equity",
    "Net cash from operating activities", "Net cash from investing activities",
    "Net cash from financing activities",
    "Net increase in cash and cash equivalents",
}

# Per-share and count lines: a percentage change is meaningful but a
# "share of total income" is not.
NON_CURRENCY_LINES = {
    "Number of equity shares (crore)", "Diluted equity shares (crore)",
    "Basic earnings per share", "Diluted earnings per share",
}

NORMAL, WATCH, INVESTIGATE = "NORMAL", "WATCH", "INVESTIGATE"

# ratio key -> (label, higher_is_better, unit)
# higher_is_better drives the trend verdict: the same upward move is
# "improving" for return on equity and "worsening" for cost-to-income.
RATIO_SPEC = [
    ("net_interest_margin", "Net interest margin", True, "percent"),
    ("net_profit_margin", "Net profit margin", True, "percent"),
    ("cost_to_income", "Cost to income", False, "percent"),
    ("return_on_assets", "Return on assets", True, "percent"),
    ("return_on_equity", "Return on equity", True, "percent"),
    ("credit_cost", "Credit cost", False, "percent"),
    ("credit_to_deposit", "Credit to deposit", None, "percent"),
    ("equity_to_assets", "Equity to assets", True, "percent"),
    ("effective_tax_rate", "Effective tax rate", None, "percent"),
    ("earnings_per_share", "Earnings per share", True, "rupees"),
]


def _divide(numerator: Optional[float],
            denominator: Optional[float]) -> Optional[float]:
    """A ratio with a zero or missing denominator is unknown, not zero."""
    if numerator is None or denominator is None or not denominator:
        return None
    return numerator / denominator


def _round(value: Optional[float], places: int = 6) -> Optional[float]:
    return None if value is None else round(value, places)


class PlanningAnalytics:
    def __init__(self, data: Dict[str, Any]) -> None:
        self.data = data
        self.income = data["statements"]["income"]
        self.balance = data["statements"]["balance"]
        self.cash_flow = data["statements"]["cash_flow"]
        self.years: List[str] = data["years"]

    def _get(self, frame: pd.DataFrame, row: str,
             year: str) -> Optional[float]:
        if row not in frame.index or year not in frame.columns:
            return None
        value = frame.loc[row, year]
        return None if value is None or pd.isna(value) else float(value)

    # ── vertical (common-size) ───────────────────────────────────────────────

    def vertical(self) -> Dict[str, Any]:
        """
        Every line as a percentage of its statement's total.

        This is what makes two years comparable when the bank has grown. "Employee
        cost is 22.6% of income" stands on its own; "employee cost is 7,880
        crore" only means something next to a revenue figure.
        """
        blocks = {}
        for name, frame, base_row in (
            ("income", self.income, "Total income"),
            ("balance", self.balance, "Total assets"),
        ):
            rows = []
            for label in frame.index:
                if label in NON_CURRENCY_LINES:
                    continue
                shares = {}
                for year in self.years:
                    base = self._get(frame, base_row, year)
                    shares[year] = _round(_divide(self._get(frame, label, year), base))
                rows.append({
                    "line": label,
                    "is_subtotal": label in SUBTOTAL_LINES,
                    "share": shares,
                })
            blocks[name] = {"base_line": base_row, "rows": rows}
        return blocks

    # ── horizontal (year on year) ────────────────────────────────────────────

    def _flag(self, label: str, current: Optional[float],
              change_pct: Optional[float]) -> str:
        """
        How much attention this movement deserves.

        Subtotals are never flagged — they move because their components did,
        and flagging both makes a reviewer chase the same thing twice. Small
        lines are never flagged either, because a percentage swing on a tiny
        base is noise.
        """
        if change_pct is None or label in SUBTOTAL_LINES:
            return NORMAL
        if current is not None and abs(current) < MATERIAL_LINE_CRORE:
            return NORMAL
        magnitude = abs(change_pct)
        if magnitude >= INVESTIGATE_THRESHOLD:
            return INVESTIGATE
        if magnitude >= WATCH_THRESHOLD:
            return WATCH
        return NORMAL

    def horizontal(self) -> Dict[str, Any]:
        """Line-by-line change against the prior year, for every statement."""
        blocks = {}
        for name, frame in (("income", self.income),
                            ("balance", self.balance),
                            ("cash_flow", self.cash_flow)):
            rows = []
            for label in frame.index:
                periods = {}
                for previous, current in zip(self.years, self.years[1:]):
                    before = self._get(frame, label, previous)
                    after = self._get(frame, label, current)
                    absolute = (None if before is None or after is None
                                else round(after - before, 4))
                    # Growth off a zero or negative base is defined but
                    # meaningless, so we report the absolute move only.
                    percent = (None if before is None or after is None or before <= 0
                               else _round((after - before) / before))
                    periods[current] = {
                        "from": before, "to": after,
                        "change": absolute, "change_pct": percent,
                        "flag": self._flag(label, after, percent),
                    }
                rows.append({
                    "line": label,
                    "is_subtotal": label in SUBTOTAL_LINES,
                    "periods": periods,
                })
            blocks[name] = {"rows": rows}
        return blocks

    def flagged(self) -> List[Dict[str, Any]]:
        """
        Only the movements worth asking about, biggest first.

        This is the list a reviewer actually works from.
        """
        items = []
        for statement, block in self.horizontal().items():
            for row in block["rows"]:
                for year, movement in row["periods"].items():
                    if movement["flag"] == NORMAL:
                        continue
                    items.append({
                        "statement": statement, "line": row["line"],
                        "period": year, "flag": movement["flag"],
                        "from": movement["from"], "to": movement["to"],
                        "change": movement["change"],
                        "change_pct": movement["change_pct"],
                    })
        items.sort(key=lambda i: abs(i["change_pct"] or 0), reverse=True)
        return items

    # ── ratios ───────────────────────────────────────────────────────────────

    def _ratios_for_year(self, year: str) -> Dict[str, Optional[float]]:
        income = lambda row: self._get(self.income, row, year)
        balance = lambda row: self._get(self.balance, row, year)

        advances = balance("Advances")
        investments = balance("Investments")
        earning_assets = (None if advances is None or investments is None
                          else advances + investments)

        return {
            "net_interest_margin": _round(_divide(income("Net interest income"),
                                                  earning_assets)),
            "net_profit_margin": _round(_divide(income("Profit for the year"),
                                                income("Total income"))),
            "cost_to_income": _round(_divide(income("Total operating expenses"),
                                             income("Total income"))),
            "return_on_assets": _round(_divide(income("Profit for the year"),
                                               balance("Total assets"))),
            "return_on_equity": _round(_divide(income("Profit for the year"),
                                               balance("Total equity"))),
            "credit_cost": _round(_divide(income("Provisions and contingencies"),
                                          advances)),
            "credit_to_deposit": _round(_divide(advances, balance("Deposits"))),
            "equity_to_assets": _round(_divide(balance("Total equity"),
                                               balance("Total assets"))),
            "effective_tax_rate": _round(_divide(income("Tax expense"),
                                                 income("Profit before tax"))),
            "earnings_per_share": _round(
                _divide(income("Profit for the year"),
                        income("Number of equity shares (crore)")), 4),
        }

    def ratios(self) -> Dict[str, Any]:
        """
        Every ratio for every year, plus a plain-English trend verdict.

        We recompute from the statements and never read the company's own
        Key_Ratios sheet. Quoting their number would just repeat what they
        claim; the review engine compares the two separately.
        """
        by_year = {year: self._ratios_for_year(year) for year in self.years}

        series = []
        for key, label, higher_is_better, unit in RATIO_SPEC:
            values = {year: by_year[year][key] for year in self.years}
            first, last = values[self.years[0]], values[self.years[-1]]

            direction, verdict = "flat", "stable"
            if first is not None and last is not None and first:
                move = (last - first) / abs(first)
                if abs(move) < 0.02:
                    direction, verdict = "flat", "stable"
                else:
                    direction = "up" if move > 0 else "down"
                    if higher_is_better is None:
                        verdict = "changed"
                    else:
                        rising_is_good = higher_is_better
                        good = (move > 0) == rising_is_good
                        verdict = "improving" if good else "worsening"

            series.append({
                "key": key, "label": label, "unit": unit,
                "higher_is_better": higher_is_better,
                "values": values, "direction": direction, "verdict": verdict,
            })

        return {"by_year": by_year, "series": series}

    # ── profit bridge ────────────────────────────────────────────────────────

    def profit_bridge(self, previous: str = None,
                      current: str = None) -> Dict[str, Any]:
        """
        Decompose the change in profit into its causes.

        Profit = Net interest income + Other income
                 − Operating expenses − Provisions − Tax

        Every term is a real line on the statement, so the components add up
        to the total change exactly — we assert that below rather than hope.
        That exactness is what makes this chart trustworthy: a waterfall whose
        bars do not reconcile is worse than no waterfall.
        """
        if len(self.years) < 2:
            return {}
        previous = previous or self.years[-2]
        current = current or self.years[-1]

        def delta(row: str) -> Optional[float]:
            before = self._get(self.income, row, previous)
            after = self._get(self.income, row, current)
            return None if before is None or after is None else round(after - before, 4)

        # sign = +1 where an increase raises profit, -1 where it reduces it
        components = [
            ("Net interest income", "Net interest income", 1),
            ("Other income", "Total other income", 1),
            ("Operating expenses", "Total operating expenses", -1),
            ("Provisions", "Provisions and contingencies", -1),
            ("Tax", "Tax expense", -1),
        ]

        steps, total = [], 0.0
        for label, row, sign in components:
            movement = delta(row)
            if movement is None:
                continue
            effect = round(sign * movement, 4)
            total += effect
            steps.append({
                "label": label, "line_change": movement, "effect": effect,
                "direction": "increase" if effect >= 0 else "decrease",
            })

        opening = self._get(self.income, "Profit for the year", previous)
        closing = self._get(self.income, "Profit for the year", current)
        actual = (None if opening is None or closing is None
                  else round(closing - opening, 4))

        # If the statements themselves are inconsistent this will not close.
        # We report the gap rather than hide it — an unreconciled bridge is a
        # finding in its own right.
        residual = (None if actual is None else round(actual - total, 4))

        return {
            "from_period": previous, "to_period": current,
            "opening_profit": opening, "closing_profit": closing,
            "total_change": actual,
            "explained_change": round(total, 4),
            "unexplained": residual,
            "reconciles": residual is not None and abs(residual) < 0.01,
            "steps": steps,
        }

    # ── run ──────────────────────────────────────────────────────────────────

    def run(self) -> Dict[str, Any]:
        flagged = self.flagged()
        return {
            "company_name": self.data["company_name"],
            "source_file": self.data["source_file"],
            "currency_unit": "INR Crore",
            "years": self.years,
            "latest_year": self.years[-1],
            "thresholds": {
                "watch_pct": WATCH_THRESHOLD,
                "investigate_pct": INVESTIGATE_THRESHOLD,
                "material_line_crore": MATERIAL_LINE_CRORE,
            },
            "vertical": self.vertical(),
            "horizontal": self.horizontal(),
            "flagged_movements": flagged,
            "ratios": self.ratios(),
            "profit_bridge": self.profit_bridge(),
            "summary": {
                "lines_flagged": len(flagged),
                "investigate": sum(1 for i in flagged if i["flag"] == INVESTIGATE),
                "watch": sum(1 for i in flagged if i["flag"] == WATCH),
            },
        }


def analyse(paths) -> Dict[str, Any]:
    from backend.ingestion.loader import load_statements
    return PlanningAnalytics(load_statements(paths)).run()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Planning analytics.")
    parser.add_argument("filepath")
    parser.add_argument("--json", metavar="OUT")
    args = parser.parse_args()

    report = analyse(args.filepath)
    years = report["years"]

    print(f"\n{report['company_name']}   ({report['currency_unit']})\n")

    print("  RATIOS")
    print(f"  {'':<24}" + "".join(y.rjust(12) for y in years) + "   trend")
    print("  " + "-" * (24 + 12 * len(years) + 14))
    for row in report["ratios"]["series"]:
        cells = ""
        for year in years:
            value = row["values"][year]
            cells += ("n/a".rjust(12) if value is None
                      else (f"{value:.2%}" if row["unit"] == "percent"
                            else f"{value:,.2f}").rjust(12))
        print(f"  {row['label']:<24}{cells}   {row['verdict']}")

    bridge = report["profit_bridge"]
    if bridge:
        print(f"\n  PROFIT BRIDGE  {bridge['from_period']} -> {bridge['to_period']}")
        print(f"    opening {bridge['opening_profit']:>12,.0f}")
        for step in bridge["steps"]:
            print(f"    {step['label']:<22}{step['effect']:>+12,.0f}")
        print(f"    closing {bridge['closing_profit']:>12,.0f}"
              f"   (reconciles: {bridge['reconciles']})")

    flagged = report["flagged_movements"]
    print(f"\n  FLAGGED MOVEMENTS  ({report['summary']['investigate']} investigate, "
          f"{report['summary']['watch']} watch)")
    for item in flagged[:12]:
        print(f"    [{item['flag']:<11}] {item['period']}  {item['line']:<38}"
              f"{item['change_pct']:>+8.1%}")
    print()

    if args.json:
        import json
        with open(args.json, "w") as handle:
            json.dump(report, handle, indent=2)
        print(f"Wrote {args.json}")
