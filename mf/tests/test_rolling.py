"""Rolling returns: pure logic (rolling_logic) and the page through AppTest on the real dash.db."""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

import rolling_logic  # noqa: E402
from charts import LABEL_MAX_CHARS, fund_names  # noqa: E402
from rolling_logic import PRESELECT_N, fund_table_style, order_funds, preselect, rolling_insights  # noqa: E402
from state import MAX_FUNDS, cap_funds, preselected_rows, selected_codes  # noqa: E402

APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"
NAN = float("nan")


def _funds(rows):
    """Fund table rows: (scheme_code, scheme_name, cagr_3y)."""
    return pd.DataFrame(rows, columns=["scheme_code", "scheme_name", "cagr_3y"])


# --- preselection: top 3 by 3Y CAGR ---

def test_preselect_is_the_top_three_by_3y_cagr_best_first():
    f = _funds([(1, "A", 0.10), (2, "B", 0.30), (3, "C", 0.20), (4, "D", 0.25), (5, "E", 0.05)])
    assert preselect(f) == [2, 4, 3]


def test_preselect_puts_missing_cagr_last():
    f = _funds([(1, "A", NAN), (2, "B", 0.10), (3, "C", NAN), (4, "D", 0.20)])
    assert preselect(f) == [4, 2, 1]


def test_preselect_with_fewer_than_three_funds_takes_them_all():
    assert preselect(_funds([(7, "A", 0.1), (8, "B", 0.2)])) == [8, 7]
    assert preselect(_funds([])) == []


# --- table selection -> scheme codes, preselection vs a cleared selection, the fund cap ---

CODES = [11, 22, 33, 44, 55, 66, 77]


def test_selected_rows_map_to_codes_in_table_order():
    assert selected_codes([3, 0, 5], CODES) == [11, 44, 66]


def test_out_of_range_rows_are_ignored():
    assert selected_codes([1, 99], CODES) == [22]
    assert selected_codes([], CODES) == []


def test_preselected_rows_are_the_table_positions_of_the_top_three():
    f = order_funds(_funds([(1, "A", 0.10), (2, "B", 0.30), (3, "C", NAN), (4, "D", 0.25), (5, "E", 0.20)]))
    assert PRESELECT_N == 3
    assert preselected_rows(f, preselect) == [0, 1, 2]
    assert f.scheme_code[preselected_rows(f, preselect)].tolist() == preselect(f) == [2, 4, 5]


def test_preselected_rows_with_fewer_funds_cover_them_all():
    assert preselected_rows(order_funds(_funds([(1, "A", 0.1), (2, "B", NAN)])), preselect) == [0, 1]
    assert preselected_rows(_funds([]), preselect) == []


def test_cap_keeps_the_first_max_funds_and_flags_it():
    assert MAX_FUNDS == 5
    assert cap_funds(CODES[:6]) == (CODES[:5], True)
    assert cap_funds(CODES[:5]) == (CODES[:5], False)
    assert cap_funds([]) == ([], False)


# --- insight sentences ---

def _roll(rows):
    """category_rolling_3y rows: (month, median, n_schemes)."""
    return pd.DataFrame(rows, columns=["month", "median", "n_schemes"])


CAT = _roll([("2026-09-30", 0.12, 20), ("2026-10-31", 0.10, 21), ("2026-11-30", 0.15, 22)])
IDX = _roll([("2026-09-30", 0.11, 9), ("2026-10-31", 0.12, 9), ("2026-11-30", 0.13, 9)])
FUNDS = _funds([(1, "Alpha Fund", 0.18), (2, "Beta Fund", NAN), (3, "Gamma Fund", 0.21)])
TAG = "Likely overstated: surviving funds only."


def test_two_sentences_latest_median_and_best_fund():
    out = rolling_insights(CAT, FUNDS, "Mid Cap")
    assert out == [
        "Mid Cap's median rolling 3-year CAGR was 15.0% in Nov 2026, across 22 funds. " + TAG,
        "Gamma Fund has the highest 3-year CAGR in Mid Cap: 21.0%.",
    ]


def test_the_tag_is_the_one_shared_constant():
    import overview_logic
    import ui
    assert rolling_logic.OVERSTATED_TAG is overview_logic.OVERSTATED_TAG is ui.OVERSTATED_TAG == TAG


def test_no_sentence_compares_with_an_index():
    for cat, roll in (("Mid Cap", CAT), ("Index Fund", IDX)):
        for s in rolling_insights(roll, FUNDS, cat):
            assert "beat" not in s and "Index Fund median" not in s


