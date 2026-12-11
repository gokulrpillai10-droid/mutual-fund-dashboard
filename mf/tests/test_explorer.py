"""Scheme explorer: pure logic (explorer_logic) and the page through AppTest on the real dash.db."""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

import explorer_logic  # noqa: E402
from explorer_logic import filter_funds  # noqa: E402

APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"
NAN = float("nan")
COLS = ["scheme_code", "scheme_name", "category", "years_of_history", "cagr_5y", "vol_3y", "max_dd_5y", "calmar_5y"]


def _summary(rows):
    return pd.DataFrame(rows, columns=COLS)


SUMMARY = _summary([
    (1, "Alpha Flexi", "Flexi Cap", 10.0, 0.15, 0.14, -0.30, 0.50),
    (2, "Beta Flexi", "Flexi Cap", 4.0, NAN, 0.13, NAN, NAN),
    (3, "Gamma Mid", "Mid Cap", 5.0, 0.20, 0.17, -0.25, 0.80),
    (4, "Delta Bond", "Corporate Bond", 12.0, 0.07, 0.02, -0.02, 3.50),
    (5, "Eps Mid", "Mid Cap", 8.0, 0.18, 0.16, -0.36, 0.50),
])


# --- filtering ---

def test_filter_keeps_the_chosen_categories_with_at_least_min_years():
    assert filter_funds(SUMMARY, ["Flexi Cap", "Mid Cap"], 5).scheme_code.tolist() == [1, 3, 5]
    assert filter_funds(SUMMARY, ["Flexi Cap"], 0).scheme_code.tolist() == [1, 2]
    assert filter_funds(SUMMARY, ["Mid Cap"], 5.0).scheme_code.tolist() == [3, 5]   # exactly 5 years is kept


def test_filter_with_no_category_is_empty_and_index_is_reset():
    assert filter_funds(SUMMARY, [], 0).empty
    assert list(filter_funds(SUMMARY, ["Mid Cap"], 0).index) == [0, 1]


# --- top Calmar ---

def test_top_calmar_is_best_first_without_missing_ties_in_input_order():
    from explorer_logic import TOP_N, top_calmar
    assert TOP_N == 10
    assert top_calmar(SUMMARY, 3).scheme_code.tolist() == [4, 3, 1]
    assert top_calmar(SUMMARY, 10).scheme_code.tolist() == [4, 3, 1, 5]   # 2 has no Calmar
    assert list(top_calmar(SUMMARY, 2).index) == [0, 1]
    assert top_calmar(SUMMARY.iloc[:0], 10).empty


# --- one fund's detail figures ---

def test_fund_detail_gives_the_four_tile_values_in_order():
    from explorer_logic import fund_detail
    detail = fund_detail(SUMMARY.iloc[0])
    assert list(detail) == ["5Y CAGR", "Volatility (3Y)", "Max DD (5Y)", "Calmar (5Y)"]
    assert list(detail.values()) == [0.15, 0.14, -0.30, 0.50]


def test_fund_detail_missing_values_stay_none():
    from explorer_logic import fund_detail
    detail = fund_detail(SUMMARY.iloc[1])
    assert detail == {"5Y CAGR": None, "Volatility (3Y)": 0.13, "Max DD (5Y)": None, "Calmar (5Y)": None}


def test_each_tile_has_a_format_kind_ui_knows():
    from explorer_logic import DETAIL_TILES, fund_detail
    from ui import FORMAT_KINDS, fmt_value
    assert [label for label, _, _ in DETAIL_TILES] == list(fund_detail(SUMMARY.iloc[0]))
    assert all(kind in FORMAT_KINDS for _, _, kind in DETAIL_TILES)
    assert [fmt_value(v, k) for (_, _, k), v in zip(DETAIL_TILES, fund_detail(SUMMARY.iloc[0]).values())] == \
        ["15.0%", "14.0%", "-30.0%", "0.50"]


# --- selection: scatter click or table row -> scheme code; the most recent one wins ---

