"""AppTest: tables show human-readable column headers, not raw snake_case names."""
from pathlib import Path

APP = str(Path(__file__).parent.parent / "app.py")


def _page(name: str | None = None):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    if name:
        at.sidebar.radio[0].set_value(name).run()
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    return at


def test_overview_table_headers():
    df = _page().dataframe[0].value
    assert df.index.name == "Category"
    assert list(df.columns) == ["Schemes", "1Y", "3Y CAGR", "5Y CAGR", "Vol (3Y)",
                                "Max DD (5Y)", "Calmar (5Y)"]


def test_explorer_top10_headers():
    df = _page("Scheme explorer").dataframe[0].value
    assert list(df.columns) == ["Scheme", "5Y CAGR", "Max DD (5Y)", "Calmar (5Y)", "Category"]


def test_category_summary_number_formats():
    import pandas as pd
    from formatting import style_category_summary
    df = pd.DataFrame({"Schemes": [5], "1Y": [0.111], "3Y CAGR": [0.222], "5Y CAGR": [0.333], "Vol (3Y)": [0.144],
                       "Max DD (5Y)": [-0.455], "Calmar (5Y)": [1.234],
                       "Text column": ["50% (24–76%, n=10)"]},
                      index=pd.Index(["Flexi Cap"], name="Category"))
    html = style_category_summary(df).to_html()
    for shown in (">11.1%<", ">22.2%<", ">33.3%<", ">14.4%<", ">-45.5%<", ">1.23<", ">50% (24–76%, n=10)<"):
        assert shown in html, shown
    for raw in ("0.111", "0.222", "0.333", "0.144", "-0.455", "1.234", "50.0%"):
        assert raw not in html, raw


def test_top10_number_formats():
    import pandas as pd
    from formatting import style_top10
    df = pd.DataFrame({"Scheme": ["X"], "Category": ["ELSS"], "5Y CAGR": [0.123], "Max DD (5Y)": [-0.456],
                       "Calmar (5Y)": [1.234]})
    html = style_top10(df).to_html()
    for shown in (">12.3%<", ">-45.6%<", ">1.23<"):
        assert shown in html, shown
    for raw in ("0.123", "-0.456", "1.234"):
        assert raw not in html, raw
