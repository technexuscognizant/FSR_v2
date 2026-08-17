"""
frontend/pages/5_Assistant.py
=============================
Ask questions about the loaded company's review.

OWNERSHIP: Person B. Person A does not edit this file.

STATUS: scaffold wired to POST /assistant/{session_id}/ask, which currently
returns a placeholder answer. Once the backend is implemented this page needs
no changes — the response shape is already final.
"""

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[2]
    )
)

import streamlit as st

from frontend import theme as T
from frontend import ui
from frontend.statements_client import (
    ApiError,
    statements_api,
)


ui.page_setup(
    "Assistant",
    "💬",
)

session_id, company = ui.require_session()

ui.sidebar_status()

ui.page_header(
    "Ask about this review",
    company,
)


st.caption(
    "The assistant only sees the review findings and the statement "
    "figures. It never calculates — every number it writes is checked "
    "against the figures we supplied, and anything unverified is "
    "flagged."
)


if "chat" not in st.session_state:

    st.session_state["chat"] = []


try:

    suggestions = (
        statements_api
        .assistant_suggestions()
        ["questions"]
    )

except ApiError:

    suggestions = []


if (
    suggestions
    and not st.session_state["chat"]
):

    ui.section(
        "Try one of these"
    )

    columns = st.columns(
        len(
            suggestions[:3]
        )
    )

    for column, question in zip(
        columns,
        suggestions[:3],
    ):

        if column.button(
            question,
            use_container_width=True,
        ):

            st.session_state[
                "pending"
            ] = question

            st.rerun()


for entry in st.session_state["chat"]:

    with st.chat_message(
        entry["role"]
    ):

        st.write(
            entry["content"]
        )

        if entry.get(
            "flagged"
        ):

            st.error(
                "Unverified figures: "
                + ", ".join(
                    entry["flagged"]
                )
            )


pending = st.session_state.pop(
    "pending",
    None,
)


typed = st.chat_input(
    "Ask about the findings, the numbers, or a term you do not recognise"
)


question = (
    pending
    or typed
)


if question:

    st.session_state[
        "chat"
    ].append(
        {
            "role": "user",
            "content": question,
        }
    )

    with st.spinner(
        "Reading the review…"
    ):

        try:

            reply = (
                statements_api
                .assistant_ask(
                    session_id,
                    question,
                )
            )

        except ApiError as error:

            st.error(
                str(error)
            )

            st.stop()


    st.session_state[
        "chat"
    ].append(
        {
            "role": "assistant",
            "content": reply["answer"],
            "flagged":
                reply.get(
                    "unverified_numbers"
                )
                or [],
        }
    )

    st.rerun()


if (
    st.session_state["chat"]
    and st.button(
        "Clear conversation"
    )
):

    st.session_state[
        "chat"
    ] = []

    st.rerun()