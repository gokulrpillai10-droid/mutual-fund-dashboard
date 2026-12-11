"""AppTest smoke test — verifies the Streamlit app starts without exceptions or st.error() calls."""
from pathlib import Path

APP = str(Path(__file__).parent.parent / "app.py")


def test_app_starts_without_exception():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"


def test_app_no_error_elements():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert len(at.error) == 0, f"App rendered st.error() blocks: {[e.value for e in at.error]}"


PAGES = ["Overview", "Rolling returns", "Drawdown", "Scheme explorer", "SIP returns", "Data notes"]


def _at():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(APP, default_timeout=60).run()


def test_router_keeps_page_names_and_order():
    assert _at().sidebar.radio[0].options == PAGES


def test_every_page_renders_without_exception_or_error():
    at = _at()
    for page in PAGES:
        at.sidebar.radio[0].set_value(page).run()
        assert len(at.exception) == 0, (page, list(at.exception))
        assert len(at.error) == 0, (page, [e.value for e in at.error])


def test_sip_page_defaults_to_flexi_cap_on_the_shared_key():
    import sys
    sys.path.insert(0, str(Path(APP).parent))
    from state import CATEGORY_KEY
    at = _at()
    at.sidebar.radio[0].set_value("SIP returns").run()
    assert at.button_group(key=CATEGORY_KEY).value == "Flexi Cap"


def test_shared_category_persists_across_a_page_switch():
    import sys
    sys.path.insert(0, str(Path(APP).parent))
    from state import CATEGORY_KEY
    at = _at()
    at.sidebar.radio[0].set_value("SIP returns").run()
    at.button_group(key=CATEGORY_KEY).set_value("Mid Cap").run()
    at.sidebar.radio[0].set_value("Overview").run()
    assert len(at.exception) == 0
    at.sidebar.radio[0].set_value("SIP returns").run()
    assert len(at.exception) == 0
    assert at.button_group(key=CATEGORY_KEY).value == "Mid Cap"


def test_sip_bar_click_callback_sets_the_shared_category():
    # AppTest cannot click Plotly: write the payload Streamlit stores under the chart key, then run the
    # page's callback body (state.select_from_chart) through a rerun of the real app.
    import sys
    sys.path.insert(0, str(Path(APP).parent))
    from state import CATEGORY_KEY, category_from_click
    at = _at()
    at.sidebar.radio[0].set_value("SIP returns").run()
    payload = {"selection": {"points": [{"x": 0.15, "y": "Small Cap", "customdata": ["Small Cap"]}]}}
    at.session_state[CATEGORY_KEY] = category_from_click(payload, at.session_state[CATEGORY_KEY],
                                                         at.button_group(key=CATEGORY_KEY).options)
    at.run()
    assert at.button_group(key=CATEGORY_KEY).value == "Small Cap"
