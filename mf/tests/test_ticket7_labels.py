"""AppTest: Data notes cleaning table and Scheme explorer hover show human-readable labels."""
import json
from pathlib import Path

APP = str(Path(__file__).parent.parent / "app.py")


def _page(name: str):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(name).run()
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    return at


def test_cleaning_log_headers_and_fund_names():
    df = _page("Data notes").dataframe[0].value
    assert list(df.columns) == ["Fund", "Rule", "Date", "NAV", "Action"]
    assert len(df) > 0
    # Fund names, not bare numeric scheme codes
    assert not df["Fund"].astype(str).str.fullmatch(r"\d+").any()


def test_explorer_hover_uses_readable_labels():
    at = _page("Scheme explorer")
    spec = json.loads(at.get("plotly_chart")[0].proto.spec)
    templates = [t["hovertemplate"] for t in spec["data"]]
    assert templates
    for tpl in templates:
        for shown in ("Calmar (5Y) %{customdata[1]:.2f}", "Max DD (5Y) %{customdata[2]:.1%}",
                      "Years of history %{customdata[3]:.1f}"):
            assert shown in tpl, (shown, tpl)
        for raw in ("calmar_5y", "max_dd_5y", "years_of_history"):
            assert raw not in tpl, (raw, tpl)