def test_empty_inputs_give_no_sentences():
    assert rolling_insights(_roll([]), _funds([]), "Mid Cap") == []


def test_nan_values_drop_sentences_never_print_nan():
    cat = _roll([("2026-10-31", 0.10, 21), ("2026-11-30", NAN, 22)])
    funds = _funds([(1, "A", NAN)])
    out = rolling_insights(cat, funds, "Mid Cap")
    assert out == []


def test_one_tag_on_the_median_sentence():
    out = rolling_insights(CAT, FUNDS, "Mid Cap")
    assert " ".join(out).count(TAG) == 1 and out[0].endswith(TAG)


def test_logic_module_needs_no_streamlit():
    assert "streamlit" not in rolling_logic.__dict__ and "st" not in rolling_logic.__dict__


# --- fund-line palette (theme.FUND_LINE_COLORS) ---

def _rgb_distance(a, b):
    return sum((int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) ** 2 for i in (1, 3, 5)) ** 0.5


def test_fund_line_palette_has_one_colour_per_drawn_fund_all_distinct():
    from theme import FUND_LINE_COLORS
    assert len(FUND_LINE_COLORS) >= MAX_FUNDS
    from itertools import combinations
    assert min(_rgb_distance(a, b) for a, b in combinations(FUND_LINE_COLORS, 2)) >= 50


def test_fund_lines_never_look_like_a_category_median():
    from theme import CAT_COLORS, FUND_LINE_COLORS
    for f in FUND_LINE_COLORS:
        for cat, c in CAT_COLORS.items():
            assert _rgb_distance(f, c) >= 60, (f, cat)


def test_fund_line_end_labels_are_readable_on_the_background():
    from tests.test_theme_ui import _contrast
    from theme import BACKGROUND, FUND_LINE_COLORS
    for f in FUND_LINE_COLORS:
        assert _contrast(f, BACKGROUND) >= 4.5, f   # WCAG AA for text (the end labels)


# --- names: table display name (duplicates get the code) and short end labels ---

def test_unique_names_are_shown_as_they_are():
    out = fund_names(_funds([(1, "Alpha Fund", 0.1)]))
    assert out.display_name.tolist() == ["Alpha Fund"] and out.label.tolist() == ["Alpha Fund"]


def test_a_name_repeated_in_the_category_gets_its_scheme_code():
    out = fund_names(_funds([(101, "Twin Fund", 0.1), (202, "Twin Fund", 0.2), (3, "Solo", 0.3)]))
    assert out.display_name.tolist() == ["Twin Fund (101)", "Twin Fund (202)", "Solo"]
    assert out.label.tolist() == ["Twin Fund (101)", "Twin Fund (202)", "Solo"]


def test_end_labels_drop_former_names_and_are_cut_to_fit_the_margin():
    out = fund_names(_funds([(1, "Sundaram Large Cap Fund ( Formerly Know as Sundaram Blue Chip Fund)", 0.1),
                             (2, "Union ELSS Tax Saver Fund (Formerly Union Tax Saver (ELSS) Fund", 0.1)]))
    assert out.label.tolist() == ["Sundaram Large Cap…", "Union ELSS Tax…"]
    assert all(len(x) <= LABEL_MAX_CHARS for x in out.label)
    assert out.display_name.iloc[0].startswith("Sundaram Large Cap Fund ( Formerly")  # the table keeps it all


def test_cut_labels_of_repeated_names_keep_the_code():
    long = "Kotak Aggressive Hybrid Fund"
    out = fund_names(_funds([(119767, long, 0.1), (5, long, 0.2)]))
    assert out.label.iloc[0].endswith("… (119767)") and len(out.label.iloc[0]) <= LABEL_MAX_CHARS


# --- page through AppTest on the real dash.db ---

def _db(sql, params=()):
    with sqlite3.connect(DB) as con:
        return con.execute(sql, params).fetchall()


def _top3(cat):
    return [r[0] for r in _db("""SELECT scheme_code FROM scheme_summary WHERE category = ? AND cagr_3y IS NOT NULL
                                 ORDER BY cagr_3y DESC LIMIT 3""", (cat,))]


def _ranked_codes(cat):
    """Every fund of `cat` in the table's order: 3Y CAGR best first, missing last."""
    return [r[0] for r in _db("""SELECT scheme_code FROM scheme_summary WHERE category = ?
                                 ORDER BY cagr_3y IS NULL, cagr_3y DESC""", (cat,))]


