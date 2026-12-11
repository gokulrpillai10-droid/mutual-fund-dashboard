"""SIP returns page, driven through AppTest on the real dashboard DB.

Expected funds come straight from dash.db (sip_trailing x dim_scheme), independent of the app code path.
"""
import re
import sqlite3

import pandas as pd
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from state import CATEGORY_KEY  # noqa: E402  (the shared category key; was "sip_cat" before T004)

APP = str(Path(__file__).parent.parent / "app.py")
DB = Path(__file__).parent.parent / "data" / "dash.db"
COLUMNS = ["Scheme", "XIRR", "Gain %", "Current value", "Invested"]  # the per-fund result first (owner, 2026-12-10)


def _expected(category: str, day: int, horizon: int) -> list[str]:
    """Sorted table names: a name repeated within the table gets its scheme code appended; a flagged fund
    (plan type unverified) starts with the dagger marker (spelled out here, not read from the app)."""
    with sqlite3.connect(DB) as con:
        rows = con.execute("""SELECT d.scheme_name, d.scheme_code FROM sip_trailing s JOIN dim_scheme d USING (scheme_code)
                              WHERE d.category = ? AND s.sip_day = ? AND s.horizon_y = ?""",
                           (category, day, horizon)).fetchall()
    names = [n for n, _ in rows]
    flagged = set(pd.read_csv(Path(__file__).parent.parent / "data" / "plan_type_unverified.csv").scheme_code)
    return sorted(("† " if c in flagged else "") + (f"{n} ({c})" if names.count(n) > 1 else n) for n, c in rows)


def _db(sql: str, params=()):
    with sqlite3.connect(DB) as con:
        return con.execute(sql, params).fetchall()


def _page():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("SIP returns").run()
    _ok(at)
    return at


def _ok(at):
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"


def _table(at):
    assert len(at.dataframe) == 1
    return at.dataframe[0].value


def test_page_renders_the_default_fund_table():
    at = _page()
    df = _table(at)
    assert list(df.columns) == COLUMNS
    cat = at.button_group(key=CATEGORY_KEY).value
    assert at.number_input(key="sip_amt").value == 10_000
    assert sorted(df.Scheme) == _expected(cat, 1, 5) and len(df) > 0
    assert df.XIRR.is_monotonic_decreasing
    assert (df.Invested == 10_000 * 60).all()
    captions = " ".join(c.value for c in at.caption)
    assert f"{len(df)} funds" in captions and "excluded" in captions and "gap" in captions


def test_amount_scales_rupee_columns_linearly_and_leaves_xirr_unchanged():
    at = _page()
    before = _table(at).reset_index(drop=True)
    at.number_input(key="sip_amt").set_value(25_000).run()
    _ok(at)
    after = _table(at).reset_index(drop=True)  # same XIRR order; compare by position (scheme names can repeat)
    assert after.Scheme.tolist() == before.Scheme.tolist()
    assert after.Invested.tolist() == pytest.approx((before.Invested * 2.5).tolist())
    assert after["Current value"].tolist() == pytest.approx((before["Current value"] * 2.5).tolist())
    assert after.XIRR.tolist() == before.XIRR.tolist()
    assert after["Gain %"].tolist() == pytest.approx(before["Gain %"].tolist())


def test_day_horizon_and_category_controls_change_the_rows():
    at = _page()
    cat = at.button_group(key=CATEGORY_KEY).value
    base = _table(at).set_index("Scheme").XIRR

    at.button_group(key="sip_day").set_value(15).run()
    _ok(at)
    day15 = _table(at).set_index("Scheme").XIRR
    assert sorted(day15.index) == _expected(cat, 15, 5)
    assert not day15.loc[base.index.intersection(day15.index)].equals(base.loc[base.index.intersection(day15.index)])

    at.button_group(key="sip_h").set_value("3Y").run()
    _ok(at)
    df = _table(at)
    assert sorted(df.Scheme) == _expected(cat, 15, 3)
    assert (df.Invested == 10_000 * 36).all()

    other = next(o for o in at.button_group(key=CATEGORY_KEY).options if o != cat)
    at.button_group(key=CATEGORY_KEY).set_value(other).run()
    _ok(at)
    assert sorted(_table(at).Scheme) == _expected(other, 15, 3)


def test_day_and_horizon_choices_come_from_the_data_and_every_choice_has_rows():
    at = _page()
    days = [str(r[0]) for r in _db("SELECT DISTINCT sip_day FROM sip_trailing ORDER BY 1")]
    horizons = [f"{r[0]}Y" for r in _db("SELECT DISTINCT horizon_y FROM sip_trailing ORDER BY 1")]
    assert at.button_group(key="sip_day").options == days
    assert at.button_group(key="sip_h").options == horizons
    for d in days:
        for h in horizons:
            (n,) = _db("SELECT COUNT(*) FROM sip_trailing WHERE sip_day = ? AND horizon_y = ?", (int(d), int(h[:-1])))[0]
            assert n > 0, (d, h)
    # Defaults: day 1 and 5Y; caption reports the stored instalment count.
    assert at.button_group(key="sip_day").value == 1 and at.button_group(key="sip_h").value == "5Y"
    (n_inst,) = _db("SELECT DISTINCT n_instalments FROM sip_trailing WHERE horizon_y = 5")[0]
    assert f"{n_inst} instalments" in " ".join(c.value for c in at.caption)


def test_scheme_names_are_unique_per_category_so_none_gets_a_code_suffix():
    """T005: the universe keeps one code per fund, so no name repeats and none shows " (code)".
    The suffix for a repeated name is unit-tested on hand-built frames (test_rolling.py)."""
    dup = _db("""SELECT d.category, d.scheme_name FROM sip_trailing s
                 JOIN dim_scheme d USING (scheme_code) WHERE s.sip_day = 1 AND s.horizon_y = 5
                 GROUP BY 1, 2 HAVING COUNT(*) > 1""")
    assert not dup, f"fund listed under two codes: {dup}"
    cats = [r[0] for r in _db("SELECT DISTINCT category FROM dim_scheme ORDER BY 1")]
    for cat in cats:
        at = _page()
        at.button_group(key=CATEGORY_KEY).set_value(cat).run()
        _ok(at)
        shown = _table(at).Scheme.tolist()
        assert len(shown) == len(set(shown)), cat
        assert not any(re.search(r" \(\d+\)$", s) for s in shown), cat
