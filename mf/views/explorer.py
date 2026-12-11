"""Scheme explorer: category pills and a min-years slider, the volatility vs 5Y CAGR scatter, the top 10 by
Calmar, and one fund's detail (KPI tiles and its full-history drawdown).

Selected fund (session key FUND_KEY) = the most recent pick from either source: a scatter click sets it in its
on_select callback; the table sets it only when its own selection changes (explorer_logic.next_fund), so a row
that stays ticked does not override a later dot click. The pills start from the shared category (state.CATEGORY_KEY)
and never write it; once the user changes them, their own choice is kept across page switches.
"""
from __future__ import annotations

from functools import partial

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import plan_type
from chart_ui import plot_chart
from charts import CHART_TOP_PX, fund_names
from data import q
from drawdown_view import drawdown_chart
from explorer_logic import (DETAIL_TILES, highlight_plan, MIN_YEARS_DEFAULT, MIN_YEARS_MAX, MIN_YEARS_MIN, MIN_YEARS_STEP, TOP_N,
                            explorer_insights, filter_funds, fund_detail, fund_from_click, fund_from_rows, next_fund,
                            scatter_customdata, scatter_hovertemplate, seed_categories, top_calmar)
from formatting import style_top10
from state import CATEGORY_KEY, current_category, table_key
from table_ui import pinned_config, scroll_hint
from theme import CAT_COLORS, HIGHLIGHT_MUTED_ALPHA, TEMPLATE_NAME
from ui import DASH, kpi

FUND_KEY = "explorer_fund"                        # scheme code of the fund in the detail panel (None: no pick)
CATS_KEY = "explorer_categories"                  # the pills widget
CATS_CHOICE_KEY = "explorer_categories_choice"    # the user's own pills choice (absent until they change them)
YEARS_KEY = "explorer_min_years"                  # the slider widget
YEARS_CHOICE_KEY = "explorer_min_years_choice"    # its value, kept across page switches
YEARS_FORMAT = "%.1f"                             # slider label: "5.0", not Streamlit's default "5.00"
SCATTER_PREFIX = "explorer_scatter"
TABLE_PREFIX = "explorer_top"
PICK_SUFFIX = "_pick"                             # session key suffix: the table's pick on the previous run
SCATTER_MARKER_PX = 9
SELECTED_EXTRA_PX = 6                             # the selected dot is drawn this much larger
FIGURE_COL_PX = 90                                # each figure column
PROMPT = "Click a fund to see its detail."
NO_CATEGORY = "Pick at least one category."
NO_FUNDS = "No fund in these categories has that much history."


def select_fund_from_chart(chart_key: str, session=None) -> None:
    """on_select callback of the scatter: the clicked point's scheme code (None for an empty click) becomes the
    selected fund. `session` defaults to st.session_state (tests pass a dict)."""
    if session is None:
        session = st.session_state
    session[FUND_KEY] = fund_from_click(session.get(chart_key))


def _remember(widget_key: str, choice_key: str) -> None:
    """on_change: copy a widget's value to a plain key, which survives runs where the widget is not drawn."""
    st.session_state[choice_key] = st.session_state[widget_key]


def _summary() -> pd.DataFrame:
    return q("""SELECT scheme_code, scheme_name, category, years_of_history, cagr_5y, vol_3y, max_dd_5y, calmar_5y
                FROM scheme_summary ORDER BY scheme_name""")


def _scatter(funds: pd.DataFrame, cats: list, key: str) -> None:
    """vol_3y vs cagr_5y, one trace per category in CAT_COLORS; customdata[0] is the scheme code (the click)."""
    pts = funds.dropna(subset=["cagr_5y", "vol_3y"])
    fig = go.Figure()
    drawn = []
    for cat in cats:
        d = pts[pts.category == cat]
        if d.empty:
            continue
        drawn.append(d)
        fig.add_scatter(
            x=d.vol_3y.tolist(), y=d.cagr_5y.tolist(), mode="markers", name=cat, legendgroup=cat,
            marker=dict(color=CAT_COLORS[cat], size=SCATTER_MARKER_PX), hovertext=d.hover_name.tolist(),
            customdata=scatter_customdata(d), hovertemplate=scatter_hovertemplate(cat))
    # The drawn selection is the fund the detail panel shows (session FUND_KEY), whichever source set it.
    plan = highlight_plan([d.scheme_code.tolist() for d in drawn], st.session_state.get(FUND_KEY))
    for trace, selected in zip(fig.data, plan):
        if selected is not None:
            trace.update(selectedpoints=selected,
                         selected=dict(marker=dict(opacity=1, size=SCATTER_MARKER_PX + SELECTED_EXTRA_PX)),
                         unselected=dict(marker=dict(opacity=HIGHLIGHT_MUTED_ALPHA)))
    fig.update_layout(template=TEMPLATE_NAME, showlegend=False, hovermode="closest", margin=dict(t=CHART_TOP_PX),
                      xaxis=dict(tickformat=".0%", automargin=True, title=dict(text="Volatility (3Y, annualised)")),
                      yaxis=dict(tickformat=".0%", automargin=True, title=dict(text="5Y CAGR")))
    st.markdown("**Volatility vs 5-year CAGR.** Each dot is a fund, coloured by category; click one for its detail.")
    plot_chart(fig, key=key, selection_mode="points",
                    on_select=partial(select_fund_from_chart, key))


