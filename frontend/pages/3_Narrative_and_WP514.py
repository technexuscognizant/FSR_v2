"""Executive narrative and WP-514 workpaper page."""

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[2]
    ),
)

import streamlit as st

from frontend.statements_client import (
    ApiError,
    statements_api,
)

from frontend import ui


ui.page_setup(
    "Narrative & WP-514",
    "📄",
)

session_id, company = ui.require_session()

ui.sidebar_status()

ui.page_header(
    "Review narrative",
    f"{company} · evidence → explanation → workpaper",
)


with st.spinner(
    "Preparing verified commentary…"
):

    try:

        report = statements_api.review(
            session_id
        )

        narrative = statements_api.narrative(
            session_id
        )

    except ApiError as error:

        st.error(
            str(error)
        )

        st.stop()


ui.verdict_banner(
    report
)


summary = narrative["summary"]


ui.kpi_html(
    [
        (
            "Sections",
            summary["sections"],
            "review coverage",
        ),
        (
            "AI written",
            summary["ai_generated"],
            "model-generated commentary",
        ),
        (
            "Engine written",
            summary["template_fallback"],
            "deterministic fallback",
        ),
        (
            "Number flags",
            summary["number_check_flagged"],
            "unsupported figures",
        ),
    ]
)


if narrative["ai_enabled"]:

    ui.insight(
        "Evidence policy",
        f"Commentary is generated from figures verified in "
        f"the review. {summary['ai_generated']} of "
        f"{summary['sections']} sections are model-written. "
        f"The application checks the written numbers before "
        f"displaying them.",
    )

else:

    ui.insight(
        "AI unavailable",
        "The report remains complete: deterministic commentary "
        "is generated from verified figures. Connect the configured "
        "model to enable model-written explanations.",
    )


if summary["number_check_flagged"]:

    st.warning(
        f"{summary['number_check_flagged']} section(s) cite a "
        "figure that was not supplied to the model. Review those "
        "sections before relying on the wording."
    )


ui.section(
    "Executive narrative",
    "open a section only when you want the detail",
)


for section in narrative["sections"]:

    ui.narrative_section(
        section
    )


ui.section(
    "WP-514 workpaper",
    "download the evidence pack for review or sign-off",
)


left, right = st.columns(
    [2, 1]
)


with left:

    ui.card(
        "Audit-ready workbook",
        "The workbook contains the cover and sign-off page, "
        "every check across Sections A–E, and this commentary "
        "as Section F.",
        "↓",
    )


with right:

    if st.button(
        "Generate WP-514",
        type="primary",
        use_container_width=True,
    ):

        with st.spinner(
            "Assembling workpaper…"
        ):

            try:

                content, filename = (
                    statements_api.wp514(
                        session_id
                    )
                )

            except ApiError as error:

                st.error(
                    str(error)
                )

                st.stop()


        st.download_button(
            "⬇ Download workbook",
            data=content,
            file_name=filename,
            mime=(
                "application/vnd.openxmlformats-officedocument"
                ".spreadsheetml.sheet"
            ),
            type="primary",
            use_container_width=True,
        )

        st.success(
            "Workpaper ready."
        )