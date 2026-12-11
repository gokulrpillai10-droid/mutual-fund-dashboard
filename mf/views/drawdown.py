"""Drawdown: category pills, one fund table with the drawdown stats, and the full-history drawdown of the
ticked funds (up to MAX_FUNDS) above it. The 3 deepest drawdowns start ticked."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import plan_type

from charts import fund_names
from data import q
from drawdown_view import drawdown_chart
from drawdown_logic import drawdown_insights, drawdown_table_style, order_funds, preselect
from state import (CATEGORY_KEY, MAX_FUNDS, cap_funds, ensure_category, preselected_rows,
                   selected_codes, table_key)
from theme import CAT_COLORS
from table_ui import pinned_config, scroll_hint
from ui import DASH, show_no_benchmark_line

TABLE_PREFIX = "dd_funds"


def _funds(cat: str) -> pd.DataFrame:
    """The category's funds in table order (deepest full-history drawdown first), with display names and labels."""
    rows = q("""SELECT scheme_code, scheme_name, years_of_history, max_dd_5y, max_dd_full, peak_date, trough_date,
                       recovery_date, days_to_recover
                FROM scheme_summary WHERE category = ? ORDER BY scheme_name""", (cat,))
    return fund_names(order_funds(rows))


def _drawn(funds: pd.DataFrame, key: str):
    """Render the fund table; return (codes to draw, capped, cleared). The deepest PRESELECT_N rows start
    ticked whenever the widget has no stored selection (first load, a category change, a page return)."""
    event = st.dataframe(drawdown_table_style(funds), width="stretch", hide_index=True, on_select="rerun",
                         selection_mode="multi-row", key=key, placeholder=DASH,  # the grid draws nulls itself
                         column_config=pinned_config(["Fund", "Max DD 5Y", "Max DD full"], "Fund"),
                         selection_default={"selection": {"rows": preselected_rows(funds, preselect)}})
    scroll_hint("drawdown")
    plan_type.show_footnote(funds.scheme_code)   # the table's name cells carry the marker
    codes = selected_codes(list(event.selection.rows), funds.scheme_code.tolist())
    shown, capped = cap_funds(codes)
    return shown, capped, not codes and not funds.empty


def render() -> None:
    st.header("Drawdown")
    top = st.container()  # sentences first on the page, filled once the category is known
    cats = sorted(CAT_COLORS)
    ensure_category(cats)
    cat = st.pills("Category", cats, key=CATEGORY_KEY)

    funds = _funds(cat)
    st.markdown(f"**{cat}: fall from the previous peak, full history**")
    chart_slot = st.container()   # the chart sits above the table but draws the table's selection
    st.markdown("**Funds.** Select rows to draw them on the chart.")
    codes, capped, cleared = _drawn(funds, table_key(TABLE_PREFIX, cat))
    st.caption(f"A {DASH} under Recovered means the fund is still below its previous peak.")
    with chart_slot:
        if codes:
            drawdown_chart(funds, codes, "dd_chart")
        if capped:
            st.caption(f"Showing the first {MAX_FUNDS}.")
        if cleared:
            st.caption("Select rows in the table to draw funds on the chart.")

    with top:
        for sentence in drawdown_insights(funds, cat):
            st.markdown(sentence)
        show_no_benchmark_line()
