"""SIP returns page: insight sentences, controls, rolling SIP distribution, category bar, fund table and journey."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import plan_type
import sip_view
from chart_ui import plot_chart
from charts import CHART_TOP_PX, Band, Line, highlight_colors, line_chart
from data import q
from sip_view import category_sip_stats, rupee_ticks, selected_scheme, sip_insights
from state import CATEGORY_KEY, ensure_category, keep, select_from_chart, table_key
from theme import CAT_COLORS, MUTED, TEMPLATE_NAME
from table_ui import pinned_config, scroll_hint
from ui import inr, kpi, show_no_benchmark_line

SIP_BAR_LABEL_HEADROOM = 1.5   # x-axis max = top median x this, so the outside median labels fit (tested at 180px)
SIP_BAR_BASE_HEIGHT = 40       # px for the x-axis (the title is page text above the chart)
SIP_BAR_ROW_HEIGHT = 44        # px per category bar (two-line tick labels)
SIP_ROLL_MIN_FUNDS = 5         # end months with fewer eligible funds are hidden (noisy)


def _sip_trailing(day: int, horizon: int) -> pd.DataFrame:
    """Trailing SIPs of every fund for one day and horizon (one cached query shared by the page and the fragment)."""
    return q("""SELECT d.category, d.scheme_code, d.scheme_name, s.n_instalments, s.invested_per_1, s.value_per_1,
                       s.xirr, s.valuation_date
                FROM sip_trailing s JOIN dim_scheme d USING (scheme_code)
                WHERE s.sip_day = ? AND s.horizon_y = ?""", (day, horizon))


def _sip_rolling(cat: str, day: int, horizon: int) -> pd.DataFrame:
    """Rolling SIP distribution of `cat` by end month, months with fewer than SIP_ROLL_MIN_FUNDS funds dropped."""
    return q("""SELECT end_month, median, p25, p75, n_schemes FROM sip_rolling_category
                WHERE category = ? AND sip_day = ? AND horizon_y = ? AND n_schemes >= ? ORDER BY end_month""",
             (cat, day, horizon, SIP_ROLL_MIN_FUNDS))


def _sip_category_bar(rows: pd.DataFrame, cats: list, selected: str, horizon: int) -> None:
    """Median trailing SIP XIRR per category; clicking a bar selects that category (sets the shared key)."""
    stats = category_sip_stats(rows).sort_values("median")  # ascending: best category ends up on top
    stats = stats[stats.category.isin(cats)]

    def tick(r) -> str:
        # Category name, then the fund count on a smaller second line. On the axis (automargin) rather than
        # outside the bar, so it is never clipped at phone width; the bar itself carries only the median.
        return f"{r.category}<br><span style=\"font-size:11px;color:{MUTED}\">n={r.n}</span>"

    fig = go.Figure(go.Bar(
        name="Median SIP XIRR", x=stats["median"].tolist(), y=stats.category.tolist(), orientation="h",
        customdata=[[c] for c in stats.category], marker=dict(color=highlight_colors(stats.category, selected)),
        text=[f"{m:.1%}" for m in stats["median"]], textposition="outside", cliponaxis=False,
        hovertext=[tick(r).replace("<br>", ": ") for r in stats.itertuples()],
        hovertemplate="%{hovertext}<br>Median SIP XIRR %{text}<extra></extra>"))
    hi = max(stats["median"].max(), 0)
    st.markdown(f"**Median {horizon}-year SIP XIRR by category.** Click a bar to select a category.")
    fig.update_layout(template=TEMPLATE_NAME, height=SIP_BAR_BASE_HEIGHT + SIP_BAR_ROW_HEIGHT * len(stats),
                      hovermode="closest", margin=dict(t=CHART_TOP_PX),
                      # automargin: Plotly grows the margins to fit tick labels of any length (category names, %).
                      xaxis=dict(tickformat=".0%", automargin=True,
                                 range=[min(stats["median"].min(), 0), hi * SIP_BAR_LABEL_HEADROOM or 0.1]),
                      yaxis=dict(automargin=True, tickvals=stats.category.tolist(),
                                 ticktext=[tick(r) for r in stats.itertuples()]))
    plot_chart(fig, key="sip_bar", selection_mode="points",
                    on_select=lambda: select_from_chart("sip_bar", cats))


def _sip_rolling_chart(cat: str, day: int, horizon: int) -> None:
    """Median and middle 50% of rolling SIP XIRRs by end month for `cat`."""
    cr = _sip_rolling(cat, day, horizon)
    st.subheader("How SIP outcomes varied")
    if cr.empty:
        st.info(f"No end month has at least {SIP_ROLL_MIN_FUNDS} {cat} funds with a full {horizon}-year SIP.")
        return
    color = CAT_COLORS[cat]
    x = cr.end_month.tolist()
    lines = [Line(x=x, y=cr["median"].tolist(), name="Category median", label="Median",  # the title names it
                  color=color, width=3, customdata=cr.n_schemes.tolist(),
                  hovertemplate=f"{cat} median %{{y:.1%}} (%{{customdata}} funds)<extra></extra>")]
    fig = line_chart(lines, band=Band(x=x, lower=cr.p25.tolist(), upper=cr.p75.tolist(), color=color))
    st.markdown(f"**{cat}: XIRR of {horizon}-year SIPs on day {day}, by month the SIP ended**")
    plot_chart(fig, key="sip_roll")
    st.caption(f"Line: category median; band: middle 50% of funds. "
               f"Months with fewer than {SIP_ROLL_MIN_FUNDS} funds are hidden.")


def _sip_journey_chart(code: int, name: str, amount: float, cat: str, day: int, horizon: int) -> None:
    """Money invested vs value of the selected fund's trailing SIP."""
    sql = """SELECT j.scheme_code, j.step, j.date, j.invested_per_1, j.value_per_1 FROM sip_journey j
             JOIN dim_scheme d USING (scheme_code) WHERE {} AND j.sip_day = ? AND j.horizon_y = ? ORDER BY j.step"""
    jr = q(sql.format("j.scheme_code = ?"), (code, day, horizon))
    x = jr.date.tolist()
    invested, value = (jr.invested_per_1 * amount).tolist(), (jr.value_per_1 * amount).tolist()
    lines = [Line(x=x, y=invested, name="Invested", color=MUTED, shape="hv", customdata=[inr(v) for v in invested],
                  hovertemplate="Invested %{customdata}<extra></extra>")]
    lines.append(Line(x=x, y=value, name="Value", color=CAT_COLORS[cat], width=3, customdata=[inr(v) for v in value],
                      hovertemplate="Value %{customdata}<extra></extra>"))
    tickvals, ticktext = rupee_ticks(max(invested + value))
    fig = line_chart(lines, y_ticks=(tickvals, ticktext), y_range=[0, tickvals[-1]])
    st.markdown(f"**{name}: {horizon}-year SIP of {inr(amount)} on day {day}**")
    plot_chart(fig, key="sip_journey")
    st.caption("Value is units bought so far times that day's NAV.")


