"""Drawdown: pure logic (drawdown_logic) and the page through AppTest on the real dash.db."""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

import drawdown_logic  # noqa: E402
from drawdown_logic import PRESELECT_N, order_funds, preselect  # noqa: E402
from state import preselected_rows  # noqa: E402

APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"
NAN = float("nan")


def _funds(rows):
    """Fund rows: (scheme_code, scheme_name, max_dd_full)."""
    return pd.DataFrame(rows, columns=["scheme_code", "scheme_name", "max_dd_full"])


# --- preselection: worst 3 by full-history max drawdown ---

def test_preselect_is_the_three_deepest_full_history_drawdowns_deepest_first():
    f = _funds([(1, "A", -0.10), (2, "B", -0.40), (3, "C", -0.20), (4, "D", -0.35), (5, "E", -0.05)])
    assert PRESELECT_N == 3
    assert preselect(f) == [2, 4, 3]


def test_preselect_puts_missing_drawdown_last():
    f = _funds([(1, "A", NAN), (2, "B", -0.10), (3, "C", NAN), (4, "D", -0.20)])
    assert preselect(f) == [4, 2, 1]


def test_preselect_with_fewer_than_three_funds_takes_them_all():
    assert preselect(_funds([(7, "A", -0.1), (8, "B", -0.2)])) == [8, 7]
    assert preselect(_funds([])) == []


def test_preselected_rows_are_table_positions_of_the_worst_three():
    f = order_funds(_funds([(1, "A", -0.10), (2, "B", -0.40), (3, "C", NAN), (4, "D", -0.35), (5, "E", -0.2)]))
    assert f.scheme_code.tolist() == [2, 4, 5, 1, 3]
    assert preselected_rows(f, preselect) == [0, 1, 2]
    assert preselected_rows(order_funds(_funds([(1, "A", NAN)])), preselect) == [0]


# --- table selection -> scheme codes and the fund cap (shared with Rolling via state.py) ---

CODES = [11, 22, 33, 44, 55, 66, 77]


def test_selected_rows_map_to_codes_in_table_order_and_unknown_rows_are_ignored():
    from state import selected_codes
    assert selected_codes([3, 0, 5, 99], CODES) == [11, 44, 66]
    assert selected_codes([], CODES) == []


def test_cap_keeps_the_first_five_and_flags_it():
    from state import cap_funds
    from state import MAX_FUNDS
    assert MAX_FUNDS == 5
    assert cap_funds(CODES[:6]) == (CODES[:5], True)
    assert cap_funds(CODES[:5]) == (CODES[:5], False)


def test_logic_modules_do_not_re_export_shared_helpers():
    """Shared helpers have one home (state / charts); the pages import them from there, not via a logic module."""
    import rolling_logic
    for mod in (drawdown_logic, rolling_logic):
        for name in ("selected_codes", "cap_funds", "fund_names", "LABEL_MAX_CHARS", "preselected_rows"):
            assert not hasattr(mod, name), (mod.__name__, name)


# --- the drawdown table ---

TABLE_COLUMNS = ["Fund", "Max DD 5Y", "Max DD full", "Peak", "Trough", "Recovered", "Days to recover"]


def _table_rows():
    """One recovered fund, one still below its peak, one too young for a 5Y figure (as scheme_summary gives them)."""
    return pd.DataFrame({
        "display_name": ["Recovered Fund", "Underwater Fund", "Young Fund"],
        "max_dd_5y": [-0.2345, -0.321, None], "max_dd_full": [-0.456, -0.321, -0.1],
        "peak_date": ["2020-01-17", "2024-09-26", "2024-01-02"],
        "trough_date": ["2020-03-23", "2025-03-03", "2024-06-04"],
        "recovery_date": ["2020-11-09", None, "2024-08-01"],
        "days_to_recover": [231.0, None, 58.0]}, dtype=object)


def test_table_columns_in_order():
    from drawdown_logic import drawdown_table_style
    assert list(drawdown_table_style(_table_rows()).data.columns) == TABLE_COLUMNS


def test_table_renders_percent_one_decimal_iso_dates_integer_days_and_a_dash_when_not_recovered():
    from drawdown_logic import drawdown_table_style
    html = drawdown_table_style(_table_rows()).to_html()
    for shown in (">-23.4%<", ">-45.6%<", ">-32.1%<", ">2020-01-17<", ">2020-03-23<", ">2020-11-09<", ">231<", ">58<"):
        assert shown in html, shown
    assert html.count(">—<") == 3          # underwater: recovered + days; young: 5Y max DD
    assert "231.0" not in html and ">None<" not in html and "nan" not in html.lower()


def test_table_numbers_stay_numeric_so_the_grid_sorts_them_and_missing_cells_stay_null():
    from drawdown_logic import drawdown_table_style
    data = drawdown_table_style(_table_rows()).data
    assert pd.api.types.is_float_dtype(data["Max DD 5Y"]) and pd.api.types.is_float_dtype(data["Max DD full"])
    assert str(data["Days to recover"].dtype) == "Int64"
    assert data["Days to recover"].iloc[0] == 231
    assert pd.isna(data["Days to recover"].iloc[1]) and pd.isna(data["Recovered"].iloc[1])


