"""Scheme explorer: category pills, minimum-years slider, empty states, scatter, top-10 table, detail (T010 Check 4)."""
import re

import pytest

from . import oracle as o
from .helpers import EXPLORER_FUND, EXPLORER_PILLS, EXPLORER_YEARS, App

CATS = o.cats()
PROMPT = "Click a fund to see its detail."
NO_CATEGORY = "Pick at least one category."
NO_FUNDS = "No fund in these categories has that much history."
STEPS = [x / 2 for x in range(0, 25)]   # the slider's 0.0 .. 12.0 in 0.5 steps


def open_explorer(cat="Flexi Cap"):
    a = App()
    if cat != "Flexi Cap":
        a.go("Rolling returns").category(cat)
    return a.go("Scheme explorer")


def pick(a, cats, years=None):
    a.at.button_group(key=EXPLORER_PILLS).set_value(list(cats))
    if years is not None:
        a.at.slider(key=EXPLORER_YEARS).set_value(years)
    return a.run()


def check_state(a, cats, years):
    """Page agrees with SQL for the filters held by the widgets (E-050, E-052, E-053, E-054)."""
    funds = o.explorer_funds(cats, years)
    text = " ".join(a.texts())
    if not cats:
        assert NO_CATEGORY in a.infos() and not a.at.dataframe and not a.chart_keys()
        return funds
    if funds.empty:
        assert NO_FUNDS in a.infos() and not a.at.dataframe
        return funds
    assert NO_FUNDS not in a.infos()
    assert re.search(rf"\b{len(funds)} funds? in ", text), text[:200]
    top = o.top_calmar(funds)
    t = a.df()
    assert t["Scheme"].tolist() == top.display.tolist()
    assert t["Category"].tolist() == top.category.tolist() and set(t["Category"]) <= set(cats)
    assert o.same_seq(t["5Y CAGR"], top.cagr_5y) and o.same_seq(t["Max DD (5Y)"], top.max_dd_5y)
    assert o.same_seq(t["Calmar (5Y)"], top.calmar_5y)
    assert t["Calmar (5Y)"].is_monotonic_decreasing and len(t) <= 10
    pts = funds.dropna(subset=["cagr_5y", "vol_3y"])
    key = [k for k in a.chart_keys() if k.startswith("explorer_scatter")][0]
    xs = sorted((round(x, 9), round(y, 9)) for tr in a.traces(key) for x, y in zip(tr["x"], tr["y"]))
    assert xs == sorted((round(x, 9), round(y, 9)) for x, y in zip(pts.vol_3y, pts.cagr_5y))
    return funds


@pytest.mark.assertion("E-015", "E-020")
@pytest.mark.parametrize("cat", CATS)
def test_pills_are_seeded_from_the_shared_category(cat):
    a = open_explorer(cat)
    assert a.pills(EXPLORER_PILLS) == [cat]
    assert a.at.slider(key=EXPLORER_YEARS).value == 5.0
    check_state(a, [cat], 5.0)


@pytest.mark.assertion("E-050", "E-054", "E-020")
@pytest.mark.parametrize("years", [0.0, 5.0, 12.0])
@pytest.mark.parametrize("cats", [CATS, ["Flexi Cap"], ["Corporate Bond", "Index Fund"]] + [[c] for c in CATS])
def test_slider_values_with_category_sets(cats, years):
    a = open_explorer()
    pick(a, cats, years)
    assert a.at.slider(key=EXPLORER_YEARS).value == years
    check_state(a, cats, years)


@pytest.mark.assertion("E-051")
@pytest.mark.parametrize("bad", [-1.0, 13.0, 99.0])
def test_slider_out_of_range_stays_inside_the_range(bad):
    a = open_explorer()
    a.at.slider(key=EXPLORER_YEARS).set_value(bad)
    a.run()
    v = a.at.slider(key=EXPLORER_YEARS).value
    assert 0.0 <= v <= 12.0
    check_state(a, ["Flexi Cap"], v)


@pytest.mark.assertion("E-052")
def test_pills_none_one_several_all():
    a = open_explorer()
    for cats in ([], ["Mid Cap"], ["ELSS", "Large Cap", "Small Cap"], CATS, []):
        pick(a, cats)
        check_state(a, cats, 5.0)


@pytest.mark.assertion("E-053")
def test_empty_state_appears_exactly_when_sql_finds_no_fund():
    a = open_explorer()
    empty_seen = 0
    for cat in CATS:
        for years in STEPS:
            pick(a, [cat], years)
            funds = check_state(a, [cat], years)
            empty_seen += funds.empty
    # No combination is empty today: the slider stops at 12 years and every category has older funds. If data
    # changes and one becomes empty, check_state already asserted the empty-state message for it.
    assert empty_seen == 0


