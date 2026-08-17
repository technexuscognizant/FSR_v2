"""
frontend/ui.py
==============
Shared page furniture and the components used on more than one page.

OWNERSHIP: shared, and FROZEN after Phase 2 kickoff.

Everything here is already written and working. If you need a NEW shared
component, tell the other developer before adding it. Anything used by only
one page belongs in that page file, not here — this file exists to stop two
people writing the same table twice, not to collect every helper.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st

from frontend import theme as T


# ── page furniture ───────────────────────────────────────────────────────────

def page_setup(title: str, icon: str = "🏦") -> None:
    """Call once at the top of every page, before anything is rendered."""
    st.set_page_config(
        page_title=f"{title} · Statement Reviewer",
        page_icon=icon,
        layout="wide",
    )
    st.markdown(T.CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(
        f"<h2 style='margin:0 0 2px 0;color:{T.NAVY}'>{title}</h2>"
        + (
            f"<p style='color:{T.MUTED};margin:0 0 18px 0;font-size:0.95rem'>"
            f"{subtitle}</p>"
            if subtitle
            else "<div style='height:14px'></div>"
        ),
        unsafe_allow_html=True,
    )


def section(title: str, hint: str = "") -> None:
    """A labelled band between blocks. Keeps long pages navigable."""
    st.markdown(
        f"<div style='margin:22px 0 8px 0'>"
        f"<span style='color:{T.NAVY};font-weight:600;font-size:1.02rem'>{title}</span>"
        + (
            f"<span style='color:{T.MUTED};font-size:0.85rem'> — {hint}</span>"
            if hint
            else ""
        )
        + "</div>",
        unsafe_allow_html=True,
    )


def unit_note(text: str = None) -> None:
    """Units belong once per table, in a caption — not in every cell."""
    st.caption(
        text or f"All amounts in {T.UNIT_LABEL} unless stated otherwise."
    )


# ── session plumbing ─────────────────────────────────────────────────────────

def remember_session(result: Dict[str, Any]) -> None:
    st.session_state["session_id"] = result["session_id"]
    st.session_state["company_name"] = result["company_name"]


def require_session() -> tuple[str, str]:
    """Pages after the first need a company loaded. Send the user back."""
    session_id = st.session_state.get("session_id")

    if not session_id:
        st.warning(
            "No company loaded. Open **Upload & Review** first."
        )
        st.stop()

    return (
        session_id,
        st.session_state.get("company_name", ""),
    )


def sidebar_status() -> None:
    with st.sidebar:
        name = st.session_state.get("company_name")

        st.markdown(
            f"<div style='color:{T.MUTED};font-size:0.72rem;"
            f"text-transform:uppercase;letter-spacing:0.06em'>"
            f"Loaded</div>",
            unsafe_allow_html=True,
        )

        st.markdown(
            f"**{name}**"
            if name
            else "_nothing yet_"
        )

        st.divider()

        st.caption(
            "All arithmetic is computed in Python. The language model "
            "only writes commentary about verified figures."
        )


# ── status blocks ────────────────────────────────────────────────────────────

def verdict_banner(report: Dict[str, Any]) -> None:
    summary = report["summary"]

    if summary["FAIL"]:

        st.error(
            f"**{report['verdict']}** — "
            f"{summary['FAIL']} failed check(s), "
            f"{summary['root_cause_failures']} distinct "
            f"defect(s)."
        )

    elif summary["WARN"]:

        st.warning(
            f"**{report['verdict']}** — "
            f"{summary['WARN']} rounding "
            f"difference(s) noted."
        )

    else:

        st.success(
            f"**{report['verdict']}** — "
            f"all {summary['total_checks']} checks passed."
        )


def metric_strip(items: List[tuple]) -> None:
    """
    A row of metrics. items = [(label, value, help_or_None), ...]

    Every page opens with one of these so a user always knows where they are
    without scrolling.
    """
    columns = st.columns(len(items))

    for column, entry in zip(
        columns,
        items,
    ):
        label = entry[0]
        value = entry[1]
        help_text = (
            entry[2]
            if len(entry) > 2
            else None
        )

        column.metric(
            label,
            value,
            help=help_text,
        )


def findings_by_category(
    report: Dict[str, Any],
) -> None:
    """
    One expander per category (A–E), opened only when it holds something the
    reviewer needs to look at. Collapsed-by-default is deliberate: 91 checks
    shown at once is noise, not transparency.
    """
    categories = sorted(
        {
            f["category"]
            for f in report["findings"]
        }
    )

    for category in categories:

        items = [
            f
            for f in report["findings"]
            if f["category"] == category
        ]

        fails = sum(
            1
            for f in items
            if f["status"] == "FAIL"
        )

        warns = sum(
            1
            for f in items
            if f["status"] == "WARN"
        )

        infos = sum(
            1
            for f in items
            if f["status"] == "INFO"
        )

        badge = (
            f"🔴 {fails} fail"
            if fails
            else
            f"🟡 {warns} warn"
            if warns
            else
            f"⚪ {infos} note"
            if infos
            else
            "🟢 clean"
        )

        with st.expander(
            f"{category}  —  {badge}",
            expanded=bool(
                fails or warns
            ),
        ):

            hide_knock_on = st.checkbox(
                "Hide knock-on failures",
                value=True,
                key=f"hide_{category}",
                help=(
                    "One bad cell can break several checks. "
                    "This shows only the root cause of each defect."
                ),
            )

            shown = [
                f
                for f in items
                if f["root_cause"]
                or not hide_knock_on
            ]

            if not shown:
                st.write(
                    "Nothing to show."
                )
                continue

            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "": T.STATUS_ICON.get(
                                f["status"],
                                "⚪",
                            ),
                            "Period": f["period"],
                            "Statement": f["statement"],
                            "Rule": f["rule"],
                            "Expected": f["expected"],
                            "Found": f["found"],
                            "Difference": f["delta"],
                            "Root cause":
                                "Yes"
                                if f["root_cause"]
                                else "No",
                            "Note": f["note"],
                        }
                        for f in shown
                    ]
                ),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Expected":
                        st.column_config.NumberColumn(
                            format="%.2f"
                        ),
                    "Found":
                        st.column_config.NumberColumn(
                            format="%.2f"
                        ),
                    "Difference":
                        st.column_config.NumberColumn(
                            format="%.2f"
                        ),
                    "Note":
                        st.column_config.TextColumn(
                            width="large"
                        ),
                },
            )


# ── narrative ────────────────────────────────────────────────────────────────

def source_label(source: str) -> str:
    """
    Readable provenance. The raw tag ('template_fallback (HTTPStatusError)')
    is right for a log and wrong for something a reviewer reads.
    """
    if source.startswith("gemini:"):
        return f"AI ({source.split(':', 1)[1]})"

    if source.startswith("template_fallback"):
        return "engine-written (AI unavailable)"

    if source == "template_no_api_key":
        return "engine-written (no AI configured)"

    return "engine-written"


def narrative_section(
    section_data: Dict[str, Any],
) -> None:

    flagged = (
        section_data["number_check"]
        == "FLAGGED"
    )

    icon = T.RISK_ICON.get(
        section_data["risk_level"],
        "⚪",
    )

    label = (
        f"{icon} "
        f"{section_data['section_code']} · "
        f"{section_data['heading']}"
        + (
            "   ⚠️ unverified figures"
            if flagged
            else ""
        )
    )

    with st.expander(
        label,
        expanded=True,
    ):

        st.write(
            section_data["commentary"]
        )

        left, right = st.columns(
            [3, 2]
        )

        left.caption(
            f"Risk: **{section_data['risk_level']}** · "
            f"Source: "
            f"{source_label(section_data['source'])}"
        )

        if flagged:

            right.error(
                "Unverified: "
                + ", ".join(
                    section_data[
                        "unverified_numbers"
                    ]
                )
            )

        else:

            right.caption(
                "Every figure checked ✓"
            )


# ── peer comparison ──────────────────────────────────────────────────────────

def render_metric(
    row: Dict[str, Any],
    company: str,
) -> str:
    """Format one peer-comparison cell using the unit the backend declared."""
    return T.ratio_value(
        row["values"].get(company),
        row["unit"],
    )