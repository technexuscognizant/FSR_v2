"""
frontend/pages/2_Analytics.py
=============================
Planning analytics: ratios, year-on-year comparison, flagged movements,
profit bridge.

OWNERSHIP: Person B. Person A does not edit this file.

STATUS: working baseline. Every number below is real — it reads
GET /analytics/{session_id}. Charts are the part still to build; see the
TODO markers. Replace them, do not restructure the page around them.
"""

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[2]
    )
)

import pandas as pd
import streamlit as st

from frontend import theme as T
from frontend import ui
from frontend.statements_client import (
    ApiError,
    statements_api,
)


ui.page_setup(
    "Analytics",
    "📊",
)

session_id, company = ui.require_session()

ui.sidebar_status()

ui.page_header(
    "Planning analytics",
    f"{company} · year-on-year comparison",
)


try:

    report = statements_api.analytics(
        session_id
    )

except ApiError as error:

    st.error(
        str(error)
    )

    st.stop()


years = report["years"]
summary = report["summary"]
bridge = report["profit_bridge"]


ui.metric_strip(
    [
        (
            "Periods",
            str(len(years)),
        ),
        (
            "Lines flagged",
            str(summary["lines_flagged"]),
            "Movements large enough to ask about",
        ),
        (
            "Investigate",
            str(summary["investigate"]),
            (
                f"Moved more than "
                f"{report['thresholds']['investigate_pct']:.0%}"
            ),
        ),
        (
            "Watch",
            str(summary["watch"]),
            (
                f"Moved more than "
                f"{report['thresholds']['watch_pct']:.0%}"
            ),
        ),
        (
            "Profit change",
            (
                T.signed_crore(
                    bridge.get("total_change")
                )
                if bridge
                else T.EMPTY
            ),
            (
                f"{bridge.get('from_period')} to "
                f"{bridge.get('to_period')}"
                if bridge
                else None
            ),
        ),
    ]
)


# ── ratios ───────────────────────────────────────────────────────────────────

ui.section(
    "Key ratios",
    (
        "recomputed from the statements, not read from the "
        "company's own ratio sheet"
    ),
)


st.dataframe(
    pd.DataFrame(
        [
            {
                "Ratio": row["label"],
                **{
                    year: T.ratio_value(
                        row["values"][year],
                        row["unit"],
                    )
                    for year in years
                },
                "Trend": T.verdict_badge(
                    row["verdict"]
                ),
            }
            for row in report["ratios"]["series"]
        ]
    ),
    use_container_width=True,
    hide_index=True,
)


ui.unit_note(
    "Percentages shown to two decimal places. Trend compares the "
    "first and last period."
)


# TODO Person B: ratio trend lines across the three years.
# Data is already here: report["ratios"]["series"][i]["values"] is
# {year: value}. Use one line per ratio, small multiples rather than one
# crowded chart.


# ── flagged movements ────────────────────────────────────────────────────────

ui.section(
    "Flagged movements",
    "the lines worth asking about, largest first",
)


flagged = report["flagged_movements"]


if not flagged:

    st.success(
        "No line moved more than the threshold. Nothing to explain."
    )

else:

    only_investigate = st.toggle(
        "Investigate only",
        value=False,
    )

    rows = [
        f
        for f in flagged
        if (
            not only_investigate
            or f["flag"] == "INVESTIGATE"
        )
    ]

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "": T.FLAG_ICON.get(
                        f["flag"],
                        "⚪",
                    ),
                    "Period": f["period"],
                    "Statement":
                        f["statement"]
                        .replace("_", " ")
                        .title(),
                    "Line": f["line"],
                    "From": f["from"],
                    "To": f["to"],
                    "Change": f["change"],
                    "Change %": f["change_pct"],
                }
                for f in rows
            ]
        ),
        use_container_width=True,
        hide_index=True,
        column_config={
            "From":
                st.column_config.NumberColumn(
                    format="%.0f"
                ),
            "To":
                st.column_config.NumberColumn(
                    format="%.0f"
                ),
            "Change":
                st.column_config.NumberColumn(
                    format="%+.0f"
                ),
            "Change %":
                st.column_config.NumberColumn(
                    format="%+.1f%%"
                ),
        },
    )

    st.caption(
        f"Subtotals and lines below "
        f"{report['thresholds']['material_line_crore']:,.0f} crore "
        f"are not flagged — a large percentage move on a small base "
        f"is noise, and flagging a subtotal duplicates its components."
    )


# ── profit bridge ────────────────────────────────────────────────────────────

if bridge:

    ui.section(
        "Profit bridge",
        (
            f"what moved profit from "
            f"{bridge['from_period']} to "
            f"{bridge['to_period']}"
        ),
    )

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Step":
                        f"Profit {bridge['from_period']}",
                    "Effect":
                        bridge["opening_profit"],
                }
            ]
            +
            [
                {
                    "Step": s["label"],
                    "Effect": s["effect"],
                }
                for s in bridge["steps"]
            ]
            +
            [
                {
                    "Step":
                        f"Profit {bridge['to_period']}",
                    "Effect":
                        bridge["closing_profit"],
                }
            ]
        ),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Effect":
                st.column_config.NumberColumn(
                    format="%+.0f"
                )
        },
    )

    if bridge["reconciles"]:

        st.caption(
            "The components reconcile exactly to the total change in "
            "profit — every bar is a real line on the income statement."
        )

    else:

        st.warning(
            f"The components do not reconcile: "
            f"{T.signed_crore(bridge['unexplained'])} crore unexplained. "
            f"That gap is itself a finding."
        )

    # TODO Person B: replace the table above with a waterfall chart.
    # bridge["steps"] gives label / effect / direction. Green for increases,
    # red for decreases, navy for the opening and closing totals. This is the
    # one chart worth real effort.


# ── common-size ──────────────────────────────────────────────────────────────

ui.section(
    "Common-size analysis",
    "every line as a share of its statement total",
)


which = st.radio(
    "Statement",
    [
        "income",
        "balance",
    ],
    horizontal=True,
    format_func=lambda k:
        "Income statement"
        if k == "income"
        else "Balance sheet",
)


block = report["vertical"][which]


st.dataframe(
    pd.DataFrame(
        [
            {
                "Line": row["line"],
                **{
                    year: T.pct(
                        row["share"][year]
                    )
                    for year in years
                },
            }
            for row in block["rows"]
        ]
    ),
    use_container_width=True,
    hide_index=True,
)


st.caption(
    f"Each line as a percentage of {block['base_line']}. "
    f"This is what makes {years[0]} and {years[-1]} comparable "
    f"despite the balance sheet having grown."
)


# TODO Person B: stacked bars for cost structure as a share of income, by year.