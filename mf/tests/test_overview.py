"""Overview: pure logic (insight sentences) and the page through AppTest (click selection, highlight, persistence)."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

import overview_logic  # noqa: E402
from overview_logic import overview_insights  # noqa: E402

APP = str(MF / "app.py")


def _cs(rows):
    """category_summary rows: (category, n_schemes, median_5y, median_max_dd_5y)."""
    return pd.DataFrame(rows, columns=["category", "n_schemes", "median_5y", "median_max_dd_5y"])


CS = _cs([("Small Cap", 20, 0.25, -0.30), ("Mid Cap", 15, 0.22, -0.25), ("Index Fund", 10, 0.14, -0.15),
          ("Corporate Bond", 8, 0.07, -0.02)])


def test_lead_sentence_names_the_category_with_the_highest_median_5y_cagr():
    first = overview_insights(CS, "Mid Cap")[0]
    assert first.startswith("Small Cap had the highest median 5-year CAGR: 25.0% across 20 funds")
    assert overview_insights(CS, None) == [first + " " + overview_logic.MIXED_TAG]  # alone, it carries the tag


def test_selected_category_sentence_gives_cagr_and_drawdown_on_its_own():
    out = overview_insights(CS, "Mid Cap")
    assert len(out) == 2
    s = out[1]
    assert s.startswith("Mid Cap: median 5-year CAGR 22.0% and median 5-year max drawdown -25.0% across 15 funds.")
    assert s.endswith(overview_logic.MIXED_TAG)
    for hidden in ("Index Fund", "against", "benchmark"):
        assert hidden not in s, hidden


def test_selecting_the_index_describes_it_like_any_category():
    s = overview_insights(CS, "Index Fund")[1]
    assert s.startswith("Index Fund: median 5-year CAGR 14.0% and median 5-year max drawdown -15.0%")
    assert "benchmark" not in s


def test_unknown_or_no_selection_gives_only_the_page_wide_sentence():
    assert len(overview_insights(CS, None)) == 1
    assert len(overview_insights(CS, "Not a category")) == 1


def test_empty_summary_gives_no_sentences():
    assert overview_insights(_cs([]), "Mid Cap") == []


def test_nan_values_drop_the_sentence_never_print_nan():
    cs = _cs([("Small Cap", 20, 0.25, -0.30), ("Mid Cap", 15, float("nan"), -0.25), ("Index Fund", 10, 0.14, -0.15)])
    out = overview_insights(cs, "Mid Cap")
    assert len(out) == 1 and "nan" not in " ".join(out).lower()
    no_index = CS[CS.category != "Index Fund"]
    out = overview_insights(no_index, "Mid Cap")
    assert len(out) == 2 and "nan" not in " ".join(out).lower()   # the index funds play no part in the sentences


@pytest.mark.parametrize("selected", ["Mid Cap", "Index Fund", "Small Cap"])
def test_the_last_sentence_carries_the_one_overstated_tag(selected):
    out = overview_insights(CS, selected)
    assert len(out) == 2
    assert out[-1].endswith(overview_logic.MIXED_TAG) and " ".join(out).count(overview_logic.MIXED_TAG) == 1
    assert overview_logic.MIXED_TAG == ("Surviving funds only: returns and Calmar likely overstated, drawdowns likely "
                                        "understated, volatility direction not established.")  # independent literal (owner-approved)


def test_no_sentence_mentions_beating_anything():
    for s in overview_insights(CS, "Mid Cap"):
        assert "beat" not in s.lower()


def test_logic_module_needs_no_streamlit():
    assert "streamlit" not in overview_logic.__dict__


# --- category table: the selected row is highlighted in the category's own colour, formats kept ---

def _show():
    return pd.DataFrame({"Schemes": [5, 6], "1Y": [0.111, 0.2], "3Y CAGR": [0.222, 0.1], "5Y CAGR": [0.333, 0.1],
                         "Vol (3Y)": [0.144, 0.1], "Max DD (5Y)": [-0.455, -0.1], "Calmar (5Y)": [1.234, 1.0],
                         "Text column": ["50% (24–76%, n=10)", "benchmark"]},
                        index=pd.Index(["Mid Cap", "Index Fund"], name="Category"))


def _row_styles(styler):
    """{row label: set of CSS declarations applied to any cell of that row}."""
    styler._compute()
    out = {}
    for (r, _c), props in styler.ctx.items():
        out.setdefault(styler.data.index[r], set()).update(props)
    return out


def test_selected_row_gets_the_category_colour_background_and_others_none():
    from formatting import hex_to_rgba, style_category_summary
    from theme import BAND_ALPHA, CAT_COLORS
    rows = _row_styles(style_category_summary(_show(), selected="Mid Cap"))
    assert ("background-color", hex_to_rgba(CAT_COLORS["Mid Cap"], BAND_ALPHA)) in rows["Mid Cap"]
    assert not rows.get("Index Fund")


def test_no_selection_means_no_row_styles_and_formats_are_kept():
    from formatting import style_category_summary
    assert _row_styles(style_category_summary(_show(), selected=None)) == {}
    html = style_category_summary(_show(), selected="Mid Cap").to_html()
    for shown in (">11.1%<", ">-45.5%<", ">1.23<", ">50% (24–76%, n=10)<"):
        assert shown in html, shown


# --- page through AppTest on the real dash.db ---

def _run(category=None):
    from streamlit.testing.v1 import AppTest
    from state import CATEGORY_KEY
    at = AppTest.from_file(APP, default_timeout=60)
    if category is not None:
        at.session_state[CATEGORY_KEY] = category
    at.run()
    assert len(at.exception) == 0, list(at.exception)
    assert len(at.error) == 0, [e.value for e in at.error]
    return at


def _specs(at):
    return [json.loads(c.proto.spec) for c in at.get("plotly_chart")]


def _bar(at):
    return next(s for s in _specs(at) if s["data"][0]["type"] == "bar")


def _scatter(at):
    return next(s for s in _specs(at) if s["data"][0]["type"] == "scatter")


def _bar_colours(spec):
    t = spec["data"][0]
    return dict(zip(t["y"], t["marker"]["color"]))


def _bubble_colours(spec):
    return {t["customdata"][0][0]: t["marker"]["color"] for t in spec["data"]}


@pytest.mark.parametrize("cat", ["Mid Cap", "Corporate Bond"])
def test_shared_category_highlights_its_bar_and_bubble(cat):
    from formatting import hex_to_rgba
    from theme import CAT_COLORS, HIGHLIGHT_MUTED_ALPHA
    at = _run(cat)
    for colours in (_bar_colours(_bar(at)), _bubble_colours(_scatter(at))):
        assert set(colours) == set(CAT_COLORS)
        for c, col in colours.items():
            assert col == (CAT_COLORS[c] if c == cat else hex_to_rgba(CAT_COLORS[c], HIGHLIGHT_MUTED_ALPHA)), c


def test_default_category_is_flexi_cap_on_overview():
    from theme import CAT_COLORS
    assert _bar_colours(_bar(_run()))["Flexi Cap"] == CAT_COLORS["Flexi Cap"]


def test_every_point_carries_its_category_for_the_click_rule():
    from state import category_from_click
    at = _run("Mid Cap")
    bar, sc = _bar(at)["data"][0], _scatter(at)
    for y, cd in zip(bar["y"], bar["customdata"]):
        assert category_from_click({"selection": {"points": [{"x": 0.1, "y": y, "customdata": cd}]}}, None) == y
    for t in sc["data"]:
        point = {"x": t["x"][0], "y": t["y"][0], "customdata": t["customdata"][0], "legendgroup": t.get("legendgroup")}
        assert category_from_click({"selection": {"points": [point]}}, None) == t["name"]


def test_charts_use_the_mf_template_no_legend_no_plotly_title_and_automargin():
    at = _run()
    for spec in (_bar(at), _scatter(at)):
        lay = spec["layout"]
        assert lay["showlegend"] is False
        assert "text" not in (lay.get("title") or {})
        assert lay["xaxis"]["automargin"] is True and lay["yaxis"]["automargin"] is True
        assert lay["template"]["layout"]["paper_bgcolor"] == __import__("theme").BACKGROUND


def test_charts_are_clickable_points_only():
    at = _run()
    charts = at.get("plotly_chart")
    modes = [list(c.proto.selection_mode) for c in charts]
    assert len(charts) == 2 and all(m == [0] for m in modes), modes   # 0 = POINTS


def _table_row_styles(at):
    """{category: CSS of its row} from the serialised Styler of the category table."""
    import re
    df = at.dataframe[0]
    css = df.proto.arrow_data.styler.styles
    labels = list(df.value.index)
    out = {}
    for row, body in re.findall(r"_row(\d+)_col\d+\s*\{([^}]*)\}", css):
        out.setdefault(labels[int(row)], set()).add(body.strip())
    return out


def test_table_highlights_only_the_selected_row():
    from formatting import hex_to_rgba
    from theme import BAND_ALPHA, CAT_COLORS
    rows = _table_row_styles(_run("Small Cap"))
    assert set(rows) == {"Small Cap"}
    assert any(hex_to_rgba(CAT_COLORS["Small Cap"], BAND_ALPHA) in b for b in rows["Small Cap"])


def test_insight_sentences_name_the_selected_category_alone():
    md = [m.value for m in _run("Mid Cap").markdown]
    assert any(s.startswith("Mid Cap: median 5-year CAGR") and "Index Fund" not in s for s in md)
    assert not any("nan" in s.lower() for s in md)


def test_overview_has_no_sidebar_widgets_besides_the_nav():
    at = _run()
    assert len(at.sidebar.radio) == 1
    for kind in ("selectbox", "multiselect", "slider", "button_group", "checkbox", "number_input", "text_input"):
        assert len(at.sidebar.get(kind)) == 0, kind


def test_category_clicked_on_overview_persists_through_the_sip_page_and_back():
    from state import CATEGORY_KEY, select_from_chart
    from theme import CAT_COLORS
    at = _run()
    # AppTest cannot click Plotly (and a chart's selection state is read-only): run the page's callback body on
    # the payload Streamlit 1.68 stores under the scatter's key, then hand the result to the real app.
    point = {"curve_number": 2, "point_number": 0, "point_index": 0, "x": -0.2, "y": 0.15,
             "customdata": ["Small Cap", 25], "marker.size": 25, "text": "Small Cap", "legendgroup": "Small Cap"}
    session = {CATEGORY_KEY: at.session_state[CATEGORY_KEY],
               "ov_scatter": {"selection": {"points": [point], "point_indices": [0], "box": [], "lasso": []}}}
    select_from_chart("ov_scatter", list(CAT_COLORS), session=session)
    assert session[CATEGORY_KEY] == "Small Cap"
    at.session_state[CATEGORY_KEY] = session[CATEGORY_KEY]
    at.run()
    assert _bar_colours(_bar(at))["Small Cap"] == CAT_COLORS["Small Cap"]
    at.sidebar.radio[0].set_value("SIP returns").run()
    assert at.button_group(key=CATEGORY_KEY).value == "Small Cap"
    at.sidebar.radio[0].set_value("Overview").run()
    assert len(at.exception) == 0
    assert _bar_colours(_bar(at))["Small Cap"] == CAT_COLORS["Small Cap"]


def test_kpi_tiles_show_scheme_count_latest_nav_date_and_best_category_from_dash_db():
    import sqlite3
    with sqlite3.connect(MF / "data" / "dash.db") as con:
        n = con.execute("SELECT COUNT(*) FROM dim_scheme").fetchone()[0]
        last = con.execute("SELECT MAX(date) FROM drawdown_daily").fetchone()[0]
        best, best_5y = con.execute("SELECT category, median_5y FROM category_summary "
                                    "ORDER BY median_5y DESC LIMIT 1").fetchone()
    tiles = {m.label: m.value for m in _run().metric}
    assert tiles == {"Schemes": str(n), "Latest NAV date": last, f"Best median 5Y CAGR: {best}": f"{best_5y:.1%}"}


def test_bar_value_labels_have_headroom_and_are_not_clipped():
    bar = _bar(_run())
    trace, xaxis = bar["data"][0], bar["layout"]["xaxis"]
    assert trace["cliponaxis"] is False and trace["textposition"] == "outside"
    assert xaxis["range"][1] >= max(trace["x"]) * 1.15
    assert xaxis["range"][0] <= min(0, min(trace["x"]))


# --- the minimum-history rule: one owner, and the Overview table unchanged by it ---

def test_minimum_years_rule_has_one_owner():
    import drawdown_logic
    import explorer_logic
    import state
    assert state.CATEGORY_MIN_YEARS == 5   # the same rule as category_summary in src/metrics.py
    assert drawdown_logic.MIN_YEARS is state.CATEGORY_MIN_YEARS
    assert explorer_logic.MIN_YEARS_DEFAULT == state.CATEGORY_MIN_YEARS


def test_overview_table_has_no_beat_index_column():
    cols = list(_run().dataframe[0].value.columns)
    assert not any("Beat" in c for c in cols)