# --- sentences at the top of the page ---

TAG = "Drawdowns likely understated: surviving funds only."   # ui.DRAWDOWN_TAG (independent literal)
INS_COLS = ["scheme_name", "max_dd_full", "years_of_history", "peak_date", "trough_date", "recovery_date",
            "days_to_recover"]


def _ins(rows):
    return pd.DataFrame(rows, columns=INS_COLS)


CAT_FUNDS = _ins([("Alpha Fund", -0.30, 10.0, "2020-01-17", "2020-03-23", "2020-11-09", 231.0),
                  ("Beta Fund", -0.50, 8.0, "2019-12-31", "2020-03-24", None, None),
                  ("Gamma Fund", -0.40, 6.0, "2020-01-20", "2020-03-23", "2021-01-04", 287.0),
                  ("Young Fund", -0.10, 2.0, "2025-01-02", "2025-03-03", "2025-05-01", 59.0)])
IDX_FUNDS = _ins([("Index A", -0.38, 12.0, "2020-01-14", "2020-03-23", "2020-12-01", 253.0),
                  ("Index B", -0.36, 9.0, "2020-01-14", "2020-03-23", "2020-12-03", 255.0)])


def test_median_then_the_deepest_fund_still_below_its_peak():
    from drawdown_logic import drawdown_insights
    assert drawdown_insights(CAT_FUNDS, "Mid Cap") == [
        "Mid Cap's median full-history max drawdown was -40.0% across 3 funds with 5+ years of history. " + TAG,
        "Beta Fund fell furthest in Mid Cap: -50.0% from its peak on 31 Dec 2019 to 24 Mar 2020, "
        "and is still below that peak.",
    ]


def test_a_deepest_fund_that_recovered_says_when_and_how_long_it_took():
    from drawdown_logic import drawdown_insights
    funds = CAT_FUNDS[CAT_FUNDS.scheme_name != "Beta Fund"]
    assert drawdown_insights(funds, "Mid Cap")[1] == (
        "Gamma Fund fell furthest in Mid Cap: -40.0% from its peak on 20 Jan 2020 to 23 Mar 2020, "
        "and was back at that peak on 4 Jan 2021, 287 days later.")


def test_the_index_category_reads_like_any_other_category():
    from drawdown_logic import drawdown_insights
    out = drawdown_insights(IDX_FUNDS, "Index Fund")
    assert out[0] == ("Index Fund's median full-history max drawdown was -37.0% across 2 funds with 5+ years "
                      "of history. " + TAG)


def test_no_sentence_compares_with_an_index():
    from drawdown_logic import drawdown_insights
    for s in drawdown_insights(CAT_FUNDS, "Mid Cap"):
        assert "against" not in s and "Index" not in s


def test_empty_and_nan_inputs_drop_sentences_and_never_print_nan():
    from drawdown_logic import drawdown_insights
    assert drawdown_insights(_ins([]), "Mid Cap") == []
    young = _ins([("A", NAN, 2.0, None, None, None, None)])
    assert drawdown_insights(young, "Mid Cap") == []


def test_at_most_one_tag_and_every_median_sentence_ends_with_it():
    from drawdown_logic import drawdown_insights
    out = drawdown_insights(CAT_FUNDS, "Mid Cap")
    assert " ".join(out).count(TAG) == 1
    assert all(s.endswith(TAG) for s in out if "median" in s)
    assert drawdown_logic.DRAWDOWN_TAG is __import__("ui").DRAWDOWN_TAG == TAG


def test_logic_module_needs_no_streamlit():
    assert "streamlit" not in drawdown_logic.__dict__ and "st" not in drawdown_logic.__dict__


# --- page through AppTest on the real dash.db ---

def _db(sql, params=()):
    with sqlite3.connect(DB) as con:
        return con.execute(sql, params).fetchall()


def _ranked_codes(cat):
    """Every fund of `cat` in the table's order: deepest full-history max drawdown first, missing last."""
    return [r[0] for r in _db("""SELECT scheme_code FROM scheme_summary WHERE category = ?
                                 ORDER BY max_dd_full IS NULL, max_dd_full""", (cat,))]


def _page(category=None):
    from streamlit.testing.v1 import AppTest
    from state import CATEGORY_KEY
    at = AppTest.from_file(APP, default_timeout=60)
    if category is not None:
        at.session_state[CATEGORY_KEY] = category
    at.run()
    at.sidebar.radio[0].set_value("Drawdown").run()
    _ok(at)
    return at


def _ok(at):
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    assert len(at.error) == 0, [e.value for e in at.error]


def _select(at, rows):
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": rows, "columns": [], "cells": []}}
    at.run()
    _ok(at)


def _charts(at):
    return [json.loads(c.proto.spec) for c in at.get("plotly_chart")]


def _fund_codes(at):
    [spec] = _charts(at)
    return [t["customdata"][0] for t in spec["data"]]