def _payload(*points):
    """The dict Streamlit stores under a plotly chart's key after a point click (selection_mode="points")."""
    return {"selection": {"points": list(points), "point_indices": [p["point_index"] for p in points],
                          "box": [], "lasso": []}}


def _point(code, idx=0):
    return {"curve_number": 0, "point_number": idx, "point_index": idx, "x": 0.14, "y": 0.15,
            "customdata": [code, 0.5, -0.3, 10.0], "legendgroup": "Flexi Cap"}


def test_a_clicked_point_gives_its_scheme_code_from_customdata():
    from explorer_logic import fund_from_click
    assert fund_from_click(_payload(_point(119551))) == 119551
    assert fund_from_click(_payload(_point(7, 2), _point(8, 3))) == 7     # first point of a multi-point event


@pytest.mark.parametrize("payload", [None, {}, {"selection": {}}, _payload(), _payload({"point_index": 0})])
def test_an_empty_or_codeless_click_gives_none(payload):
    from explorer_logic import fund_from_click
    assert fund_from_click(payload) is None


def test_a_selected_row_gives_its_scheme_code():
    from explorer_logic import fund_from_rows
    assert fund_from_rows([1], [11, 22, 33]) == 22
    assert fund_from_rows([], [11, 22, 33]) is None
    assert fund_from_rows([9], [11, 22, 33]) is None


def test_the_table_changes_the_fund_only_when_its_own_pick_changed():
    from explorer_logic import next_fund
    assert next_fund(current=None, pick=22, last_pick=None) == 22      # a new row
    assert next_fund(current=7, pick=22, last_pick=22) == 7            # same row; a later dot click stays
    assert next_fund(current=22, pick=None, last_pick=22) is None      # the row was deselected
    assert next_fund(current=7, pick=None, last_pick=None) == 7        # fresh table (filters changed)


# --- category pills: start from the shared category until the user changes them ---

CATS = ["Corporate Bond", "Flexi Cap", "Mid Cap"]


def test_untouched_pills_follow_the_shared_category():
    from explorer_logic import seed_categories
    assert seed_categories(None, "Mid Cap", CATS) == ["Mid Cap"]
    assert seed_categories(None, "Not a category", CATS) == []


def test_touched_pills_keep_the_users_choice_even_an_empty_one():
    from explorer_logic import seed_categories
    assert seed_categories(["Flexi Cap", "Corporate Bond"], "Mid Cap", CATS) == ["Flexi Cap", "Corporate Bond"]
    assert seed_categories([], "Mid Cap", CATS) == []
    assert seed_categories(["Gone", "Mid Cap"], "Flexi Cap", CATS) == ["Mid Cap"]


# --- sentences at the top of the page ---

def test_sentences_count_the_funds_and_name_the_top_calmar_fund():
    from explorer_logic import explorer_insights
    funds = filter_funds(SUMMARY, ["Flexi Cap", "Mid Cap"], 5)
    from ui import MIXED_TAG as MIXED
    out = explorer_insights(funds, ["Flexi Cap", "Mid Cap"], 5)
    assert out == ["3 funds in Flexi Cap and Mid Cap have at least 5 years of history.",
                   "Gamma Mid has the highest Calmar ratio here, 0.80: a 20.0% 5-year CAGR against a "
                   "-25.0% maximum drawdown in the last 5 years. " + MIXED]


def test_corporate_bond_in_the_filter_adds_the_calmar_caveat():
    from explorer_logic import CALMAR_CAVEAT_CATEGORY, explorer_insights
    assert CALMAR_CAVEAT_CATEGORY == "Corporate Bond"
    cats = ["Corporate Bond", "Flexi Cap", "Mid Cap"]
    out = explorer_insights(filter_funds(SUMMARY, cats, 2.5), cats, 2.5)
    assert len(out) == 3
    assert out[0] == "5 funds in Corporate Bond, Flexi Cap and Mid Cap have at least 2.5 years of history."
    assert out[1].startswith("Delta Bond has the highest Calmar ratio here, 3.50")
    assert "Corporate Bond" in out[2] and "drawdown" in out[2]
    assert not any("Corporate Bond funds" in s for s in explorer_insights(SUMMARY, ["Mid Cap"], 0))


