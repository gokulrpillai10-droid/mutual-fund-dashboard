"""Overview: return vs drawdown by category, KPI tiles, category table.

Clicking a bar or a bubble sets the shared category (state.CATEGORY_KEY); it is highlighted in both charts and
in the table, and the sentences at the top describe it.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from chart_ui import plot_chart
from charts import CHART_TOP_PX, highlight_colors
from data import q
from label_layout import BUBBLE_MAX_PX, LABEL_FONT_PX, bubble_px, label_positions, padded_range
from formatting import style_category_summary
from overview_logic import overview_insights
from state import ensure_category, select_from_chart
from table_ui import pinned_config, scroll_hint
from theme import TEMPLATE_NAME
from ui import show_no_benchmark_line

BAR_LABEL_HEADROOM = 1.2   # x-axis max = longest bar x this, so its outside label ("15.8%") is not cut off
SCATTER_LABEL_MARGIN = 60   # px right margin so the rightmost bubble label ("Corporate Bond") is not cut off


def _bar(cs: pd.DataFrame, cats: list, selected: str) -> None:
    """Median 5Y CAGR per category, best on top; clicking a bar selects that category."""
    d = cs.sort_values("median_5y")  # ascending: the horizontal bar draws the last row on top
    fig = go.Figure(go.Bar(
        x=d.median_5y.tolist(), y=d.category.tolist(), orientation="h", customdata=[[c] for c in d.category],
        marker=dict(color=highlight_colors(d.category, selected)), text=[f"{m:.1%}" for m in d.median_5y],
        textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:.1%}<extra></extra>"))
    fig.update_layout(template=TEMPLATE_NAME, showlegend=False, hovermode="closest", margin=dict(t=CHART_TOP_PX),
                      xaxis=dict(tickformat=".0%", automargin=True,
                                 range=[min(d.median_5y.min(), 0), max(d.median_5y.max(), 0) * BAR_LABEL_HEADROOM
                                        or 0.1]),
                      yaxis=dict(automargin=True))
    st.markdown("**Median 5-year CAGR by category.** Click a bar to select a category.")
    plot_chart(fig, key="ov_bar", selection_mode="points",
                    on_select=lambda: select_from_chart("ov_bar", cats))


def _scatter(cs: pd.DataFrame, cats: list, selected: str) -> None:
    """Median 5Y CAGR vs median 5Y max drawdown, bubble area = number of funds; clicking a bubble selects it.
    One trace per category so each carries its name; the category is also in customdata (the click rule)."""
    colours = dict(zip(cs.category, highlight_colors(cs.category, selected)))
    sizeref = 2.0 * cs.n_schemes.max() / BUBBLE_MAX_PX ** 2
    xs, ys = cs.median_max_dd_5y.tolist(), cs.median_5y.tolist()
    top = cs.n_schemes.max()
    # One text position per label, chosen from the data so no two labels (or a label and a bubble) overlap at any
    # window width; the axis ranges are fixed so the placement geometry is the one drawn.
    positions = label_positions(xs, ys, cs.category.tolist(), [bubble_px(n, top) for n in cs.n_schemes])
    x_range, y_range = padded_range(xs), padded_range(ys)
    fig = go.Figure()
    for r, position in zip(cs.itertuples(), positions):
        fig.add_scatter(
            x=[r.median_max_dd_5y], y=[r.median_5y], name=r.category, legendgroup=r.category, mode="markers+text",
            customdata=[[r.category, int(r.n_schemes)]], text=[r.category], textposition=position,
            # cliponaxis=False + right margin: the rightmost label ("Corporate Bond") would otherwise be cut off.
            cliponaxis=False, textfont=dict(color=colours[r.category], size=LABEL_FONT_PX),
            marker=dict(color=colours[r.category], size=[int(r.n_schemes)], sizemode="area", sizeref=sizeref),
            hovertemplate=(f"{r.category}<br>Median 5Y CAGR %{{y:.1%}}<br>Median max drawdown (5Y) %{{x:.1%}}"
                           "<br>%{customdata[1]} funds<extra></extra>"))
    fig.update_layout(template=TEMPLATE_NAME, showlegend=False, hovermode="closest",
                      margin=dict(t=CHART_TOP_PX, r=SCATTER_LABEL_MARGIN),
                      xaxis=dict(tickformat=".0%", automargin=True, range=x_range, title=dict(text="Median max drawdown (5Y)")),
                      yaxis=dict(tickformat=".0%", automargin=True, range=y_range, title=dict(text="Median 5Y CAGR")))
    st.markdown("**Return vs drawdown.** Click a bubble to select a category.")
    plot_chart(fig, key="ov_scatter", selection_mode="points",
                    on_select=lambda: select_from_chart("ov_scatter", cats))
    st.caption("Top left is better (higher return, shallower drawdown); bubble size is the number of funds.")


def render() -> None:
    st.header("Overview: return vs pain by category")
    top = st.container()  # sentences first on the page, filled once the category is known
    cs = q("SELECT * FROM category_summary ORDER BY median_5y DESC")
    meta = q("SELECT COUNT(*) AS n, (SELECT MAX(date) FROM drawdown_daily) AS last FROM dim_scheme").iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Schemes", int(meta.n))
    c2.metric("Latest NAV date", meta["last"])
    best = cs.iloc[0]
    c3.metric(f"Best median 5Y CAGR: {best.category}", f"{best.median_5y:.1%}")

    cats = cs.category.tolist()
    cat = ensure_category(cats)  # the on_select callbacks write the shared key before this rerun starts
    with top:
        for sentence in overview_insights(cs, cat):
            st.markdown(sentence)
        show_no_benchmark_line()

    left, right = st.columns(2)
    with left:
        _bar(cs, cats, cat)
    with right:
        _scatter(cs, cats, cat)

    table = cs.set_index("category")
    show = table[["n_schemes", "median_1y", "median_3y", "median_5y", "median_vol_3y", "median_max_dd_5y",
                  "median_calmar_5y"]].rename(
        columns={"n_schemes": "Schemes", "median_1y": "1Y", "median_3y": "3Y CAGR", "median_5y": "5Y CAGR",
                 "median_vol_3y": "Vol (3Y)", "median_max_dd_5y": "Max DD (5Y)",
                 "median_calmar_5y": "Calmar (5Y)"}).rename_axis("Category")
    st.dataframe(style_category_summary(show, selected=cat), width="stretch",
                 column_config=pinned_config(["_index", *show.columns], "_index"))
    scroll_hint("overview")