def _top_table(funds: pd.DataFrame, key: str) -> None:
    """The top Calmar funds; a change of the selected row becomes the selected fund."""
    top = top_calmar(funds, TOP_N)

    def num(col):
        return pd.to_numeric(top[col], errors="coerce").astype(float)
    table = pd.DataFrame({"Scheme": top.display_name, "5Y CAGR": num("cagr_5y"),
                          "Max DD (5Y)": num("max_dd_5y"), "Calmar (5Y)": num("calmar_5y"),
                          "Category": top.category})     # figures first, Category last: a figure shows beside the pinned name
    st.markdown(f"**Top {TOP_N} by Calmar ratio.** Select a row for its detail.")
    fresh = key not in st.session_state      # new filters or a page return: no previous pick to compare with
    event = st.dataframe(style_top10(table), width="stretch", hide_index=True, on_select="rerun",
                         selection_mode="single-row", key=key, placeholder=DASH,
                         column_config={**pinned_config(table.columns, "Scheme"),
                                        **{c: st.column_config.Column(width=FIGURE_COL_PX)
                                           for c in ("5Y CAGR", "Max DD (5Y)", "Calmar (5Y)")}})
    scroll_hint("explorer")
    plan_type.show_footnote(top.scheme_code)   # the Scheme cells carry the marker
    st.caption("Calmar = 5Y CAGR / |5Y max drawdown|.")
    pick = fund_from_rows(list(event.selection.rows), top.scheme_code.tolist())
    last = None if fresh else st.session_state.get(key + PICK_SUFFIX)
    st.session_state[FUND_KEY] = next_fund(st.session_state.get(FUND_KEY), pick, last)
    st.session_state[key + PICK_SUFFIX] = pick


def _detail(funds: pd.DataFrame) -> None:
    code = st.session_state.get(FUND_KEY)
    row = funds[funds.scheme_code == code] if code is not None else funds.iloc[:0]
    if row.empty:
        st.info(PROMPT)
        return
    r = row.iloc[0]
    st.markdown(f"**{r.hover_name}**, {r.category}")
    for col, (label, _, kind), value in zip(st.columns(len(DETAIL_TILES)), DETAIL_TILES, fund_detail(r).values()):
        with col:
            kpi(label, value, kind)
    st.markdown("**Fall from the previous peak, full history**")
    drawdown_chart(row, [int(code)], "explorer_dd_chart")


def render() -> None:
    st.header("Scheme explorer")
    top = st.container()  # sentences first on the page, filled once the filters are known
    cats = sorted(CAT_COLORS)
    shared = current_category(st.session_state.get(CATEGORY_KEY), cats)   # read only: the pills never write it
    st.session_state[CATS_KEY] = seed_categories(st.session_state.get(CATS_CHOICE_KEY), shared, cats)
    picked = st.pills("Categories", cats, selection_mode="multi", key=CATS_KEY,
                      on_change=_remember, args=(CATS_KEY, CATS_CHOICE_KEY))
    st.session_state[YEARS_KEY] = st.session_state.get(YEARS_CHOICE_KEY, MIN_YEARS_DEFAULT)
    min_years = st.slider("Minimum years of history", MIN_YEARS_MIN, MIN_YEARS_MAX, step=MIN_YEARS_STEP,
                          format=YEARS_FORMAT, key=YEARS_KEY, on_change=_remember, args=(YEARS_KEY, YEARS_CHOICE_KEY))
    chosen = [c for c in cats if c in (picked or [])]
    if not chosen:
        st.info(NO_CATEGORY)
        return
    funds = fund_names(filter_funds(_summary(), chosen, min_years))
    with top:
        for sentence in explorer_insights(funds, chosen, min_years):
            st.markdown(sentence)
    if funds.empty:
        st.info(NO_FUNDS)
        return
    scatter_slot = st.container()   # above the table, but drawn after it: the table pick sets the highlighted fund
    _top_table(funds, table_key(TABLE_PREFIX, *chosen, min_years))
    with scatter_slot:
        _scatter(funds, chosen, table_key(SCATTER_PREFIX, *chosen, min_years))
    _detail(funds)
