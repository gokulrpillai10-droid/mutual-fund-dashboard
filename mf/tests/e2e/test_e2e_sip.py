"""SIP returns page: all 96 day x horizon x category combinations, amount, row selection, journey (T010 Check 4)."""
import re

import pytest

from . import oracle as o
from .helpers import SIP_AMT, SIP_DAY, SIP_H, App

DAYS = sorted(o.table("sip_trailing").sip_day.unique().tolist())
HORIZONS = sorted(o.table("sip_trailing").horizon_y.unique().tolist())
CATS = o.cats()
COMBOS = [(d, h, c) for d in DAYS for h in HORIZONS for c in CATS]
ROLL_EMPTY = "No end month has at least 5"


@pytest.fixture(scope="module")
def sip():
    return App().go("SIP returns")


def drive(a, day, horizon, cat):
    at = a.at
    at.button_group(key=SIP_DAY).set_value(day)
    at.button_group(key=SIP_H).set_value(f"{horizon}Y")
    a.run()
    if cat in a.at.button_group(key="category").options:
        a.category(cat)
    return a


def test_there_are_96_combinations():
    assert len(COMBOS) == 96 and DAYS == [1, 5, 10, 15, 20, 25] and HORIZONS == [3, 5]


@pytest.mark.assertion("E-030", "E-031", "E-032", "E-033", "E-020")
@pytest.mark.parametrize("day,horizon,cat", COMBOS)
def test_combination(sip, day, horizon, cat):
    a = drive(sip, day, horizon, cat)
    offered = o.sip_categories(day, horizon)
    assert list(a.at.button_group(key="category").options) == [c for c in CATS if c in offered]   # E-033
    if cat not in offered:
        assert a.pills() in offered
        return
    assert a.pills() == cat
    amount = 10_000
    assert a.at.number_input(key=SIP_AMT).value == amount
    exp = o.sip_rows(cat, day, horizon)
    t = a.df()
    # E-030: rows, order, values
    assert t["Scheme"].tolist() == exp.display.tolist()
    assert o.same_seq(t["Invested"], exp.n_instalments * amount, 1e-6)
    assert o.same_seq(t["Current value"], exp.value_per_1 * amount, 1e-6)
    assert o.same_seq(t["Gain %"], exp.value_per_1 / exp.invested_per_1 - 1)
    assert o.same_seq(t["XIRR"], exp.xirr)
    assert (t["Invested"] > 0).all() and (t["Current value"] >= 0).all() and (t["Gain %"] > -1).all()
    assert (t["XIRR"].dropna() > -1).all() and len(t) >= 1
    n_cat = len(o.summary(cat))
    assert f"{len(t)} funds with a full {horizon}-year SIP history; {n_cat - len(t)} excluded" in " ".join(a.captions())
    # E-031: rolling chart
    roll = o.sip_rolling(cat, day, horizon)
    tr = a.traces("sip_roll")
    if roll.empty:
        assert any(ROLL_EMPTY in i for i in a.infos()) and not tr
    else:
        assert not any(ROLL_EMPTY in i for i in a.infos())
        med = [x for x in tr if x["name"] == "Category median"][0]
        assert o.same_seq(med["y"], roll["median"]) and med["x"] == roll.end_month.tolist()
        assert not any("Index Fund" in x["name"] for x in tr)   # no dashed index line (benchmark hidden)
    # E-032: sentences
    text = " ".join(a.texts())
    x = exp.xirr.dropna()
    assert f"median SIP XIRR {x.median():.1%} across {len(x)} fund" in text
    assert "end months" not in text and "beat" not in text


@pytest.mark.assertion("E-034")
@pytest.mark.parametrize("amount", [500, 10_000, 25_000, 100_000])
def test_amount_values_scale_and_caption(amount):
    a = App().go("SIP returns")
    a.at.number_input(key=SIP_AMT).set_value(amount)
    a.run()
    assert a.at.number_input(key=SIP_AMT).value == amount
    assert f"{o.inr(amount)} a month" in a.captions()
    exp = o.sip_rows("Flexi Cap", 1, 5)
    assert o.same_seq(a.df()["Invested"], exp.n_instalments * amount, 1e-6)
    assert o.same_seq(a.df()["Current value"], exp.value_per_1 * amount, 1e-6)


