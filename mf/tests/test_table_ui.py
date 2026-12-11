"""Narrow-width table helpers: which columns stay pinned, and the scroll hint."""
import pytest

import table_ui as tu
import ui


def test_pin_plan_pins_only_the_name_column():
    assert tu.pin_plan(["Category", "Fund", "3Y CAGR"], "Fund") == ["Fund"]


def test_pin_plan_without_a_name_column_is_empty():
    assert tu.pin_plan(["A", "B"], "Fund") == []


def test_pinned_config_pins_the_name_without_a_fixed_width_and_leaves_the_other_columns_alone():
    cfg = tu.pinned_config(["Scheme", "Category", "Calmar (5Y)"], "Scheme")
    assert list(cfg) == ["Scheme"]                   # original column order untouched: nothing else configured
    col = cfg["Scheme"]
    assert col["pinned"] is True
    assert col.get("width") is None                  # natural width: a fixed pin would cut long names at desktop


def test_pinned_config_is_empty_without_a_name_column():
    assert tu.pinned_config(["A"], "Fund") == {}


def test_scroll_hint_css_hides_the_hint_by_default_and_shows_it_only_at_narrow_width():
    css = ui.narrow_css()
    base, _, narrow = css.partition("@media")
    assert "display: none" in base and "scroll_hint" in base
    assert f"max-width: {ui.NARROW_MAX_PX}px" in narrow and "display: block" in narrow


def test_narrow_breakpoint_is_streamlits_mobile_breakpoint():
    assert ui.NARROW_MAX_PX == 640


def test_sidebar_script_closes_only_below_the_breakpoint_and_only_once_installed():
    js = ui.sidebar_autoclose_js()
    assert str(ui.NARROW_MAX_PX) in js
    assert "stSidebarCollapseButton" in js and "stRadioOption" in js
    assert js.count("addEventListener") == 1
    assert "window.__mfNavClose" in js       # installed once even though the script reruns with the page


@pytest.mark.parametrize("columns,name", [(["Fund", "3Y CAGR", "5Y CAGR", "Years of history"], "Fund"),
                                          (["Fund", "Max DD 5Y", "Max DD full"], "Fund"),
                                          (["Scheme", "5Y CAGR", "Max DD (5Y)", "Calmar (5Y)", "Category"], "Scheme"),
                                          (["Scheme", "XIRR", "Gain %", "Current value", "Invested"], "Scheme"),
                                          (["Fund", "Rule", "Date", "NAV", "Action"], "Fund")])
def test_cap_rule_the_name_column_is_pinned_with_no_fixed_width_on_every_table(columns, name):
    """Chosen 2026-12-10: no pixel cap (a fixed width cuts long names at desktop; no width fits both 400 and 1440px).
    The plan-type disclosure survives any cut because it is the START marker of the name (see plan_type.MARKER)."""
    cfg = tu.pinned_config(columns, name)
    assert list(cfg) == [name] and cfg[name]["pinned"] is True and cfg[name].get("width") is None
    import plan_type
    assert plan_type.marked(133035, "Kotak Aggressive Hybrid Fund")[:1] == "†"
