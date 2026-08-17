"""
frontend/theme.py
=================
Design tokens and number formatting. The single source of truth for how this
application looks.

OWNERSHIP: shared, and FROZEN after Phase 2 kickoff. If you need a new colour
or formatter, add it here once and tell the other developer. Do not define
colours inside a page file — that is how a UI ends up with four slightly
different blues.

────────────────────────────────────────────────────────────────────────────
THE DESIGN RULES
────────────────────────────────────────────────────────────────────────────
1. Colour carries information or it is not used. Navy is structure. Green,
   amber and red mean pass, warn and fail — nothing else may use them.
2. Numbers are right-aligned, labels are left-aligned, always.
3. Percentages travel from the backend as FRACTIONS (0.2711). They are
   formatted here, at the edge, and nowhere else.
4. Units appear once per table, not once per cell.
"""

from __future__ import annotations

from typing import Optional


# ── palette ──────────────────────────────────────────────────────────────────

NAVY = "#1B2A4A"
BLUE = "#2563EB"
INK = "#111827"
MUTED = "#64748B"
RULE = "#CBD5E1"
SURFACE = "#F8FAFC"
TINT = "#EFF6FF"

# Status colours.
GREEN = "#16A34A"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#64748B"


STATUS_COLOUR = {
    "PASS": GREEN,
    "WARN": AMBER,
    "FAIL": RED,
    "INFO": SLATE,
}

STATUS_ICON = {
    "PASS": "🟢",
    "WARN": "🟡",
    "FAIL": "🔴",
    "INFO": "⚪",
}


FLAG_COLOUR = {
    "NORMAL": SLATE,
    "WATCH": AMBER,
    "INVESTIGATE": RED,
}

FLAG_ICON = {
    "NORMAL": "⚪",
    "WATCH": "🟡",
    "INVESTIGATE": "🔴",
}


RISK_ICON = {
    "LOW": "🟢",
    "MEDIUM": "🟡",
    "HIGH": "🔴",
}


VERDICT_ICON = {
    "improving": "▲",
    "worsening": "▼",
    "stable": "▬",
    "changed": "◆",
}


VERDICT_COLOUR = {
    "improving": GREEN,
    "worsening": RED,
    "stable": MUTED,
    "changed": MUTED,
}


UNIT_LABEL = "INR Crore"


# ── number formatting ────────────────────────────────────────────────────────

EMPTY = "—"


def pct(
    value: Optional[float],
    places: int = 2,
) -> str:
    """0.2711 -> '27.11%'. The backend never sends 27.11."""
    return (
        EMPTY
        if value is None
        else f"{value * 100:.{places}f}%"
    )


def signed_pct(
    value: Optional[float],
    places: int = 1,
) -> str:
    return (
        EMPTY
        if value is None
        else f"{value * 100:+.{places}f}%"
    )


def crore(
    value: Optional[float],
    places: int = 0,
) -> str:
    """Bare number — the unit belongs in the column header, not the cell."""
    return (
        EMPTY
        if value is None
        else f"{value:,.{places}f}"
    )


def signed_crore(
    value: Optional[float],
    places: int = 0,
) -> str:
    return (
        EMPTY
        if value is None
        else f"{value:+,.{places}f}"
    )


def rupees(
    value: Optional[float],
    places: int = 2,
) -> str:
    return (
        EMPTY
        if value is None
        else f"{value:,.{places}f}"
    )


def ratio_value(
    value: Optional[float],
    unit: str,
) -> str:

    if value is None:
        return EMPTY

    if unit == "percent":
        return pct(value)

    if unit == "rupees":
        return rupees(value)

    if unit == "crore":
        return crore(value)

    return f"{value:,.2f}"


def verdict_badge(
    verdict: str,
) -> str:

    icon = VERDICT_ICON.get(
        verdict,
        "",
    )

    return f"{icon} {verdict}".strip()


# ── CSS injected once per page ───────────────────────────────────────────────

CSS = f"""
<style>

  html, body, [class*="css"] {{
      font-feature-settings: "tnum" 1, "lnum" 1;
  }}

  [data-testid="stMetricValue"] {{
      font-feature-settings: "tnum" 1;
      color: {NAVY};
  }}

  [data-testid="stMetricLabel"] {{
      color: {MUTED};
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
  }}

  h1, h2, h3 {{
      color: {NAVY};
      letter-spacing: -0.01em;
  }}

  .stDataFrame td,
  .stDataFrame th {{
      font-feature-settings: "tnum" 1;
  }}

  hr {{
      border-color: {RULE};
  }}

  .block-container {{
      padding-top: 2.2rem;
      max-width: 1400px;
  }}

  .stTabs [data-baseweb="tab-list"] {{
      gap: 1.6rem;
  }}

  details > summary {{
      font-weight: 600;
  }}

</style>
"""