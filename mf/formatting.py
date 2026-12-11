"""Styler builders for the dashboard tables (kept free of Streamlit so they can be unit-tested)."""
from __future__ import annotations

import pandas as pd


def style_category_summary(show: pd.DataFrame, selected: str | None = None):
    """Number formats for the Overview category table (index = category). The `selected` category's row is
    shaded in its own CAT_COLORS hue at BAND_ALPHA, matching the highlighted bar and bubble."""
    from theme import BAND_ALPHA, CAT_COLORS
    styler = show.style.format({"1Y": "{:.1%}", "3Y CAGR": "{:.1%}", "5Y CAGR": "{:.1%}",
                                "Vol (3Y)": "{:.1%}", "Max DD (5Y)": "{:.1%}",
                                "Calmar (5Y)": "{:.2f}"})  # a text column is preformatted
    if selected in show.index and selected in CAT_COLORS:
        css = f"background-color: {hex_to_rgba(CAT_COLORS[selected], BAND_ALPHA)}; font-weight: 600"
        styler = styler.apply(lambda row: [css if row.name == selected else ""] * len(row), axis=1)
    return styler


def style_top10(top: pd.DataFrame):
    return top.style.format({"5Y CAGR": "{:.1%}", "Max DD (5Y)": "{:.1%}", "Calmar (5Y)": "{:.2f}"})


def hex_to_rgba(hex_color: str, alpha: float) -> str:
    """'#2E86C1', 0.18 -> 'rgba(46,134,193,0.18)'. Leading '#' optional; only 6-digit hex is accepted."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"expected a 6-digit hex colour, got {hex_color!r}")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha:g})"
