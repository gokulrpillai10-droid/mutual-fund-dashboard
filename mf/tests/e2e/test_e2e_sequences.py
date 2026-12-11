"""State changes in sequence, cross-page agreement and random walks (T010 Check 4)."""
import random

import pytest

from . import oracle as o
from .helpers import EXPLORER_PILLS, EXPLORER_YEARS, PAGES, SIP_AMT, SIP_DAY, SIP_H, App

CATS = o.cats()


def table_names(a):
    return a.df().iloc[:, 0].tolist()


@pytest.mark.assertion("E-060")
def test_shared_category_carries_across_all_pages():
    a = App().go("Rolling returns").category("Mid Cap")
    assert table_names(a) == o.rolling_funds("Mid Cap").display.tolist()
    a.go("Drawdown")
    assert a.pills() == "Mid Cap" and table_names(a) == o.drawdown_funds("Mid Cap").display.tolist()
    a.go("SIP returns")
    assert a.pills() == "Mid Cap" and table_names(a) == o.sip_rows("Mid Cap", 1, 5).display.tolist()
    a.go("Overview")
    cs = o.table("category_summary").set_index("category")
    assert f"{cs.at['Mid Cap', 'median_5y']:.1%}" in " ".join(a.texts())
    a.go("Scheme explorer")
    assert a.pills(EXPLORER_PILLS) == ["Mid Cap"]
    assert table_names(a) == o.top_calmar(o.explorer_funds(["Mid Cap"], 5.0)).display.tolist()
    a.go("Rolling returns")
    assert a.pills() == "Mid Cap" and table_names(a) == o.rolling_funds("Mid Cap").display.tolist()
    a.go("Data notes")
    a.go("Drawdown")
    assert a.pills() == "Mid Cap"


@pytest.mark.assertion("E-061")
def test_explorer_keeps_its_own_choices_and_never_writes_the_shared_category():
    a = App().go("Rolling returns").category("Mid Cap").go("Scheme explorer")
    a.at.button_group(key=EXPLORER_PILLS).set_value(["Large Cap", "Small Cap"])
    a.at.slider(key=EXPLORER_YEARS).set_value(8.0)
    a.run()
    a.go("Overview").go("SIP returns")
    assert a.pills() == "Mid Cap"
    a.go("Scheme explorer")
    assert a.pills(EXPLORER_PILLS) == ["Large Cap", "Small Cap"]
    assert a.at.slider(key=EXPLORER_YEARS).value == 8.0
    funds = o.explorer_funds(["Large Cap", "Small Cap"], 8.0)
    assert table_names(a) == o.top_calmar(funds).display.tolist()
    a.go("Drawdown")
    assert a.pills() == "Mid Cap"


@pytest.mark.assertion("E-062")
def test_sip_controls_reset_to_defaults_across_page_switches():
    """Spec did not require persistence of amount/day/horizon; the shared category does persist."""
    days = sorted(o.table("sip_trailing").sip_day.unique())
    horizons = sorted(o.table("sip_trailing").horizon_y.unique())
    d_day = 1 if 1 in days else days[0]
    d_h = 5 if 5 in horizons else horizons[0]
    a = App().go("SIP returns")
    a.at.number_input(key=SIP_AMT).set_value(25_000)
    a.at.button_group(key=SIP_DAY).set_value(10)
    a.at.button_group(key=SIP_H).set_value("3Y")
    a.run()
    a.category("Mid Cap")
    a.go("Overview").go("Rolling returns").go("SIP returns")
    held = {"amount": a.at.number_input(key=SIP_AMT).value, "day": a.at.button_group(key=SIP_DAY).value,
            "horizon": a.at.button_group(key=SIP_H).value, "category": a.pills()}
    assert held == {"amount": 10_000, "day": d_day, "horizon": f"{d_h}Y", "category": "Mid Cap"}
    exp = o.sip_rows("Mid Cap", d_day, d_h)
    assert table_names(a) == exp.display.tolist()
    assert o.same_seq(a.df()["Invested"], exp.n_instalments * 10_000, 1e-6)


