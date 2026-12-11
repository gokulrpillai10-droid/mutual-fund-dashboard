"""Unit tests for the scheme-universe parser and filter (mf/src/universe.py)."""
import sys
from pathlib import Path

import pandas as pd

SRC = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(SRC))

from universe import filter_universe, parse  # noqa: E402

IDX = "Other Scheme - Index Funds"
LARGE = "Equity Scheme - Large Cap Fund"
BOND = "Debt Scheme - Corporate Bond Fund"


def _row(code, name, cat, plan="Direct Plan", option="Growth"):
    return dict(scheme_code=code, scheme_name=name, fund_house="H", amfi_category=cat,
                plan=plan, option=option, latest_nav=10.0, latest_date="01-Dec-2026")


def _codes(df):
    return sorted(df.scheme_code.tolist())


def test_keeps_only_the_eight_dashboard_categories():
    df = pd.DataFrame([
        _row(1, "A Large Cap Fund", LARGE),
        _row(2, "B Sectoral Fund", "Equity Scheme - Sectoral/ Thematic"),
        _row(3, "C Liquid Fund", "Debt Scheme - Liquid Fund"),
        _row(4, "D Corporate Bond Fund", BOND),
    ])
    assert _codes(filter_universe(df)) == [1, 4]


def test_direct_growth_only():
    df = pd.DataFrame([
        _row(1, "A Large Cap Fund", LARGE, plan="Direct Plan", option="Growth Option"),
        _row(2, "B Large Cap Fund", LARGE, plan="Regular Plan", option="Growth"),
        _row(3, "C Large Cap Fund", LARGE, plan="Direct Plan", option="IDCW"),
        _row(4, "D Large Cap Fund", LARGE, plan="direct", option="growth"),  # case-insensitive
    ])
    assert _codes(filter_universe(df)) == [1, 4]


def test_drops_idcw_and_dividend_names():
    df = pd.DataFrame([
        _row(1, "A Large Cap Fund - Growth", LARGE),
        _row(2, "A Large Cap Fund - IDCW Growth", LARGE),
        _row(3, "A Large Cap Fund dividend growth", LARGE),
    ])
    assert _codes(filter_universe(df)) == [1]


def test_index_funds_keep_plain_nifty50_trackers_only():
    names = {
        1: "A Nifty 50 Index Fund",
        2: "B NIFTY50 Index Fund",
        3: "C Nifty Next 50 Index Fund",
        4: "D Nifty 50 Equal Weight Index Fund",
        5: "E Nifty 50 Value 20 Index Fund",
        6: "F Nifty 50 Quality Index Fund",
        7: "G Nifty 50 Momentum Index Fund",
        8: "H Nifty 50 Alpha Index Fund",
        9: "I Nifty 50 Low Vol Index Fund",
        10: "J Nifty 50 Arbitrage Index Fund",
        11: "K Nifty Midcap 150 Index Fund",
        12: "L Nifty Smallcap 250 Index Fund",
        13: "M Nifty 500 Index Fund",  # \b after 50 excludes 500
        14: "N Sensex Index Fund",
    }
    df = pd.DataFrame([_row(c, n, IDX) for c, n in names.items()])
    assert _codes(filter_universe(df)) == [1, 2]


def test_nifty_regex_applies_only_to_index_category():
    # A non-index fund need not mention Nifty 50.
    df = pd.DataFrame([_row(1, "A Bluechip Fund", LARGE)])
    assert _codes(filter_universe(df)) == [1]


def test_maps_category_dedupes_and_sorts():
    df = pd.DataFrame([
        _row(5, "Z Large Cap Fund", LARGE),
        _row(3, "B Corporate Bond Fund", BOND),
        _row(4, "A Large Cap Fund", LARGE),
        _row(4, "A Large Cap Fund", LARGE),  # duplicate scheme_code
        _row(6, "Q Nifty 50 Index Fund", IDX),
    ])
    out = filter_universe(df)
    assert out.scheme_code.tolist() == [3, 6, 4, 5]
    assert out.category.tolist() == ["Corporate Bond", "Index Fund", "Large Cap", "Large Cap"]


def test_does_not_mutate_input():
    df = pd.DataFrame([_row(1, "A Large Cap Fund", LARGE)])
    before = df.copy()
    filter_universe(df)
    pd.testing.assert_frame_equal(df, before)


SNIPPET = (
    "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date\r\n"
    " \r\n"
    "Open Ended Schemes(Equity Scheme - Large Cap Fund)\r\n"
    " \r\n"
    "Axis Mutual Fund\r\n"
    " \r\n"
    "120465;INF846K01DP8;-;Axis Large Cap Fund;Direct Plan;Growth;60.12;01-Dec-2026\r\n"
    "120466;INF846K01DQ6;-;Axis Large Cap Fund;Direct Plan;IDCW;N.A.;01-Dec-2026\r\n"
    "\r\n"
    "Bandhan Mutual Fund\r\n"
    "118479;INF194K01Y29;-;Bandhan Large Cap Fund;Direct Plan;Growth;85.5;01-Dec-2026\r\n"
    "Open Ended Schemes(Debt Scheme - Corporate Bond Fund)\r\n"
    "Axis Mutual Fund\r\n"
    "999;X;-;Short row;Direct Plan\r\n"
    "128954;INF846K01K35;-;Axis Corporate Bond Fund;Direct Plan;Growth;17.25;01-Dec-2026\r\n"
)


def test_parse_navall_snippet(tmp_path):
    p = tmp_path / "NAVAll.txt"
    p.write_bytes(SNIPPET.encode("utf-8"))
    df = parse(p)
    assert df.scheme_code.tolist() == [120465, 120466, 118479, 128954]
    assert df.fund_house.tolist() == ["Axis Mutual Fund", "Axis Mutual Fund", "Bandhan Mutual Fund", "Axis Mutual Fund"]
    assert df.amfi_category.tolist() == [LARGE, LARGE, LARGE, BOND]
    assert df.option.tolist() == ["Growth", "IDCW", "Growth", "Growth"]
    assert df.latest_nav.iloc[0] == 60.12
    assert pd.isna(df.latest_nav.iloc[1])  # non-numeric NAV coerced to NaN
    assert df.latest_date.iloc[3] == "01-Dec-2026"