def _page(category=None):
    from streamlit.testing.v1 import AppTest
    from state import CATEGORY_KEY
    at = AppTest.from_file(APP, default_timeout=60)
    if category is not None:
        at.session_state[CATEGORY_KEY] = category
    at.run()
    at.sidebar.radio[0].set_value("Rolling returns").run()
    _ok(at)
    return at


def _ok(at):
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    assert len(at.error) == 0, [e.value for e in at.error]


def _select(at, rows):
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": rows, "columns": [], "cells": []}}
    at.run()
    _ok(at)


def _chart(at):
    [chart] = at.get("plotly_chart")
    return json.loads(chart.proto.spec)


def _fund_traces(spec):
    """Fund lines: every trace that is not the band (two traces) or the category median."""
    return [t for t in spec["data"][3:]]


def _fund_codes(at, spec):
    """Scheme codes of the drawn fund lines, via the codes carried in their customdata."""
    return [t["customdata"][0] for t in _fund_traces(spec)]


def test_first_load_is_flexi_cap_with_median_band_and_the_top_three_funds():
    from charts import BAND_NAME
    from formatting import hex_to_rgba
    from rolling_logic import ROLL_MIN_FUNDS
    from state import CATEGORY_KEY, DEFAULT_CATEGORY
    from theme import BAND_ALPHA, CAT_COLORS, FUND_LINE_COLORS
    at = _page()
    assert at.button_group(key=CATEGORY_KEY).value == DEFAULT_CATEGORY == "Flexi Cap"
    spec = _chart(at)
    band = next(t for t in spec["data"] if t.get("name") == BAND_NAME)
    assert band["fillcolor"] == hex_to_rgba(CAT_COLORS["Flexi Cap"], BAND_ALPHA)
    median = spec["data"][2]
    rows = _db("SELECT month, median FROM category_rolling_3y WHERE category = 'Flexi Cap' AND n_schemes >= ? "
               "ORDER BY month", (ROLL_MIN_FUNDS,))
    assert median["x"] == [r[0] for r in rows]
    assert median["y"] == pytest.approx([r[1] for r in rows])
    assert median["line"]["color"].upper() == CAT_COLORS["Flexi Cap"] and median["line"]["width"] == 3
    assert _fund_codes(at, spec) == _top3("Flexi Cap")
    assert [t["line"]["color"] for t in _fund_traces(spec)] == FUND_LINE_COLORS[:3]
    assert spec["layout"].get("showlegend") in (None, False)
    assert spec["layout"]["template"]["layout"]["font"]["family"] == __import__("theme").FONT  # the "mf" template
    assert not spec["layout"].get("title", {}).get("text")


def test_fund_lines_are_the_rolling_3y_series_from_the_db():
    at = _page()
    first = _fund_traces(_chart(at))[0]
    code = _top3("Flexi Cap")[0]
    rows = _db("SELECT date, ret_3y FROM rolling_returns WHERE scheme_code = ? AND ret_3y IS NOT NULL ORDER BY date",
               (code,))
    assert first["x"] == [r[0] for r in rows]
    assert first["y"] == pytest.approx([r[1] for r in rows])


def test_changing_the_category_changes_band_and_lines_and_resets_the_selection():
    from formatting import hex_to_rgba
    from state import CATEGORY_KEY
    from theme import BAND_ALPHA, CAT_COLORS
    at = _page()
    _select(at, [5])
    at.button_group(key=CATEGORY_KEY).set_value("Small Cap").run()
    _ok(at)
    spec = _chart(at)
    assert spec["data"][1]["fillcolor"] == hex_to_rgba(CAT_COLORS["Small Cap"], BAND_ALPHA)
    assert _fund_codes(at, spec) == _top3("Small Cap")       # preselection, not row 5 carried over
    assert at.dataframe[0].key != "" and "Small Cap" in at.dataframe[0].key


def test_setting_the_shared_category_in_session_state_drives_the_page():
    at = _page("Mid Cap")
    assert _fund_codes(at, _chart(at)) == _top3("Mid Cap")


def test_a_table_selection_changes_the_lines_drawn_in_table_order():
    at = _page()
    _select(at, [6, 4])
    assert _fund_codes(at, _chart(at)) == [_ranked_codes("Flexi Cap")[i] for i in (4, 6)]


