"""Scheme explorer: which scatter point is drawn as selected (pure rule)."""
import explorer_logic as el


def test_the_trace_holding_the_fund_selects_its_point_and_the_others_select_none():
    plan = el.highlight_plan([[11, 12, 13], [21, 22]], 22)
    assert plan == [[], [1]]


def test_no_fund_selects_nothing_anywhere():
    assert el.highlight_plan([[1, 2], [3]], None) == [None, None]


def test_a_fund_outside_every_trace_selects_nothing_anywhere():
    assert el.highlight_plan([[1, 2], [3]], 99) == [None, None]


def test_no_traces_gives_no_plan():
    assert el.highlight_plan([], 5) == []


def test_string_codes_from_a_widget_are_compared_as_numbers():
    assert el.highlight_plan([[7, 8]], "8") == [[1]]