def test_first_load_is_flexi_cap_with_the_three_deepest_drawdowns_ticked_and_drawn():
    from state import CATEGORY_KEY
    from theme import FONT, FUND_LINE_COLORS
    at = _page()
    assert at.button_group(key=CATEGORY_KEY).value == "Flexi Cap"
    assert at.session_state[at.dataframe[0].key]["selection"]["rows"] == [0, 1, 2]
    assert _fund_codes(at) == _ranked_codes("Flexi Cap")[:3]
    [spec] = _charts(at)
    assert [t["line"]["color"] for t in spec["data"]] == FUND_LINE_COLORS[:3]
    layout = spec["layout"]
    assert layout["template"]["layout"]["font"]["family"] == FONT        # the "mf" template
    assert layout.get("showlegend") in (None, False)
    assert not layout.get("title", {}).get("text")
    assert layout["yaxis"]["tickformat"] == ".0%"
    assert any(s.get("y0") == 0 and s.get("y1") == 0 for s in layout.get("shapes", []))   # zero baseline


def test_fund_lines_are_the_full_history_drawdown_from_the_db_with_short_end_labels():
    from charts import LABEL_MAX_CHARS
    at = _page()
    [spec] = _charts(at)
    code = _ranked_codes("Flexi Cap")[0]
    rows = _db("SELECT date, drawdown FROM drawdown_daily WHERE scheme_code = ? ORDER BY date", (code,))
    assert spec["data"][0]["x"] == [r[0] for r in rows]
    assert spec["data"][0]["y"] == pytest.approx([r[1] for r in rows])
    assert all(len(a["text"]) <= LABEL_MAX_CHARS for a in spec["layout"]["annotations"])


def test_setting_the_shared_category_changes_the_table_and_reticks_its_worst_three():
    from state import CATEGORY_KEY
    at = _page()
    _select(at, [5])
    at.session_state[CATEGORY_KEY] = "Small Cap"
    at.run()
    _ok(at)
    assert "Small Cap" in at.dataframe[0].key
    assert len(at.dataframe[0].value) == len(_ranked_codes("Small Cap"))
    assert at.session_state[at.dataframe[0].key]["selection"]["rows"] == [0, 1, 2]
    assert _fund_codes(at) == _ranked_codes("Small Cap")[:3]     # never empty after a category change


def test_a_pill_change_redraws_the_new_categorys_worst_three():
    from state import CATEGORY_KEY
    at = _page()
    at.button_group(key=CATEGORY_KEY).set_value("Mid Cap").run()
    _ok(at)
    assert _fund_codes(at) == _ranked_codes("Mid Cap")[:3]


def test_a_selection_change_changes_the_lines_in_table_order():
    at = _page()
    _select(at, [6, 4])
    assert _fund_codes(at) == [_ranked_codes("Flexi Cap")[i] for i in (4, 6)]


def test_six_ticked_draws_the_first_five_with_the_cap_caption():
    from state import MAX_FUNDS
    at = _page()
    assert not any(f"Showing the first {MAX_FUNDS}." in c.value for c in at.caption)
    _select(at, [0, 1, 2, 3, 4, 5])
    assert _fund_codes(at) == _ranked_codes("Flexi Cap")[:MAX_FUNDS]
    assert any(f"Showing the first {MAX_FUNDS}." in c.value for c in at.caption)


def test_nothing_ticked_shows_a_hint_and_no_fund_lines():
    at = _page()
    _select(at, [])
    assert len(_charts(at)) == 0
    assert any("Select" in c.value and "rows" in c.value for c in at.caption)


def test_table_columns_and_a_fund_still_below_its_peak_shows_a_dash():
    from ui import DASH
    at = _page()
    grid = at.dataframe[0]
    df = grid.value
    assert list(df.columns) == TABLE_COLUMNS
    under = _db("""SELECT scheme_name FROM scheme_summary WHERE category = 'Flexi Cap' AND recovery_date IS NULL
                   AND max_dd_full IS NOT NULL LIMIT 1""")[0][0]
    row = df[df["Fund"] == under].iloc[0]
    assert pd.isna(row["Recovered"]) and pd.isna(row["Days to recover"])
    assert grid.proto.placeholder == DASH == "—"           # what the grid draws for those null cells
    assert pd.api.types.is_float_dtype(df["Max DD full"])  # numeric, so the column sorts by value
    days = df["Days to recover"].dropna()
    assert len(days) and all(float(d).is_integer() for d in days)


def test_sentences_at_the_top_come_from_the_logic_with_one_tag():
    at = _page()
    text = " ".join(m.value for m in at.markdown)
    assert "Flexi Cap's median full-history max drawdown was" in text and "fell furthest in Flexi Cap" in text
    assert text.count(TAG) == 1
    assert "nan" not in text.lower()


def test_no_duplicate_widget_labels_on_the_page():
    at = _page()
    labels = [w.label for kind in ("button_group", "selectbox", "multiselect", "radio", "slider")
              for w in at.main.get(kind)]
    assert len(labels) == len(set(labels)), labels