@st.fragment
def _sip_funds(amount: float, cat: str, day: int, horizon: int) -> None:
    """Fund table, and the clicked fund's KPI tiles and journey. A fragment: a row click reruns only this part."""
    # Called via the module so tests can force an empty category (the guard below).
    sel = sip_view.category_funds(_sip_trailing(day, horizon), cat)
    if sel.empty:
        st.info(f"No {cat} fund has a full {horizon}-year SIP history on day {day}.")
        return
    names = sel.display_name
    # Column order: the per-fund result first, so it is the first figure beside the pinned name at 400px.
    # Invested is the same for every fund of a category (amount x instalments), so it goes last.
    table = pd.DataFrame({"Scheme": names, "XIRR": sel.xirr,
                          "Gain %": sel.value_per_1 / sel.invested_per_1 - 1,
                          "Current value": sel.value_per_1 * amount, "Invested": sel.invested_per_1 * amount})
    styled = table.style.format({"Invested": inr, "Current value": inr, "Gain %": "{:.1%}", "XIRR": "{:.1%}"},
                                na_rep="—")
    # Key tied to category/day/horizon: changing any of them starts a fresh table with no selection.
    event = st.dataframe(styled, width="stretch", hide_index=True, on_select="rerun", selection_mode="single-row",
                         key=table_key("sip_funds", cat, day, horizon),
                         column_config=pinned_config(table.columns, "Scheme"))
    scroll_hint("sip")
    plan_type.show_footnote(sel.scheme_code)   # the Scheme cells carry the marker
    n_cat = int(q("SELECT COUNT(*) AS n FROM dim_scheme WHERE category = ?", (cat,)).n.iloc[0])
    st.caption(f"{len(table)} funds with a full {horizon}-year SIP history; {n_cat - len(table)} excluded for a short "
               f"history or a gap. {int(sel.n_instalments.max())} instalments of {inr(amount)} on day {day}, valued at "
               f"the NAV of {sel.valuation_date.max()}.")

    code = selected_scheme(event.selection.rows, sel.scheme_code.tolist())
    st.subheader("SIP journey")
    if code is None:
        st.caption("Click a fund row in the table to see how its SIP built up.")
        return
    r = sel[sel.scheme_code == code].iloc[0]
    cols = st.columns(4)
    with cols[0]:
        kpi("Invested", r.invested_per_1 * amount)
    with cols[1]:
        kpi("Current value", r.value_per_1 * amount)
    with cols[2]:
        kpi("Gain %", r.value_per_1 / r.invested_per_1 - 1, "pct")
    with cols[3]:
        kpi("XIRR", r.xirr, "pct")
    _sip_journey_chart(int(code), sel.hover_name[sel.scheme_code == code].iloc[0], amount, cat, day, horizon)


