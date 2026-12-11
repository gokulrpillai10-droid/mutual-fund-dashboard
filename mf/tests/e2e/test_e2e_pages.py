"""Pages at defaults, Overview numbers, category pills on the pages (T010 Check 4). Real dash.db, AppTest."""
import pandas as pd
import pytest

from . import oracle as o
from .helpers import FOOTER, PAGES, App

HEADERS = {"Overview": "Overview: return vs pain by category", "Rolling returns": "Rolling returns",
           "Drawdown": "Drawdown", "Scheme explorer": "Scheme explorer", "SIP returns": "SIP returns",
           "Data notes": None}
CATS = o.cats()


@pytest.fixture(scope="module")
def app():
    return App()


def headers(a):
    return [h.value for h in a.at.header]


def test_the_data_has_the_eight_categories():
    assert CATS == ["Aggressive Hybrid", "Corporate Bond", "ELSS", "Flexi Cap", "Index Fund", "Large Cap", "Mid Cap",
                    "Small Cap"]


@pytest.mark.assertion("E-001", "E-002")
@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_at_defaults_with_header_and_footer(page):
    a = App()
    assert a.at.sidebar.radio[0].options == PAGES
    a.go(page)
    if HEADERS[page]:
        assert HEADERS[page] in headers(a)
    assert a.captions()[-1] == FOOTER


@pytest.mark.assertion("E-003")
@pytest.mark.parametrize("page", ["Rolling returns", "Drawdown", "SIP returns"])
def test_first_load_category_is_flexi_cap(page):
    a = App().go(page)
    assert a.pills() == "Flexi Cap"


@pytest.mark.assertion("E-004")
def test_overview_tiles(app):
    a = app.go("Overview")
    m = a.metrics()
    assert m["Schemes"] == str(len(o.table("dim_scheme")))
    assert m["Latest NAV date"] == o.sql("SELECT MAX(date) AS d FROM drawdown_daily").d[0]
    cs = o.table("category_summary").sort_values("median_5y", ascending=False)
    best = cs.iloc[0]
    assert m[f"Best median 5Y CAGR: {best.category}"] == f"{best.median_5y:.1%}"


@pytest.mark.assertion("E-005", "E-020")
def test_overview_category_table(app):
    a = app.go("Overview")
    shown = a.df()
    cs = o.table("category_summary").sort_values("median_5y", ascending=False).reset_index(drop=True)
    assert shown.index.tolist() == cs.category.tolist()
    cols = {"Schemes": "n_schemes", "1Y": "median_1y", "3Y CAGR": "median_3y", "5Y CAGR": "median_5y",
            "Vol (3Y)": "median_vol_3y", "Max DD (5Y)": "median_max_dd_5y", "Calmar (5Y)": "median_calmar_5y"}
    for shown_col, db_col in cols.items():
        assert o.same_seq(shown[shown_col], cs[db_col]), shown_col
    assert (shown["Max DD (5Y)"] <= 0).all() and (shown["Max DD (5Y)"] >= -1).all()
    assert (shown["Vol (3Y)"] >= 0).all() and (shown["Schemes"] >= 1).all()


@pytest.mark.assertion("E-014")
@pytest.mark.parametrize("cat", CATS)
def test_overview_each_category_selected(cat):
    a = App().shared(cat).run().go("Overview")
    cs = o.table("category_summary").set_index("category")
    text = " ".join(a.texts())
    assert f"{cs.at[cat, 'median_5y']:.1%}" in text
    assert a.df().shape[0] == 8


@pytest.mark.assertion("E-010", "E-020")
@pytest.mark.parametrize("cat", CATS)
def test_rolling_table_per_category(cat):
    a = App().go("Rolling returns").category(cat)
    assert a.pills() == cat
    exp = o.rolling_funds(cat)
    t = a.df()
    assert t["Fund"].tolist() == exp.display.tolist()
    assert o.same_seq(t["3Y CAGR"], exp.cagr_3y) and o.same_seq(t["5Y CAGR"], exp.cagr_5y)
    assert o.same_seq(t["Years of history"], exp.years_of_history.round(2), 5e-3)
    assert len(t) == len(o.summary(cat)) >= 1
    assert (t["Years of history"] > 0).all() and (t["3Y CAGR"].dropna() > -1).all()


@pytest.mark.assertion("E-011")
@pytest.mark.parametrize("cat", CATS)
def test_rolling_sentences(cat):
    a = App().go("Rolling returns").category(cat)
    text = " ".join(a.texts())
    r = o.rolling_3y(cat)
    last = r.iloc[-1]
    month = pd.Timestamp(last.month).strftime("%b %Y")
    assert f"median rolling 3-year CAGR was {last['median']:.1%} in {month}, across {int(last.n_schemes)} funds" in text
    assert "beat" not in text and "Index Fund median" not in text   # E-011: benchmark comparison is hidden


@pytest.mark.assertion("E-012", "E-020")
@pytest.mark.parametrize("cat", CATS)
def test_drawdown_table_per_category(cat):
    a = App().go("Drawdown").category(cat)
    assert a.pills() == cat
    exp = o.drawdown_funds(cat)
    t = a.df()
    assert t["Fund"].tolist() == exp.display.tolist()
    assert o.same_seq(t["Max DD 5Y"], exp.max_dd_5y) and o.same_seq(t["Max DD full"], exp.max_dd_full)
    assert (t["Max DD full"].dropna() <= 0).all() and (t["Max DD full"].dropna() >= -1).all()
    assert (t["Max DD 5Y"].dropna() <= 0).all() and (t["Max DD 5Y"].dropna() >= -1).all()


@pytest.mark.assertion("E-013")
@pytest.mark.parametrize("page", ["Rolling returns", "Drawdown", "SIP returns"])
def test_deselecting_the_category_falls_back_to_a_valid_one(page):
    a = App().go(page).category("Mid Cap")
    a.category(None)
    cat = a.pills()
    assert cat in CATS
    if page == "SIP returns":
        assert cat in o.sip_categories(1, 5)
    else:
        assert cat == "Flexi Cap" and len(a.df()) == len(o.summary("Flexi Cap"))


@pytest.mark.assertion("E-013")
def test_overview_with_no_category_value():
    a = App().shared(None).run().go("Overview")
    assert a.df().shape[0] == 8


@pytest.mark.assertion("E-016")
@pytest.mark.parametrize("page", ["Overview", "Rolling returns", "Drawdown", "SIP returns", "Scheme explorer"])
def test_unknown_stored_category_falls_back(page):
    a = App().go("Overview").shared("No such category").run().go(page)
    if page in ("Rolling returns", "Drawdown", "SIP returns"):
        assert a.pills() in CATS
    if page == "Scheme explorer":
        assert a.pills("explorer_categories") in ([], ["Flexi Cap"])


@pytest.mark.assertion("E-067")
def test_data_notes_page():
    a = App().go("Data notes")
    log = a.df()
    assert len(log) == len(o.table("cleaning_log"))
    text = " ".join(a.texts())
    for rule in ("R1", "R2", "R3"):
        assert rule in text, rule
