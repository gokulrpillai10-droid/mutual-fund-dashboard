"""AppTest: the sidebar holds only the page nav radio on every page; page controls live in the page.
In-page label checks (no duplicate labels) are in each page's test file (test_rolling.py, test_drawdown.py)."""
from pathlib import Path

import pytest

APP = str(Path(__file__).parent.parent / "app.py")
PAGES = ["Overview", "Rolling returns", "Drawdown", "Scheme explorer", "SIP returns", "Data notes"]
WIDGET_KINDS = ("selectbox", "multiselect", "slider", "select_slider", "number_input", "text_input", "checkbox",
                "toggle", "button", "button_group", "date_input", "radio")


def _page(name: str):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(name).run()
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    return at


@pytest.mark.parametrize("page", PAGES)
def test_only_the_nav_radio_in_the_sidebar(page):
    at = _page(page)
    widgets = [(kind, w.label) for kind in WIDGET_KINDS for w in at.sidebar.get(kind)]
    assert widgets == [("radio", "Page")], widgets
