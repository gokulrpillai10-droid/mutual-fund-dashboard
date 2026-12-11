"""SIP page insights: pure helpers (sip_view.py) plus page content via AppTest. No benchmark comparison is shown
(T010 ticket 9), so sentences describe each category on its own.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

import sip_view  # noqa: E402
from sip_view import category_funds, category_sip_stats, sip_insights  # noqa: E402
from state import CATEGORY_KEY  # noqa: E402  (the shared category key; was "sip_cat" before T004)
from ui import OVERSTATED_TAG  # noqa: E402

APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"


# --- category stats ---


def test_category_sip_stats_gives_median_and_count_per_category():
    df = pd.DataFrame([("Index Fund", 0.10), ("Index Fund", 0.12), ("Index Fund", 0.14),
                       ("Small Cap", 0.20), ("Small Cap", 0.11), ("Small Cap", None)], columns=["category", "xirr"])
    s = category_sip_stats(df).set_index("category")
    assert s.loc["Small Cap", "median"] == pytest.approx(0.155) and s.loc["Small Cap", "n"] == 2
    assert list(s.columns) == ["median", "n"]


# --- insight sentences ---


def _stats():
    return pd.DataFrame({"category": ["Index Fund", "Mid Cap", "Small Cap"], "median": [0.12, 0.18, 0.21],
                         "n": [10, 15, 20]})


def test_insights_name_the_leading_category_and_describe_the_selected_one_alone():
    out = sip_insights(_stats(), "Mid Cap", day=1, horizon=5)
    assert len(out) == 2
    assert "Small Cap had the highest median 5-year SIP XIRR on day 1: 21.0% across 20 funds" in out[0]
    assert "Mid Cap: median SIP XIRR 18.0% across 15 funds." in out[1]
    # One tag for the page, on the last sentence.
    assert out[1].endswith(OVERSTATED_TAG) and " ".join(out).count(OVERSTATED_TAG) == 1
    text = " ".join(out).lower()
    assert "beat" not in text and "against" not in text and "benchmark" not in text


def test_index_category_selected_is_an_ordinary_category():
    out = sip_insights(_stats(), "Index Fund", day=5, horizon=3)
    assert any("Index Fund: median SIP XIRR 12.0% across 10 funds." in s for s in out)
    assert not any("benchmark" in s for s in out)


def test_insights_drop_sentences_with_missing_numbers():
    stats = _stats()
    stats.loc[stats.category == "Mid Cap", "median"] = float("nan")
    out = sip_insights(stats, "Mid Cap", day=1, horizon=5)
    assert len(out) == 1 and "Small Cap had the highest" in out[0]
    assert all("nan" not in s.lower() and "—" not in s for s in out)


def test_insights_for_empty_stats_are_empty():
    assert sip_insights(_stats().iloc[:0], "Mid Cap", day=1, horizon=5) == []


# --- fund table rows for one category ---


def test_category_funds_sorts_by_xirr_and_disambiguates_repeated_names():
    rows = pd.DataFrame({"category": ["A", "A", "A", "B"], "scheme_code": [1, 2, 3, 4],
                         "scheme_name": ["X", "X", "Y", "X"], "xirr": [0.1, 0.3, 0.2, 0.5]})
    out = category_funds(rows, "A")
    assert out.scheme_code.tolist() == [2, 3, 1]
    assert out.display_name.tolist() == ["X (2)", "Y", "X (1)"]
    assert category_funds(rows, "C").empty


# --- page (AppTest on the real dash.db) ---


def _page():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("SIP returns").run()
    assert len(at.exception) == 0, list(at.exception)
    return at


def _text(at):
    return " ".join([m.value for m in at.markdown] + [c.value for c in at.caption] + [i.value for i in at.info])


def test_sip_page_opens_with_insights_from_the_data():
    at = _page()
    with sqlite3.connect(DB) as con:
        med = pd.read_sql("""SELECT d.category, s.xirr FROM sip_trailing s JOIN dim_scheme d USING (scheme_code)
                             WHERE s.sip_day = 1 AND s.horizon_y = 5""", con).groupby("category").xirr.median()
    lead = med.idxmax()
    first = at.markdown[0].value
    assert f"{lead} had the highest median 5-year SIP XIRR on day 1: {med[lead]:.1%}" in first


def test_sip_page_order_rolling_chart_before_category_bar_and_no_beat_tile():
    import json
    at = _page()
    names = [[t.get("name") for t in json.loads(c.proto.spec)["data"]] for c in at.get("plotly_chart")]
    roll = next(i for i, n in enumerate(names) if "Category median" in n)
    bar = next(i for i, n in enumerate(names) if "Median SIP XIRR" in n)
    assert roll < bar
    assert not any("beat" in m.label.lower() for m in at.metric)


def test_category_change_updates_insights():
    at = _page()
    other = next(o for o in at.button_group(key=CATEGORY_KEY).options
                 if o not in (at.button_group(key=CATEGORY_KEY).value, "Index Fund"))
    at.button_group(key=CATEGORY_KEY).set_value(other).run()
    assert len(at.exception) == 0
    assert f"{other}: median SIP XIRR" in _text(at)


def test_sip_bar_axis_labels_carry_the_fund_count_only():
    at = _page()
    import json
    for c in at.get("plotly_chart"):
        spec = json.loads(c.proto.spec)
        if any(t.get("name") == "Median SIP XIRR" for t in spec["data"]):
            labels = spec["layout"]["yaxis"]["ticktext"]
            assert labels and all("n=" in s and "beat" not in s for s in labels), labels
    assert not any("Beats index" in c.value for c in at.caption)


def test_empty_category_shows_an_info_line_instead_of_failing(monkeypatch):
    monkeypatch.setattr(sip_view, "category_funds", lambda rows, cat: rows.iloc[:0].assign(display_name=[]))
    at = _page()
    assert any("fund has a full" in i.value for i in at.info), [i.value for i in at.info]


def test_data_notes_explain_xirr_the_sip_convention_and_overstated_medians():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Data notes").run()
    assert len(at.exception) == 0
    text = " ".join([m.value for m in at.markdown] + [h.value for h in at.subheader])
    for phrase in ("SIP returns", "XIRR", "act/365", "next NAV date", "gap", "SIP CAGR", "lump sum",
                   "likely overstated", "not a TRI", "closed or merged", "switched off"):
        assert phrase in text, phrase


def test_overview_table_has_no_beat_index_column():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    df = at.dataframe[0].value
    assert not any("Beat" in c for c in df.columns)
    assert not any("Beat index" in c.value for c in at.caption)


def test_rolling_chart_caption_names_the_line_and_hidden_months_without_a_tag():
    at = _page()
    cap = next(c.value for c in at.caption if c.value.startswith("Line: category median"))
    assert "dashed" not in cap and "fewer than 5 funds are hidden" in cap
    assert OVERSTATED_TAG not in cap


def test_bar_click_state_moves_pills_and_bar_emphasis_under_the_new_order():
    import json
    from theme import CAT_COLORS
    at = _page()
    other = next(o for o in at.button_group(key=CATEGORY_KEY).options if o != at.button_group(key=CATEGORY_KEY).value)
    at.session_state[CATEGORY_KEY] = other  # what state.select_from_chart writes in the bar's on_select callback
    at.run()
    assert len(at.exception) == 0
    assert at.button_group(key=CATEGORY_KEY).value == other
    trace = next(t for c in at.get("plotly_chart") for t in json.loads(c.proto.spec)["data"]
                 if t.get("name") == "Median SIP XIRR")
    colors = dict(zip(trace["y"], trace["marker"]["color"]))
    assert colors[other].upper() == CAT_COLORS[other]
    assert all(c.startswith("rgba(") for k, c in colors.items() if k != other)
    assert f"{other}" in " ".join(m.value for m in at.markdown)


def test_chart_titles_are_page_text_above_the_charts_so_they_wrap():
    """Plotly titles were clipped at phone width and overlapped the modebar: titles live in st.markdown instead."""
    import json
    at = _page()
    key = at.dataframe[0].key  # select the first fund row, as test_sip_journey does: opens the journey chart too
    at.session_state[key] = {"selection": {"rows": [0], "columns": [], "cells": []}}
    at.run()
    assert len(at.exception) == 0
    charts = at.get("plotly_chart")
    assert len(charts) == 3
    for c in charts:
        assert not json.loads(c.proto.spec)["layout"].get("title", {}).get("text"), c.proto.spec[:80]
    md = " ".join(m.value for m in at.markdown)
    assert "XIRR of 5-year SIPs on day 1, by month the SIP ended" in md
    assert "Median 5-year SIP XIRR by category" in md
    assert "5-year SIP of ₹10,000 on day 1" in md


def test_amount_is_shown_in_rupee_grouping_next_to_the_input():
    # st.number_input cannot group digits ("10000"); a caption under it shows the Indian format.
    at = _page()
    at.number_input(key="sip_amt").set_value(25_000).run()
    assert "₹25,000 a month" in [c.value for c in at.caption]


def test_cleaning_log_intro_sits_under_its_own_subheader():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Data notes").run()
    assert len(at.exception) == 0
    assert not at.markdown[0].value.rstrip().endswith(":")
    # Main-area elements in page order: the intro follows the "Cleaning log" subheader and precedes the table.
    kinds = [(e.type, getattr(e, "value", None)) for e in at.main]
    sub = next(i for i, (t, v) in enumerate(kinds) if t == "subheader" and v == "Cleaning log")
    intro = next(i for i, (t, v) in enumerate(kinds) if isinstance(v, str) and v.startswith("Actions applied to the raw NAV"))
    table = next(i for i, (t, _) in enumerate(kinds) if t == "dataframe")
    assert sub < intro < table