def test_one_fund_and_no_minimum_read_naturally():
    from explorer_logic import explorer_insights
    one = filter_funds(SUMMARY, ["Corporate Bond"], 0)
    assert explorer_insights(one, ["Corporate Bond"], 0)[0] == "1 fund in Corporate Bond."


def test_no_funds_or_no_calmar_drop_sentences_and_never_print_nan():
    from explorer_logic import explorer_insights
    from ui import MIXED_TAG as OVERSTATED_TAG
    assert explorer_insights(SUMMARY.iloc[:0], ["Mid Cap"], 5) == []
    out = explorer_insights(SUMMARY.iloc[[1]], ["Flexi Cap"], 0)       # one fund, no Calmar
    assert out == ["1 fund in Flexi Cap."]
    text = " ".join(explorer_insights(SUMMARY, ["Corporate Bond", "Flexi Cap", "Mid Cap"], 0))
    assert "nan" not in text.lower() and text.count(OVERSTATED_TAG) <= 1


def test_logic_module_needs_no_streamlit():
    assert "streamlit" not in explorer_logic.__dict__ and "st" not in explorer_logic.__dict__


# --- page through AppTest on the real dash.db ---

def _db(sql, params=()):
    with sqlite3.connect(DB) as con:
        return con.execute(sql, params).fetchall()


def _page(category=None):
    from streamlit.testing.v1 import AppTest
    from state import CATEGORY_KEY
    at = AppTest.from_file(APP, default_timeout=60)
    if category is not None:
        at.session_state[CATEGORY_KEY] = category
    at.run()
    at.sidebar.radio[0].set_value("Scheme explorer").run()
    _ok(at)
    return at


def _ok(at):
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    assert len(at.error) == 0, [e.value for e in at.error]


def _charts(at):
    return [json.loads(c.proto.spec) for c in at.get("plotly_chart")]


def _scatter(at):
    return _charts(at)[0]


def _points(at):
    return [cd[0] for t in _scatter(at)["data"] for cd in t["customdata"]]


def _plottable(cats, min_years):
    marks = ",".join("?" * len(cats))
    return sorted(r[0] for r in _db(f"""SELECT scheme_code FROM scheme_summary WHERE category IN ({marks})
                                        AND years_of_history >= ? AND cagr_5y IS NOT NULL AND vol_3y IS NOT NULL""",
                                     (*cats, min_years)))


def _top10_codes(cat):
    return [r[0] for r in _db("""SELECT scheme_code FROM scheme_summary WHERE category = ? AND years_of_history >= 5
                                 AND calmar_5y IS NOT NULL ORDER BY calmar_5y DESC LIMIT 10""", (cat,))]


def _prompt_shown(at):
    from views.explorer import PROMPT
    return any(PROMPT in m.value for m in [*at.markdown, *at.caption, *at.info])


def test_first_load_shows_the_shared_category_the_prompt_and_no_detail():
    from views.explorer import CATS_KEY
    at = _page()
    assert at.button_group(key=CATS_KEY).value == ["Flexi Cap"]
    assert sorted(_points(at)) == _plottable(["Flexi Cap"], 5)
    assert _prompt_shown(at)
    assert len(at.metric) == 0 and len(_charts(at)) == 1          # the scatter only, no drawdown chart


def test_scatter_is_one_trace_per_category_in_its_colour_with_the_code_first_in_customdata():
    from theme import CAT_COLORS, FONT
    from views.explorer import CATS_KEY
    at = _page()
    at.button_group(key=CATS_KEY).set_value(["Flexi Cap", "Mid Cap"]).run()
    _ok(at)
    spec = _scatter(at)
    assert {t["name"]: t["marker"]["color"] for t in spec["data"]} == {c: CAT_COLORS[c] for c in ("Flexi Cap", "Mid Cap")}
    assert sorted(_points(at)) == _plottable(["Flexi Cap", "Mid Cap"], 5)
    assert spec["layout"]["template"]["layout"]["font"]["family"] == FONT     # the "mf" template
    assert spec["layout"].get("showlegend") is False
    tpl = spec["data"][0]["hovertemplate"]
    assert "%{hovertext}" in tpl and "5Y CAGR" in tpl and "Volatility (3Y)" in tpl