def test_more_than_five_rows_draws_the_first_five_with_the_cap_caption():
    at = _page()
    assert not any("Showing the first 5." in c.value for c in at.caption)
    _select(at, [0, 1, 2, 3, 4, 5])
    assert _fund_codes(at, _chart(at)) == _ranked_codes("Flexi Cap")[:MAX_FUNDS]
    assert any("Showing the first 5." in c.value for c in at.caption)


def test_first_load_ticks_the_preselected_rows_in_the_table():
    at = _page()
    assert at.session_state[at.dataframe[0].key]["selection"]["rows"] == list(range(PRESELECT_N))


def test_a_click_after_first_load_adds_to_the_ticked_preselection():
    # The user sees the top 3 ticked; ticking a fourth row keeps them (no lines vanish).
    at = _page()
    _select(at, [0, 1, 2, 7])
    assert _fund_codes(at, _chart(at)) == [_ranked_codes("Flexi Cap")[i] for i in (0, 1, 2, 7)]


def test_clearing_the_selection_leaves_the_band_only_with_a_hint():
    at = _page()
    _select(at, [1])
    _select(at, [])
    spec = _chart(at)
    assert len(spec["data"]) == 3          # band (two traces) + median, no fund lines
    assert any("Select" in c.value and "rows" in c.value for c in at.caption)


def test_fund_table_columns_and_formats():
    at = _page()
    df = at.dataframe[0].value
    assert list(df.columns) == ["Fund", "3Y CAGR", "5Y CAGR", "Years of history"]
    assert len(df) == len(_ranked_codes("Flexi Cap"))


def test_hidden_months_caption_uses_the_constant():
    from rolling_logic import ROLL_MIN_FUNDS
    at = _page()
    assert any(f"fewer than {ROLL_MIN_FUNDS} funds" in c.value for c in at.caption)


def test_sentences_at_the_top_come_from_the_logic():
    at = _page()
    text = " ".join(m.value for m in at.markdown)
    assert "Flexi Cap's median rolling 3-year CAGR was" in text
    assert "funds. Likely overstated: surviving funds only." in text
    assert "nan" not in text.lower()


def test_only_the_nav_radio_in_the_sidebar_and_no_duplicate_labels_on_the_page():
    at = _page()
    assert len(at.sidebar.selectbox) == 0 and len(at.sidebar.multiselect) == 0
    sidebar_widgets = [w for w in at.sidebar if getattr(w, "label", None) is not None and hasattr(w, "value")]
    assert [w.label for w in sidebar_widgets] == ["Page"]
    labels = [w.label for kind in ("button_group", "selectbox", "multiselect", "radio", "slider")
              for w in at.main.get(kind)]
    assert len(labels) == len(set(labels)), labels


# --- fund table formatting (formatting-free values, Streamlit-free Styler) ---

def test_fund_table_shows_percentages_one_decimal_years_and_a_dash_for_missing():
    funds = pd.DataFrame({"display_name": ["Old Fund", "New Fund"], "cagr_3y": [0.1234, 0.2],
                          "cagr_5y": [0.15, None], "years_of_history": [12.345, None]}, dtype=object)
    html = fund_table_style(funds).to_html()
    for shown in (">12.3%<", ">15.0%<", ">12.3<", ">20.0%<"):
        assert shown in html, shown
    assert html.count(">—<") == 2
    assert ">None<" not in html and ">nan<" not in html.lower()
    assert list(fund_table_style(funds).data.columns) == ["Fund", "3Y CAGR", "5Y CAGR", "Years of history"]


def test_a_fund_under_five_years_shows_a_dash_for_5y_cagr_in_the_grid():
    # Streamlit's grid draws null cells itself (Styler na_rep never reaches them): the cell must be null and
    # the grid's own placeholder must be the dash, so what the browser shows is "—", not "None".
    from ui import DASH
    at = _page()
    grid = at.dataframe[0]
    young = _db("""SELECT scheme_name FROM scheme_summary WHERE category = 'Flexi Cap' AND cagr_5y IS NULL
                   ORDER BY cagr_3y DESC LIMIT 1""")[0][0]
    row = grid.value[grid.value["Fund"] == young].iloc[0]
    shown = grid.proto.placeholder if pd.isna(row["5Y CAGR"]) else row["5Y CAGR"]
    assert shown == DASH == "—"
    assert pd.api.types.is_float_dtype(grid.value["5Y CAGR"])   # numeric, so the column still sorts by value