@pytest.mark.assertion("E-063", "E-064", "E-065", "E-066")
@pytest.mark.parametrize("cat", CATS)
def test_cross_page_agreement(cat):
    a = App().go("Overview")
    ov = a.df().loc[cat]
    latest = a.metrics()["Latest NAV date"]
    total = int(a.metrics()["Schemes"])
    a.go("Rolling returns").category(cat)
    roll = a.df().set_index("Fund")
    a.go("Drawdown")
    dd = a.df().set_index("Fund")
    a.go("Scheme explorer")
    a.at.slider(key=EXPLORER_YEARS).set_value(0.0)
    a.run()
    ex_all = a.df()
    a.go("SIP returns")
    sip = a.df()
    n = len(o.summary(cat))
    # E-063: fund counts
    assert len(roll) == len(dd) == n
    assert len(sip) <= n and total == len(o.table("dim_scheme")) == sum(len(o.summary(c)) for c in CATS)
    # E-064: the same fund shows the same numbers on different pages (Explorer shows its top 10 only)
    for name, r in ex_all.set_index("Scheme").iterrows():
        assert o.same(r["5Y CAGR"], roll.at[name, "5Y CAGR"]) and o.same(r["Max DD (5Y)"], dd.at[name, "Max DD 5Y"])
    # E-065: category medians equal the medians of the funds' own displayed numbers (5+ years of history)
    old = roll["Years of history"] >= o.MIN_HISTORY_Y
    assert o.same(ov["3Y CAGR"], roll.loc[old, "3Y CAGR"].median(), 6e-7)
    assert o.same(ov["5Y CAGR"], roll.loc[old, "5Y CAGR"].median(), 6e-7)
    assert o.same(ov["Max DD (5Y)"], dd.loc[roll.index[old], "Max DD 5Y"].median(), 6e-7)
    assert int(ov["Schemes"]) == int(old.sum())
    # E-066: SIP valuation date
    m = [c for c in a.captions() if "valued at the NAV of" in c][0]
    val = m.split("NAV of ")[1].rstrip(".")
    t = o.table("sip_trailing")
    d = o.table("dim_scheme")[["scheme_code", "category"]]
    t = t.merge(d, on="scheme_code")
    assert val == t[(t.category == cat) & (t.sip_day == 1) & (t.horizon_y == 5)].valuation_date.max()
    assert val <= latest


@pytest.mark.assertion("E-068", "E-020")
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_walks_never_raise(seed):
    rnd = random.Random(seed)
    a = App()
    for step in range(40):
        page = a.page
        action = rnd.choice(["page", "page", "category", "rows", "sip", "explorer"])
        if action == "page":
            a.go(rnd.choice(PAGES))
        elif action == "category" and page in ("Rolling returns", "Drawdown", "SIP returns"):
            a.category(rnd.choice(CATS + [None]))
        elif action == "category" and page == "Overview":
            a.shared(rnd.choice(CATS + [None, "No such category"])).run()
        elif action == "rows" and len(a.at.dataframe) and a.table_key():
            n = len(a.df())
            a.select_rows(rnd.sample(range(n + 3), k=rnd.randint(0, min(n + 3, 8))))
        elif action == "sip" and page == "SIP returns":
            which = rnd.choice(["amt", "day", "h"])
            if which == "amt":
                a.at.number_input(key=SIP_AMT).set_value(rnd.choice([0, 499, 500, 777, 25_000, 100_000, 100_001, None]))
            elif which == "day":
                a.at.button_group(key=SIP_DAY).set_value(rnd.choice([1, 5, 10, 15, 20, 25, None]))
            else:
                a.at.button_group(key=SIP_H).set_value(rnd.choice(["3Y", "5Y", None]))
            a.run()
        elif action == "explorer" and page == "Scheme explorer":
            a.at.button_group(key=EXPLORER_PILLS).set_value(rnd.sample(CATS, k=rnd.randint(0, 8)))
            a.at.slider(key=EXPLORER_YEARS).set_value(rnd.choice([-1.0, 0.0, 2.5, 5.0, 12.0, 13.0]))
            a.run()
        else:
            a.go(rnd.choice(PAGES))