def test_the_slider_filters_the_scatter_points():
    from views.explorer import YEARS_KEY
    at = _page()
    assert at.slider(key=YEARS_KEY).value == 5.0
    at.slider(key=YEARS_KEY).set_value(10.0).run()
    _ok(at)
    assert sorted(_points(at)) == _plottable(["Flexi Cap"], 10)
    assert len(_points(at)) < len(_plottable(["Flexi Cap"], 5))


def test_pills_start_from_the_shared_category_and_never_write_it():
    from state import CATEGORY_KEY
    from views.explorer import CATS_KEY
    at = _page("Mid Cap")
    assert at.button_group(key=CATS_KEY).value == ["Mid Cap"]
    at.button_group(key=CATS_KEY).set_value(["Mid Cap", "ELSS"]).run()
    _ok(at)
    assert at.session_state[CATEGORY_KEY] == "Mid Cap"
    assert sorted(_points(at)) == _plottable(["Mid Cap", "ELSS"], 5)


def test_untouched_pills_follow_the_shared_category_and_touched_ones_keep_the_users_choice():
    from state import CATEGORY_KEY
    from views.explorer import CATS_KEY
    at = _page()
    at.sidebar.radio[0].set_value("Drawdown").run()
    at.session_state[CATEGORY_KEY] = "Small Cap"
    at.sidebar.radio[0].set_value("Scheme explorer").run()
    _ok(at)
    assert at.button_group(key=CATS_KEY).value == ["Small Cap"]          # re-seeded: never touched
    at.button_group(key=CATS_KEY).set_value(["ELSS"]).run()
    at.sidebar.radio[0].set_value("Drawdown").run()
    at.session_state[CATEGORY_KEY] = "Mid Cap"
    at.sidebar.radio[0].set_value("Scheme explorer").run()
    _ok(at)
    assert at.button_group(key=CATS_KEY).value == ["ELSS"]               # the user's own choice is kept


def test_no_category_shows_an_empty_state_line_not_an_error():
    from views.explorer import CATS_KEY, NO_CATEGORY
    at = _page()
    at.button_group(key=CATS_KEY).set_value([]).run()
    _ok(at)
    assert any(NO_CATEGORY in m.value for m in [*at.markdown, *at.caption, *at.info])
    assert len(_charts(at)) == 0


def test_top10_table_is_the_best_calmar_funds_numeric_with_a_dash_placeholder():
    from ui import DASH
    at = _page()
    grid = at.dataframe[0]
    df = grid.value
    assert list(df.columns) == ["Scheme", "5Y CAGR", "Max DD (5Y)", "Calmar (5Y)", "Category"]
    names = dict(_db("SELECT scheme_code, scheme_name FROM scheme_summary"))
    assert df["Scheme"].tolist() == [names[c] for c in _top10_codes("Flexi Cap")]
    assert pd.api.types.is_float_dtype(df["Calmar (5Y)"]) and pd.api.types.is_float_dtype(df["5Y CAGR"])
    assert grid.proto.placeholder == DASH


def _detail_tiles(at):
    return {m.label: m.value for m in at.metric}


def _expected_tiles(code):
    from ui import fmt_value
    cagr, vol, dd, calmar = _db("SELECT cagr_5y, vol_3y, max_dd_5y, calmar_5y FROM scheme_summary WHERE scheme_code = ?",
                                (code,))[0]
    return {"5Y CAGR": fmt_value(cagr, "pct"), "Volatility (3Y)": fmt_value(vol, "pct"),
            "Max DD (5Y)": fmt_value(dd, "pct"), "Calmar (5Y)": fmt_value(calmar, "ratio")}


