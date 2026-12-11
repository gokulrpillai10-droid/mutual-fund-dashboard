"""The full-history drawdown chart, shared by the Drawdown page and the Scheme explorer's detail panel.
(A Streamlit helper rather than part of charts.py, which stays free of Streamlit and SQL.)"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import plan_type
from chart_ui import plot_chart
from charts import Line, fund_names, line_chart
from data import in_clause, q
from theme import FUND_LINE_COLORS, MUTED


def drawdown_series(codes: list) -> pd.DataFrame:
    """Daily full-history drawdown of the given funds (cached by q on the codes)."""
    return q(f"""SELECT scheme_code, date, drawdown FROM drawdown_daily
                 WHERE scheme_code IN ({in_clause(codes)}) ORDER BY date""", tuple(codes))


def drawdown_chart(funds: pd.DataFrame, codes: list, key: str) -> None:
    """Full-history daily drawdown lines of `codes` (FUND_LINE_COLORS in order) with a zero baseline.

    `funds` needs scheme_code and scheme_name; hover names and end labels come from charts.fund_names on it,
    so pass the whole table the codes were picked from (a name repeated there gets its scheme code)."""
    series = drawdown_series(codes)
    by_code = fund_names(funds).set_index("scheme_code")
    lines = []
    for code, color in zip(codes, FUND_LINE_COLORS):
        s = series[series.scheme_code == code]
        if s.empty:
            continue
        name = by_code.at[code, "hover_name"]
        lines.append(Line(x=s.date.tolist(), y=s.drawdown.tolist(), name=name, label=by_code.at[code, "label"],
                          color=color, width=1.5, customdata=[code] * len(s),
                          hovertemplate=f"{name} %{{y:.1%}}<extra></extra>"))
    if not lines:
        return
    fig = line_chart(lines)
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))   # the peak: every line starts and recovers here
    plot_chart(fig, key=key)
    plan_type.show_footnote(codes)   # a flagged fund's end label starts with the marker
