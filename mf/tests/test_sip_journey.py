"""SIP journey: dash.db table, pure view helpers, and the page (fund-row click) through AppTest.

Expected values are read straight from dash.db (sip_journey / sip_trailing / dim_scheme), independent of the
app's code path.
"""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from sip_view import rupee_ticks, selected_scheme  # noqa: E402
from state import CATEGORY_KEY  # noqa: E402  (the shared category key; was "sip_cat" before T004)
from theme import CAT_COLORS  # noqa: E402

APP = str(Path(__file__).parent.parent / "app.py")
DB = Path(__file__).parent.parent / "data" / "dash.db"
VALUE, INVESTED = "Value", "Invested"
PROMPT = "Click a fund row"


def _db(sql, params=()):
    with sqlite3.connect(DB) as con:
        return con.execute(sql, params).fetchall()


# --- dash.db ---


def test_dash_db_has_sip_journey_indexed_on_the_app_filter_columns():
    cols = [r[2] for r in _db("PRAGMA index_info('ix_sip_j')")]
    assert _db("SELECT tbl_name FROM sqlite_master WHERE type = 'index' AND name = 'ix_sip_j'") == [("sip_journey",)]
    assert cols == ["sip_day", "horizon_y", "scheme_code"]


def test_dash_db_journey_last_row_matches_sip_trailing():
    bad = _db("""SELECT COUNT(*) FROM sip_trailing t JOIN sip_journey j
                 ON j.scheme_code = t.scheme_code AND j.sip_day = t.sip_day AND j.horizon_y = t.horizon_y
                 AND j.step = t.n_instalments + 1
                 WHERE j.invested_per_1 != t.invested_per_1 OR j.value_per_1 != t.value_per_1
                    OR j.date != t.valuation_date""")[0][0]
    (n_tr,), (n_last,) = _db("SELECT COUNT(*) FROM sip_trailing")[0], _db(
        "SELECT COUNT(*) FROM sip_journey j JOIN sip_trailing t USING (scheme_code, sip_day, horizon_y) "
        "WHERE j.step = t.n_instalments + 1")[0]
    assert bad == 0 and n_last == n_tr


# --- pure helpers ---


def test_selected_scheme_maps_the_selected_row_to_its_scheme_code():
    codes = [101, 202, 303]
    assert selected_scheme([1], codes) == 202
    assert selected_scheme([], codes) is None
    assert selected_scheme(None, codes) is None
    assert selected_scheme([3], codes) is None      # stale index past the end of the table opens nothing


def test_rupee_ticks_are_round_and_labelled_in_indian_grouping():
    vals, text = rupee_ticks(7_43_000)
    assert vals == [0, 2_00_000, 4_00_000, 6_00_000, 8_00_000]
    assert text == ["₹0", "₹2,00,000", "₹4,00,000", "₹6,00,000", "₹8,00,000"]


# --- page ---


def _page():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("SIP returns").run()
    _ok(at)
    return at


def _ok(at):
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"


def _select(at, row):
    key = at.dataframe[0].key
    at.session_state[key] = {"selection": {"rows": [row], "columns": [], "cells": []}}
    at.run()
    _ok(at)


def _journey_chart(at):
    for chart in at.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        names = {t.get("name") for t in spec["data"]}
        if VALUE in names:
            return spec, {t["name"]: t for t in spec["data"]}
    return None, None


def _ranked(cat, day, horizon):
    """(scheme_code, invested, value, xirr) in the table's order (XIRR descending)."""
    return _db("""SELECT s.scheme_code, s.invested_per_1, s.value_per_1, s.xirr FROM sip_trailing s
                  JOIN dim_scheme d USING (scheme_code) WHERE d.category = ? AND s.sip_day = ? AND s.horizon_y = ?
                  ORDER BY s.xirr DESC""", (cat, day, horizon))


def test_no_selection_shows_a_prompt_and_no_journey():
    at = _page()
    assert _journey_chart(at) == (None, None)
    assert any(PROMPT in c.value for c in at.caption)
    assert not [m for m in at.metric if m.label == "Current value"]


def test_selecting_a_row_shows_tiles_and_the_journey_from_the_db():
    at = _page()
    cat = at.button_group(key=CATEGORY_KEY).value
    code, invested, value, rate = _ranked(cat, 1, 5)[1]
    _select(at, 1)
    tiles = {m.label: m.value for m in at.metric}
    assert invested == 60 and tiles["Invested"] == "₹6,00,000"   # 60 instalments of ₹10,000
    from ui import fmt_value
    assert tiles["Current value"] == fmt_value(value * 10_000, "inr")
    assert tiles["Gain %"] == fmt_value(value / invested - 1, "pct")
    assert tiles["XIRR"] == fmt_value(rate, "pct")

    spec, tr = _journey_chart(at)
    rows = _db("SELECT date, invested_per_1, value_per_1 FROM sip_journey WHERE scheme_code = ? AND sip_day = 1 "
               "AND horizon_y = 5 ORDER BY step", (code,))
    assert tr[VALUE]["x"] == [r[0] for r in rows]
    assert tr[VALUE]["y"] == pytest.approx([r[2] * 10_000 for r in rows])
    assert tr[INVESTED]["y"] == pytest.approx([r[1] * 10_000 for r in rows])
    assert tr[VALUE]["line"]["color"].upper() == CAT_COLORS[cat]
    assert tr[INVESTED]["line"]["shape"] == "hv"
    assert "Index Fund median" not in tr  # no benchmark comparison
    assert spec["layout"].get("showlegend") in (None, False)
    texts = [a["text"] for a in spec["layout"]["annotations"]]
    assert {VALUE, INVESTED} <= set(texts) and "Index Fund median" not in texts
    assert all("₹" in c for c in tr[VALUE]["customdata"])  # Indian-formatted hover


def test_amount_scales_the_journey_and_keeps_the_selection():
    at = _page()
    _select(at, 0)
    _, before = _journey_chart(at)
    at.number_input(key="sip_amt").set_value(20_000).run()
    _ok(at)
    _, after = _journey_chart(at)
    assert after[VALUE]["y"] == pytest.approx([v * 2 for v in before[VALUE]["y"]])


@pytest.mark.parametrize("control, value", [(CATEGORY_KEY, None), ("sip_day", 15), ("sip_h", "3Y")])
def test_changing_category_day_or_horizon_resets_the_selection(control, value):
    at = _page()
    _select(at, 0)
    assert _journey_chart(at)[0] is not None
    if value is None:
        value = next(o for o in at.button_group(key=CATEGORY_KEY).options if o != at.button_group(key=CATEGORY_KEY).value)
    at.button_group(key=control).set_value(value).run()
    _ok(at)
    assert _journey_chart(at) == (None, None)
    assert any(PROMPT in c.value for c in at.caption)