@pytest.mark.assertion("E-035")
@pytest.mark.parametrize("bad", [0, 499, 100_001, -5, None])
def test_invalid_amount_is_contained(bad):
    a = App().go("SIP returns")
    a.at.number_input(key=SIP_AMT).set_value(bad)
    a.run()
    v = a.at.number_input(key=SIP_AMT).value
    assert 500 <= v <= 100_000
    exp = o.sip_rows("Flexi Cap", 1, 5)
    assert o.same_seq(a.df()["Invested"], exp.n_instalments * v, 1e-6)
    assert f"{o.inr(v)} a month" in a.captions()


@pytest.mark.assertion("E-036")
def test_ratios_do_not_depend_on_the_amount():
    a = App().go("SIP returns")
    a.at.number_input(key=SIP_AMT).set_value(500)
    a.run()
    lo = a.df().copy()
    a.at.number_input(key=SIP_AMT).set_value(100_000)
    a.run()
    hi = a.df()
    assert lo["Scheme"].tolist() == hi["Scheme"].tolist()
    assert o.same_seq(lo["XIRR"], hi["XIRR"]) and o.same_seq(lo["Gain %"], hi["Gain %"])


def tiles(a):
    return a.metrics()


@pytest.mark.assertion("E-037")
def test_row_selection_none_one_last_out_of_range_two():
    a = App().go("SIP returns")
    amount = 10_000
    exp = o.sip_rows("Flexi Cap", 1, 5)
    # none
    assert "Click a fund row in the table to see how its SIP built up." in a.captions()
    assert "Invested" not in a.metrics() and "sip_journey" not in a.chart_keys()
    for pos in (0, len(exp) - 1):
        a.select_rows([pos])
        r = exp.iloc[pos]
        m = a.metrics()
        assert m == {"Invested": o.inr(r.n_instalments * amount), "Current value": o.inr(r.value_per_1 * amount),
                     "Gain %": f"{r.value_per_1 / r.invested_per_1 - 1:.1%}", "XIRR": f"{r.xirr:.1%}"}
        tr = {t["name"]: t for t in a.traces("sip_journey")}
        j = o.journey(int(r.scheme_code), 1, 5)
        assert o.same_seq(tr["Value"]["y"], j.value_per_1 * amount, 1e-6)
        assert o.same_seq(tr["Invested"]["y"], j.invested_per_1 * amount, 1e-6)
        assert tr["Value"]["x"] == j.date.tolist()
        assert o.same(tr["Value"]["y"][-1], r.value_per_1 * amount, 1e-6)
    a.select_rows([len(exp) + 50])
    assert "Invested" not in a.metrics() and "sip_journey" not in a.chart_keys()
    a.select_rows([1, 2])
    assert a.metrics()["XIRR"] == f"{exp.iloc[1].xirr:.1%}"
    a.select_rows([])
    assert "sip_journey" not in a.chart_keys()


@pytest.mark.assertion("E-038")
def test_selection_clears_when_category_day_or_horizon_changes():
    a = App().go("SIP returns")
    for change in (lambda: a.category("Mid Cap"), lambda: a.at.button_group(key=SIP_DAY).set_value(5),
                   lambda: a.at.button_group(key=SIP_H).set_value("3Y")):
        a.select_rows([0])
        assert "Invested" in a.metrics()
        change()
        a.run()
        assert "Invested" not in a.metrics() and "sip_journey" not in a.chart_keys()


@pytest.mark.assertion("E-031", "E-033")
def test_sip_empty_states_are_unreachable_on_this_data_or_shown_when_reached():
    """Every category has funds and at least one end month with >= 5 funds in all 96 combinations today, so the SIP
    page's empty states cannot be reached from the UI; this test fails (and the matrix then covers the empty
    branches) the day that stops being true."""
    unreachable = all(c in o.sip_categories(d, h) and not o.sip_rolling(c, d, h).empty for d, h, c in COMBOS)
    assert unreachable, "a combination now has an empty state: test_combination asserts it"