@pytest.mark.assertion("E-055", "E-056")
@pytest.mark.parametrize("cats,pos", [(["Flexi Cap"], 0), (["Flexi Cap"], 9), (CATS, 3), (["Corporate Bond"], 0)])
def test_detail_panel_from_a_table_row(cats, pos):
    a = open_explorer()
    pick(a, cats)
    assert PROMPT in a.infos()
    top = o.top_calmar(o.explorer_funds(cats, 5.0))
    a.select_rows([pos])
    f = top.iloc[pos]
    assert PROMPT not in a.infos()
    assert a.metrics() == {"5Y CAGR": f"{f.cagr_5y:.1%}", "Volatility (3Y)": f"{f.vol_3y:.1%}",
                           "Max DD (5Y)": f"{f.max_dd_5y:.1%}", "Calmar (5Y)": f"{f.calmar_5y:.2f}"}
    assert f.hover in " ".join(a.texts())
    line = a.traces("explorer_dd_chart")[0]
    s = o.fund_drawdown(int(f.scheme_code))
    assert line["x"] == s.date.tolist() and o.same_seq(line["y"], s.drawdown)
    a.select_rows([])
    assert PROMPT in a.infos() or a.metrics() == {}


@pytest.mark.assertion("E-055")
def test_detail_for_a_fund_outside_the_filter_or_no_pick_shows_the_prompt():
    a = open_explorer()
    s = o.summary()
    outside = int(s[s.category != "Flexi Cap"].scheme_code.iloc[0])
    a.at.session_state[EXPLORER_FUND] = outside
    a.run()
    assert PROMPT in a.infos() and a.metrics() == {}
    inside = o.explorer_funds(["Flexi Cap"], 5.0)
    f = inside.iloc[4]
    a.at.session_state[EXPLORER_FUND] = int(f.scheme_code)      # what a scatter click writes
    a.run()
    assert a.metrics()["Calmar (5Y)"] == f"{f.calmar_5y:.2f}"
    a.at.session_state[EXPLORER_FUND] = None
    a.run()
    assert PROMPT in a.infos()


# --- E-111a: the scatter highlight follows the fund in the detail panel ---------------------------------------

def selected_marker(a):
    """Scheme codes of the points the scatter figure draws as selected (trace `selectedpoints` -> customdata[0]),
    or None when the figure carries no selection at all."""
    spec = a.chart("explorer_scatter")
    chosen, any_selection = [], False
    for t in spec["data"]:
        sp = t.get("selectedpoints")
        if sp is None:
            continue
        any_selection = True
        chosen += [int(t["customdata"][i][0]) for i in sp]
    return chosen if any_selection else None


def panel_fund(a, top, pos):
    """Assert the detail panel shows top.iloc[pos] (tiles from SQL) and return its code."""
    f = top.iloc[pos]
    assert a.metrics()["Calmar (5Y)"] == f"{f.calmar_5y:.2f}"
    return int(f.scheme_code)


@pytest.mark.assertion("E-111a")
def test_e111a_highlight_follows_dot_click_table_pick_and_pick_after_a_click():
    a = open_explorer()
    pick(a, ["Flexi Cap"])
    assert selected_marker(a) is None                       # nothing picked: no point selected
    top = o.top_calmar(o.explorer_funds(["Flexi Cap"], 5.0))
    scatter = o.explorer_funds(["Flexi Cap"], 5.0)
    dot = scatter[~scatter.scheme_code.isin(top.scheme_code.head(3))].iloc[0]
    a.at.session_state[EXPLORER_FUND] = int(dot.scheme_code)    # what a dot click writes
    a.run()
    assert a.metrics()["Calmar (5Y)"] == f"{dot.calmar_5y:.2f}"
    assert selected_marker(a) == [int(dot.scheme_code)]
    a.select_rows([1])                                      # a table pick after the dot click
    assert panel_fund(a, top, 1) == int(top.iloc[1].scheme_code)
    assert selected_marker(a) == [int(top.iloc[1].scheme_code)]
    a.select_rows([2])                                      # and another one
    assert selected_marker(a) == [panel_fund(a, top, 2)]
    a.select_rows([])                                       # the row is unticked: no fund, no selected point
    assert PROMPT in a.infos() and selected_marker(a) is None


def test_e111a_a_fund_outside_the_filter_selects_no_point():
    a = open_explorer()
    s = o.summary()
    a.at.session_state[EXPLORER_FUND] = int(s[s.category != "Flexi Cap"].scheme_code.iloc[0])
    a.run()
    assert PROMPT in a.infos() and selected_marker(a) is None


def test_e111a_every_trace_agrees_the_selected_dot_is_the_only_one():
    a = open_explorer()
    pick(a, ["Flexi Cap", "Large Cap"])
    f = o.explorer_funds(["Flexi Cap", "Large Cap"], 5.0).iloc[3]
    a.at.session_state[EXPLORER_FUND] = int(f.scheme_code)
    a.run()
    assert selected_marker(a) == [int(f.scheme_code)]
