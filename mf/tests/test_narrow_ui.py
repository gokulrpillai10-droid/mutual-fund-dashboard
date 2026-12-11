"""AppTest: the narrow-width fixes seen at 400px (scroll hint, pinned key columns, readable cleaning log,
the sidebar script). The browser checks of these are in E-108."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
HINT = "Scroll sideways for more columns."
PAGES = ["Overview", "Rolling returns", "Drawdown", "Scheme explorer", "SIP returns"]
NAME_COL = {"Overview": "_index", "Rolling returns": "Fund", "Drawdown": "Fund", "Scheme explorer": "Scheme",
            "SIP returns": "Scheme"}


def _open(page):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, list(at.exception)
    if page == "Scheme explorer":      # the table appears once a fund set is in the filter: default has it
        pass
    return at


@pytest.mark.parametrize("page", PAGES + ["Data notes"])
def test_every_page_with_a_wide_table_has_the_scroll_hint_once_per_table(page):
    at = _open(page)
    hints = [c.value for c in at.caption if c.value == HINT]
    assert len(hints) == len(at.dataframe) >= 1


@pytest.mark.parametrize("page", PAGES)
def test_only_the_name_column_is_pinned_and_without_a_fixed_width(page):
    cfg = json.loads(_open(page).dataframe[0].proto.columns)
    pinned = {k: v for k, v in cfg.items() if v.get("pinned")}
    assert list(pinned) == [NAME_COL[page]]
    assert not pinned[NAME_COL[page]].get("width")


def test_the_cleaning_log_action_column_is_wide_enough_for_its_longest_text():
    at = _open("Data notes")
    cfg = json.loads(at.dataframe[0].proto.columns)
    longest = max(len(str(v)) for v in at.dataframe[0].value["Action"])
    assert cfg["Action"]["width"] >= longest * 6        # at least 6 px per character


@pytest.mark.parametrize("page", ["Overview", "Data notes"])
def test_the_router_adds_the_nav_script_and_the_css_once(page):
    at = _open(page)
    scripts = [e for e in at.get("html") if "stSidebarCollapseButton" in str(e.proto.body)]
    assert len(scripts) == 1
    css = [m.value for m in at.sidebar.markdown if "scroll_hint" in m.value]
    assert len(css) == 1


def test_the_cleaning_log_pins_its_fund_column_without_a_fixed_width():
    cfg = json.loads(_open("Data notes").dataframe[0].proto.columns)
    pinned = {k: v for k, v in cfg.items() if v.get("pinned")}
    assert list(pinned) == ["Fund"] and not pinned["Fund"].get("width")
    assert cfg["Action"]["width"] >= 6 * 10          # Action keeps its own readable width


def test_the_explorer_table_puts_the_figures_right_after_the_name_and_category_last():
    at = _open("Scheme explorer")
    assert list(at.dataframe[0].value.columns) == ["Scheme", "5Y CAGR", "Max DD (5Y)", "Calmar (5Y)", "Category"]
    cfg = json.loads(at.dataframe[0].proto.columns)
    from views.explorer import FIGURE_COL_PX
    assert not cfg.get("Category", {}).get("width")          # Category keeps its natural width (no clipped label)
    for c in ("5Y CAGR", "Max DD (5Y)", "Calmar (5Y)"):
        assert cfg[c]["width"] == FIGURE_COL_PX
    assert FIGURE_COL_PX <= 100