def _assert_detail(at, code):
    assert not _prompt_shown(at)
    assert _detail_tiles(at) == _expected_tiles(code)
    name = _db("SELECT scheme_name FROM scheme_summary WHERE scheme_code = ?", (code,))[0][0]
    assert any(name in m.value for m in at.markdown)
    dd = _charts(at)[-1]
    rows = _db("SELECT date, drawdown FROM drawdown_daily WHERE scheme_code = ? ORDER BY date", (code,))
    assert dd["data"][0]["customdata"][0] == code
    assert dd["data"][0]["x"] == [r[0] for r in rows]
    assert dd["data"][0]["y"] == pytest.approx([r[1] for r in rows])


def test_a_table_row_opens_that_funds_detail_tiles_and_drawdown_chart():
    at = _page()
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": [1], "columns": [], "cells": []}}
    at.run()
    _ok(at)
    _assert_detail(at, _top10_codes("Flexi Cap")[1])


def test_the_scatter_callback_sets_the_fund_from_a_real_shaped_click():
    from views.explorer import FUND_KEY, select_fund_from_chart
    session = {"chart": _payload(_point(119551))}
    select_fund_from_chart("chart", session)
    assert session[FUND_KEY] == 119551
    session["chart"] = _payload()                     # a click on empty space clears the pick
    select_fund_from_chart("chart", session)
    assert session[FUND_KEY] is None


def test_the_scatter_is_wired_to_that_callback_and_its_fund_opens_the_detail():
    from views.explorer import FUND_KEY
    at = _page()
    assert at.get("plotly_chart")[0].proto.selection_mode    # points selection is on
    code = _plottable(["Flexi Cap"], 5)[0]
    at.session_state[FUND_KEY] = code
    at.run()
    _ok(at)
    _assert_detail(at, code)


def test_a_dot_click_after_a_row_wins_and_a_row_change_after_it_wins_again():
    from views.explorer import FUND_KEY
    at = _page()
    top = _top10_codes("Flexi Cap")
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": [0], "columns": [], "cells": []}}
    at.run()
    at.session_state[FUND_KEY] = top[3]                # what the dot-click callback writes
    at.run()
    _ok(at)
    _assert_detail(at, top[3])                         # the still-ticked row does not override it
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": [2], "columns": [], "cells": []}}
    at.run()
    _ok(at)
    _assert_detail(at, top[2])


def test_a_fund_filtered_out_shows_the_prompt():
    from views.explorer import FUND_KEY, YEARS_KEY
    young = _db("""SELECT scheme_code FROM scheme_summary WHERE category = 'Flexi Cap' AND years_of_history < 10
                   AND years_of_history >= 5 AND cagr_5y IS NOT NULL LIMIT 1""")[0][0]
    at = _page()
    at.session_state[FUND_KEY] = young
    at.run()
    assert not _prompt_shown(at)
    at.slider(key=YEARS_KEY).set_value(10.0).run()
    _ok(at)
    assert _prompt_shown(at) and len(at.metric) == 0


def test_sentences_at_the_top_come_from_the_logic():
    at = _page()
    text = " ".join(m.value for m in at.markdown)
    assert "funds in Flexi Cap have at least 5 years of history." in text
    assert "has the highest Calmar ratio here" in text
    assert "nan" not in text.lower()
    from ui import OVERSTATED_TAG
    assert text.count(OVERSTATED_TAG) <= 1


def test_no_duplicate_widget_labels_on_the_page():
    at = _page()
    labels = [w.label for kind in ("button_group", "selectbox", "multiselect", "radio", "slider")
              for w in at.main.get(kind)]
    assert len(labels) == len(set(labels)), labels


# --- fix round: shared helpers, constants and the scatter's callback binding ---

def test_as_float_is_the_one_missing_value_helper():
    from explorer_logic import as_float
    assert as_float(None) is None and as_float(NAN) is None and as_float("x") is None
    assert as_float(2) == 2.0 and isinstance(as_float(2), float)
    import views.explorer
    assert not hasattr(views.explorer, "_none")


