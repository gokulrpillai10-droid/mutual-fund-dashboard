"""SIP page: "How SIP outcomes varied" (rolling SIPs by end month) on the real dashboard DB.

Expected series come straight from dash.db (sip_rolling_category), independent of the app code path.
"""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

from formatting import hex_to_rgba  # noqa: E402
from state import CATEGORY_KEY  # noqa: E402  (the shared category key; was "sip_cat" before T004)
from theme import CAT_COLORS  # noqa: E402

APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"
MEDIAN, BAND, INDEX = "Category median", "Middle 50% of funds", "Index Fund median"
MIN_FUNDS = 5


def _series(category, day, horizon):
    """{end_month: (median, p25, p75, n)} for months with at least MIN_FUNDS funds."""
    with sqlite3.connect(DB) as con:
        rows = con.execute("""SELECT end_month, median, p25, p75, n_schemes FROM sip_rolling_category
                              WHERE category = ? AND sip_day = ? AND horizon_y = ? AND n_schemes >= ?
                              ORDER BY end_month""", (category, day, horizon, MIN_FUNDS)).fetchall()
    return {r[0]: r[1:] for r in rows}


def _page():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("SIP returns").run()
    _ok(at)
    return at


def _ok(at):
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"


def _chart(at):
    for chart in at.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        traces = {t.get("name"): t for t in spec["data"]}
        if MEDIAN in traces:
            return chart, spec, traces
    raise AssertionError("rolling SIP chart not found on SIP returns")


def _check(at, cat, day, horizon):
    _, spec, tr = _chart(at)
    exp = _series(cat, day, horizon)
    assert tr[MEDIAN]["x"] == list(exp)
    assert tr[MEDIAN]["y"] == pytest.approx([v[0] for v in exp.values()])
    assert [c for c in tr[MEDIAN]["customdata"]] == [v[3] for v in exp.values()]  # n in hover
    band = tr[BAND]
    assert band["fill"] == "tonexty" and band["fillcolor"] == hex_to_rgba(CAT_COLORS[cat], 0.18)
    assert band["x"] == list(exp) and band["y"] == pytest.approx([v[1] for v in exp.values()])
    upper = spec["data"][spec["data"].index(band) - 1]
    assert upper["y"] == pytest.approx([v[2] for v in exp.values()])
    assert tr[MEDIAN]["line"]["color"].upper() == CAT_COLORS[cat]
    return spec, tr


def test_default_chart_has_band_and_median_only_with_sparse_months_hidden():
    at = _page()
    cat = at.button_group(key=CATEGORY_KEY).value
    assert cat != "Index Fund"
    spec, tr = _check(at, cat, 1, 5)
    assert INDEX not in tr   # no benchmark comparison
    with sqlite3.connect(DB) as con:
        (sparse,) = con.execute("""SELECT COUNT(*) FROM sip_rolling_category WHERE category = ? AND sip_day = 1
                                   AND horizon_y = 5 AND n_schemes < ?""", (cat, MIN_FUNDS)).fetchone()
    assert sparse > 0, "fixture assumption: some months have fewer than 5 funds"
    # Direct labels at the line ends (the template shows no legend), no Streamlit theme override.
    labels = [a["text"] for a in spec["layout"]["annotations"]]
    assert sorted(labels) == sorted(["Median", "Middle 50% of funds"])  # title names the category
    assert spec["layout"]["template"]["layout"]["paper_bgcolor"] == "#FAF9F6"
    assert spec["layout"]["yaxis"]["automargin"] is True
    chart, _, _ = _chart(at)
    assert chart.proto.theme in ("", None)


def test_index_fund_selected_draws_the_same_two_lines_as_any_category():
    at = _page()
    at.button_group(key=CATEGORY_KEY).set_value("Index Fund").run()
    _ok(at)
    spec, tr = _check(at, "Index Fund", 1, 5)
    assert INDEX not in tr
    assert sorted(a["text"] for a in spec["layout"]["annotations"]) == ["Median", "Middle 50% of funds"]


def test_chart_follows_category_day_and_horizon():
    at = _page()
    at.button_group(key="sip_day").set_value(15).run()
    at.button_group(key="sip_h").set_value("3Y").run()
    cat = next(o for o in at.button_group(key=CATEGORY_KEY).options if o not in (at.button_group(key=CATEGORY_KEY).value,
                                                                              "Index Fund"))
    at.button_group(key=CATEGORY_KEY).set_value(cat).run()
    _ok(at)
    _, tr = _check(at, cat, 15, 3)
    assert INDEX not in tr


def test_dash_db_indexes_sip_rolling_category_on_the_app_filter_columns():
    with sqlite3.connect(DB) as con:
        row = con.execute("SELECT tbl_name FROM sqlite_master WHERE type = 'index' AND name = 'ix_sip_rc'").fetchone()
        cols = [r[2] for r in con.execute("PRAGMA index_info('ix_sip_rc')")]
    assert row == ("sip_rolling_category",)
    assert cols == ["sip_day", "horizon_y", "category", "end_month"]


def test_x_axis_ends_just_after_the_last_month_shown():
    # Browser QA: the direct labels made Plotly autorange the x-axis on to 2028, leaving an empty stretch.
    import pandas as pd
    _, spec, tr = _chart(_page())
    last = max(max(t["x"]) for t in tr.values())
    lo, hi = spec["layout"]["xaxis"]["range"]
    assert pd.Timestamp(last) <= pd.Timestamp(hi) <= pd.Timestamp(last) + pd.Timedelta(days=62)
    assert pd.Timestamp(lo) <= pd.Timestamp(min(min(t["x"]) for t in tr.values()))


PX_PER_CHAR = 7.5  # generous width of a 12px Inter character


@pytest.mark.parametrize("cat", ["Aggressive Hybrid", "Index Fund"])  # longest category name; index-only case
def test_direct_labels_fit_in_the_right_margin(cat):
    # Browser QA: "Aggressive Hybrid median" was clipped by the 150px right margin.
    at = _page()
    at.button_group(key=CATEGORY_KEY).set_value(cat).run()
    _ok(at)
    _, spec, _ = _chart(at)
    margin = spec["layout"]["margin"]["r"]
    for a in spec["layout"]["annotations"]:
        assert a["xanchor"] == "left"
        assert a.get("xshift", 0) + len(a["text"]) * PX_PER_CHAR <= margin, a["text"]


