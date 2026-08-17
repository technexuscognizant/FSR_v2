"""Peer comparison dashboard."""

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[2]
    ),
)

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from frontend.statements_client import (
    ApiError,
    statements_api,
)

from frontend import theme as T
from frontend import ui


ui.page_setup(
    "Peer Comparison",
    "⚖",
)

session_id, company = ui.require_session()

ui.sidebar_status()

ui.page_header(
    "Peer comparison",
    f"{company} · same metrics, same methodology",
)


sessions = statements_api.sessions()

others = [
    s
    for s in sessions
    if s["session_id"] != session_id
]


if not others:

    ui.insight(
        "Add a peer",
        "Upload a second company on the landing page "
        "to unlock benchmarking.",
    )

    st.stop()


names = {
    s["session_id"]:
        s["company_name"]
    for s in others
}


peer_id = st.selectbox(
    "Compare against",
    list(names),
    format_func=lambda sid:
        names[sid],
)


try:

    comparison = statements_api.compare(
        session_id,
        peer_id,
    )

except ApiError as error:

    st.error(
        str(error)
    )

    st.stop()


first, second = comparison[
    "companies"
]

scorecard = comparison[
    "scorecard"
]


ui.kpi_html(
    [
        (
            first,
            f"{scorecard['wins'][first]}",
            "metrics led",
        ),
        (
            second,
            f"{scorecard['wins'][second]}",
            "metrics led",
        ),
        (
            "Metrics scored",
            f"{scorecard['metrics_scored']}",
            "directional benchmark",
        ),
        (
            "Method",
            "Same",
            "recomputed from statements",
        ),
    ]
)


# ─────────────────────────────────────────────────────────────────────────────
# VISUAL BENCHMARK
# ─────────────────────────────────────────────────────────────────────────────

ui.section(
    "Benchmark map",
    "where each company leads or trails",
)


metrics = comparison[
    "metrics"
]


labels = [
    m["label"]
    for m in metrics
]


a_values = []

b_values = []


for row in metrics:

    a_values.append(
        row["values"].get(
            first
        )
    )

    b_values.append(
        row["values"].get(
            second
        )
    )


index_a = []

index_b = []


for a, b in zip(
    a_values,
    b_values,
):

    if (
        a is None
        or b is None
        or a == b
    ):

        index_a.append(0)

        index_b.append(0)

    else:

        scale = max(
            abs(a),
            abs(b),
            1e-9,
        )

        index_a.append(
            (a / scale) * 100
        )

        index_b.append(
            (b / scale) * 100
        )


fig = go.Figure()


fig.add_trace(
    go.Bar(
        name=first,
        x=index_a,
        y=labels,
        orientation="h",
        marker_color=T.NAVY,
    )
)


fig.add_trace(
    go.Bar(
        name=second,
        x=[
            -x
            for x in index_b
        ],
        y=labels,
        orientation="h",
        marker_color="#8FB3D9",
    )
)


fig.update_layout(

    barmode="overlay",

    height=max(
        430,
        len(labels) * 44,
    ),

    xaxis=dict(
        range=[
            -105,
            105,
        ],
        tickvals=[
            -100,
            -50,
            0,
            50,
            100,
        ],
        ticktext=[
            second,
            "",
            "",
            "",
            first,
        ],
        title=None,
    ),

    yaxis=dict(
        autorange="reversed",
        title=None,
    ),

    margin=dict(
        l=10,
        r=10,
        t=10,
        b=20,
    ),

    legend=dict(
        orientation="h",
        y=1.06,
        x=0,
    ),

    plot_bgcolor="white",

    paper_bgcolor="white",
)


st.plotly_chart(
    fig,
    use_container_width=True,
    config={
        "displayModeBar": False
    },
)


st.caption(
    "Bars are normalized within each metric for visual comparison. "
    "The exact values remain available below."
)


# ─────────────────────────────────────────────────────────────────────────────
# SCORECARD
# ─────────────────────────────────────────────────────────────────────────────

ui.section(
    "Exact scorecard",
    "recomputed figures and winner",
)


st.dataframe(
    pd.DataFrame(
        [
            {
                "Metric": row["label"],
                first:
                    ui.render_metric(
                        row,
                        first,
                    ),
                second:
                    ui.render_metric(
                        row,
                        second,
                    ),
                "Leader":
                    row["leader"]
                    or "Not scored",
            }
            for row in metrics
        ]
    ),
    use_container_width=True,
    hide_index=True,
)


ui.insight(
    "How to read this",
    "A metric leader is not automatically a better investment. "
    "Profitability, growth, efficiency and risk can trade off "
    "against one another. Use the benchmark as a discussion starter, "
    "then return to the review and analytics pages for the evidence.",
)