def test_scatter_hover_and_customdata_come_from_one_field_list():
    from explorer_logic import HOVER_FIELDS, scatter_customdata, scatter_hovertemplate
    tpl = scatter_hovertemplate("Mid Cap")
    for i, (col, label, fmt) in enumerate(HOVER_FIELDS, start=1):
        assert f"{label} %{{customdata[{i}]:{fmt}}}" in tpl
    rows = scatter_customdata(SUMMARY.iloc[[0, 1]])
    assert rows[0] == [1, *[SUMMARY.iloc[0][c] for c, _, _ in HOVER_FIELDS]]
    assert rows[1][0] == 2 and None in rows[1]               # missing values become null, not NaN
    assert "Mid Cap" in tpl and "%{hovertext}" in tpl


class _Stub:
    """Records st calls made by a view helper run outside a Streamlit app."""
    def __init__(self, monkeypatch, module):
        from types import SimpleNamespace
        self.calls = []
        for name in ("markdown", "caption", "plotly_chart"):
            monkeypatch.setattr(module.st, name, lambda *a, _n=name, **k: self.calls.append((_n, a, k)))
        monkeypatch.setattr(module.st, "dataframe", lambda *a, **k: (self.calls.append(("dataframe", a, k)),
                            SimpleNamespace(selection=SimpleNamespace(rows=[])))[1])

    def get(self, name):
        return [(a, k) for n, a, k in self.calls if n == name]


def _view_funds():
    from charts import fund_names
    return fund_names(SUMMARY)


def test_top_table_header_and_length_follow_top_n(monkeypatch):
    import views.explorer as ve
    stub = _Stub(monkeypatch, ve)
    monkeypatch.setattr(ve, "TOP_N", 3)
    ve._top_table(_view_funds(), "explorer_top_test")
    assert any(a[0].startswith("**Top 3 by Calmar ratio.**") for a, _ in stub.get("markdown"))
    [(args, _)] = stub.get("dataframe")
    assert len(args[0].data) == 3


def test_the_scatter_on_select_is_bound_to_select_fund_from_chart_with_its_key(monkeypatch):
    import views.explorer as ve
    stub = _Stub(monkeypatch, ve)
    ve._scatter(_view_funds(), ["Flexi Cap", "Mid Cap"], "scatter_key")
    [(_, kw)] = stub.get("plotly_chart")
    assert kw["key"] == "scatter_key" and kw["selection_mode"] == "points"
    cb = kw["on_select"]
    assert cb.func is ve.select_fund_from_chart and cb.args == ("scatter_key",)
    session = {"scatter_key": _payload(_point(3))}          # the payload Streamlit stores under that key
    cb(session=session)
    assert session[ve.FUND_KEY] == 3


def test_the_min_years_slider_shows_one_decimal():
    from views.explorer import YEARS_KEY
    at = _page()
    assert at.slider(key=YEARS_KEY).proto.format == "%.1f"


def test_the_top_table_header_on_the_page_names_top_n():
    from explorer_logic import TOP_N
    at = _page()
    assert any(m.value.startswith(f"**Top {TOP_N} by Calmar ratio.**") for m in at.markdown)
    assert len(at.dataframe[0].value) == TOP_N


def test_views_do_not_import_each_other_and_the_drawdown_chart_names_funds_itself(monkeypatch):
    import drawdown_view
    import views.drawdown
    import views.explorer
    assert views.explorer.drawdown_chart is views.drawdown.drawdown_chart is drawdown_view.drawdown_chart
    assert "views.drawdown" not in {getattr(v, "__module__", "") for v in vars(views.explorer).values()}
    stub = _Stub(monkeypatch, drawdown_view)
    code = _db("SELECT scheme_code, scheme_name FROM scheme_summary LIMIT 1")[0]
    drawdown_view.drawdown_chart(pd.DataFrame({"scheme_code": [code[0]], "scheme_name": [code[1]]}), [code[0]], "k")
    [(args, kw)] = stub.get("plotly_chart")
    assert kw["key"] == "k" and args[0].data[0].name == code[1]