def render() -> None:
    st.header("SIP returns")
    top = st.container()  # insights go first on the page but need the controls' values: filled at the end
    # Choices come from the data (sip.py owns SIP_DAYS/HORIZONS), so the page never offers an empty option.
    days = q("SELECT DISTINCT sip_day FROM sip_trailing ORDER BY 1").sip_day.tolist()
    horizons = {f"{y}Y": y for y in q("SELECT DISTINCT horizon_y FROM sip_trailing ORDER BY 1").horizon_y}
    c1, c2, c3 = st.columns([1, 2, 1])
    with c1:
        amount = st.number_input("Monthly SIP (₹)", min_value=500, max_value=100_000, value=10_000, step=500,
                                 key="sip_amt")
        st.caption(f"{inr(amount)} a month")
    with c2:
        keep("sip_day", days, 1 if 1 in days else days[0])
        day = st.pills("SIP date (day of month)", days, key="sip_day")
    with c3:
        keep("sip_h", list(horizons), "5Y" if "5Y" in horizons else next(iter(horizons)))
        h = st.segmented_control("Horizon", list(horizons), key="sip_h")
    horizon = horizons[h]

    rows = _sip_trailing(day, horizon)
    cats = [c for c in sorted(CAT_COLORS) if c in set(rows.category)]
    if not cats:
        st.info("No fund has enough history for this SIP.")
        return
    ensure_category(cats)
    # The bar's on_select callback writes the shared key before this rerun starts, so the pills show the clicked bar.
    cat = st.pills("Category", cats, key=CATEGORY_KEY)
    _sip_rolling_chart(cat, day, horizon)
    _sip_category_bar(rows, cats, cat, horizon)

    _sip_funds(amount, cat, day, horizon)

    with top:
        for sentence in sip_insights(category_sip_stats(rows[rows.category.isin(cats)]), cat, day, horizon):
            st.markdown(sentence)
        show_no_benchmark_line()
