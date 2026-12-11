"""Rolling returns: one 3Y chart (category median and middle 50% band, up to MAX_FUNDS fund lines) and the
category's fund table below it; rows picked in the table are the lines drawn. Category from the shared pills."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import plan_type

from chart_ui import plot_chart
from charts import Band, Line, fund_names, line_chart
from data import in_clause, q
from rolling_logic import ROLL_MIN_FUNDS, fund_table_style, order_funds, preselect, rolling_insights
from state import (CATEGORY_KEY, MAX_FUNDS, cap_funds, ensure_category, preselected_rows,
                   selected_codes, table_key)
from theme import CAT_COLORS, FUND_LINE_COLORS
from table_ui import pinned_config, scroll_hint
from ui import DASH, show_no_benchmark_line

TABLE_PREFIX = "roll_funds"


def _category_rolling(cat: str) -> pd.DataFrame:
    """Month-end median and p25-p75 of the category's rolling 3Y CAGR; thin months (< ROLL_MIN_FUNDS) dropped."""
    return q("""SELECT month, median, p25, p75, n_schemes FROM category_rolling_3y
                WHERE category = ? AND n_schemes >= ? ORDER BY month""", (cat, ROLL_MIN_FUNDS))


def _funds(cat: str) -> pd.DataFrame:
    """The category's funds in table order (best 3Y CAGR first), with display names and end labels."""
    rows = q("""SELECT scheme_code, scheme_name, cagr_3y, cagr_5y, years_of_history FROM scheme_summary
                WHERE category = ? ORDER BY scheme_name""", (cat,))
    return fund_names(order_funds(rows))


def _fund_series(codes: list) -> pd.DataFrame:
    """Daily rolling 3Y CAGR of the given funds (cached by q on the codes)."""
    return q(f"""SELECT scheme_code, date, ret_3y FROM rolling_returns
                 WHERE ret_3y IS NOT NULL AND scheme_code IN ({in_clause(codes)}) ORDER BY date""", tuple(codes))


def _drawn(funds: pd.DataFrame, key: str):
    """Render the fund table; return (codes to draw, capped, cleared).

    The top PRESELECT_N rows start ticked (selection_default, applied whenever the widget has no stored
    selection: first load, a category change via the category-keyed `key`, a return from another page).
    After that the ticked rows are exactly the funds drawn; an empty selection means the user cleared it.
    """
    event = st.dataframe(fund_table_style(funds), width="stretch", hide_index=True, on_select="rerun",
                         selection_mode="multi-row", key=key, placeholder=DASH,  # the grid draws nulls itself
                         column_config=pinned_config(["Fund", "3Y CAGR", "5Y CAGR", "Years of history"], "Fund"),
                         selection_default={"selection": {"rows": preselected_rows(funds, preselect)}})
    scroll_hint("rolling")
    plan_type.show_footnote(funds.scheme_code)   # the table's name cells carry the marker
    codes = selected_codes(list(event.selection.rows), funds.scheme_code.tolist())
    shown, capped = cap_funds(codes)
    return shown, capped, not codes and not funds.empty


def _chart(cat: str, cr: pd.DataFrame, funds: pd.DataFrame, codes: list) -> None:
    color = CAT_COLORS[cat]
    x = cr.month.tolist()
    lines = [Line(x=x, y=cr["median"].tolist(), name=f"{cat} median", label="Median", color=color, width=3,
                  customdata=cr.n_schemes.tolist(),
                  hovertemplate=f"{cat} median %{{y:.1%}} (%{{customdata}} funds)<extra></extra>")]
    if codes:
        series = _fund_series(codes)
        by_code = funds.set_index("scheme_code")
        for code, fund_color in zip(codes, FUND_LINE_COLORS):
            s = series[series.scheme_code == code]
            if s.empty:
                continue   # a fund with under 3 years of history has no rolling 3Y value yet
            name = by_code.at[code, "hover_name"]
            lines.append(Line(x=s.date.tolist(), y=s.ret_3y.tolist(), name=name, label=by_code.at[code, "label"],
                              color=fund_color, width=1.5, customdata=[code] * len(s),
                              hovertemplate=f"{name} %{{y:.1%}}<extra></extra>"))
    fig = line_chart(lines, band=Band(x=x, lower=cr.p25.tolist(), upper=cr.p75.tolist(), color=color))
    plot_chart(fig, key="roll_chart")
    plan_type.show_footnote(codes)   # a flagged fund's end label starts with the marker


def render() -> None:
    st.header("Rolling returns")
    top = st.container()  # sentences first on the page, filled once the category is known
    have = set(q("SELECT DISTINCT category FROM category_rolling_3y").category)
    cats = [c for c in sorted(CAT_COLORS) if c in have]
    ensure_category(cats)
    cat = st.pills("Category", cats, key=CATEGORY_KEY)

    cr = _category_rolling(cat)
    funds = _funds(cat)
    st.markdown(f"**{cat}: rolling 3-year CAGR, median and middle 50% of funds**")
    chart_slot = st.container()   # the chart sits above the table but draws the table's selection
    st.caption(f"Each point is a 3-year CAGR ending that day; months with fewer than {ROLL_MIN_FUNDS} funds are hidden.")
    st.markdown("**Funds.** Select rows to draw them on the chart.")
    codes, capped, cleared = _drawn(funds, table_key(TABLE_PREFIX, cat))
    notes = []
    if capped:
        notes.append(f"Showing the first {MAX_FUNDS}.")
    if cleared:
        notes.append("Select rows in the table to draw funds on the chart.")
    with chart_slot:
        if cr.empty:
            st.info(f"No month has at least {ROLL_MIN_FUNDS} {cat} funds with 3 years of history.")
        else:
            _chart(cat, cr, funds, codes)
        for note in notes:
            st.caption(note)

    with top:
        for sentence in rolling_insights(cr, funds, cat):
            st.markdown(sentence)
        show_no_benchmark_line()
