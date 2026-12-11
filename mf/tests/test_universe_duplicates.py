"""T005: one fund must not appear twice in the universe.

AMFI (and mfapi.in) label two IDCW-plan codes as "Growth" (Kotak Aggressive Hybrid 119767,
Sundaram Small Cap 119588), so filter_universe lets both the real Growth plan and the mislabelled
IDCW plan through under the same fund name. The IDCW code's NAV drops on payout dates (e.g. -17% on
2015-03-26 for 119767, which metrics.py then treats as a break), and the fund is counted twice in
category medians. Growth NAV accumulates payouts, so within a duplicate group the Direct Growth
code is the one with the higher latest NAV.
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from universe import filter_universe  # noqa: E402

SMALL = "Equity Scheme - Small Cap Fund"


def _row(code, name, nav, house="Sundaram Mutual Fund", option="GROWTH"):
    return dict(scheme_code=code, scheme_name=name, fund_house=house, amfi_category=SMALL,
                plan="Direct Plan", option=option, latest_nav=nav, latest_date="01-Dec-2026")


def test_universe_csv_has_no_fund_listed_under_two_codes():
    """The symptom: data/universe.csv repeats a (fund house, scheme name)."""
    u = pd.read_csv(ROOT / "data" / "universe.csv")
    dup = u[u.duplicated(["fund_house", "scheme_name"], keep=False)]
    assert dup.empty, "fund listed under two codes:\n" + dup[["scheme_code", "scheme_name", "latest_nav"]].to_string()


def test_filter_keeps_one_code_per_fund_name():
    df = pd.DataFrame([
        _row(119588, "Sundaram Small Cap Fund", 40.1383),   # IDCW plan mislabelled "GROWTH"
        _row(119589, "Sundaram Small Cap Fund", 325.685),   # the real Direct Growth plan
        _row(1, "Other Small Cap Fund", 10.0),
    ])
    out = filter_universe(df)
    assert out.scheme_name.is_unique, out[["scheme_code", "scheme_name"]].to_string()


def test_filter_keeps_the_higher_nav_code_of_a_duplicate_pair():
    df = pd.DataFrame([
        _row(119588, "Sundaram Small Cap Fund", 40.1383),
        _row(119589, "Sundaram Small Cap Fund", 325.685),
    ])
    assert filter_universe(df).scheme_code.tolist() == [119589]


def test_tie_keeps_lowest_scheme_code():
    df = pd.DataFrame([
        _row(300, "Tie Fund", 50.0),
        _row(100, "Tie Fund", 50.0),
        _row(200, "Tie Fund", 50.0),
    ])
    assert filter_universe(df).scheme_code.tolist() == [100]


def test_missing_nav_never_beats_a_nav():
    df = pd.DataFrame([
        _row(1, "Nan Fund", float("nan")),
        _row(2, "Nan Fund", 10.0),
    ])
    assert filter_universe(df).scheme_code.tolist() == [2]


def test_same_name_under_different_fund_houses_is_not_merged():
    df = pd.DataFrame([
        _row(1, "Small Cap Fund", 10.0, house="House A"),
        _row(2, "Small Cap Fund", 20.0, house="House B"),
    ])
    assert sorted(filter_universe(df).scheme_code) == [1, 2]


def test_same_name_in_different_categories_is_not_merged():
    a = _row(1, "Shared Name Fund", 10.0)
    b = _row(2, "Shared Name Fund", 20.0)
    b["amfi_category"] = "Equity Scheme - Mid Cap Fund"
    assert sorted(filter_universe(pd.DataFrame([a, b])).scheme_code) == [1, 2]


def test_three_way_group_keeps_one():
    df = pd.DataFrame([
        _row(1, "Triple Fund", 10.0),
        _row(2, "Triple Fund", 30.0),
        _row(3, "Triple Fund", 20.0),
    ])
    assert filter_universe(df).scheme_code.tolist() == [2]


def _frame(rows):
    df = pd.DataFrame(rows)
    df["category"] = "Small Cap"
    return df


def test_dedupe_growth_returns_dropped_rows_with_kept_code():
    from universe import dedupe_growth
    df = _frame([
        _row(1, "Pair Fund", 10.0), _row(2, "Pair Fund", 30.0),
        _row(3, "Triple Fund", 5.0), _row(4, "Triple Fund", 9.0), _row(5, "Triple Fund", 7.0),
        _row(6, "Solo Fund", 1.0),
    ])
    kept, dropped = dedupe_growth(df)
    assert sorted(kept.scheme_code) == [2, 4, 6]
    assert dict(zip(dropped.scheme_code, dropped.kept_code)) == {1: 2, 3: 4, 5: 4}


def test_dedupe_growth_empty_and_unique_frames_have_empty_dropped():
    import warnings
    from universe import dedupe_growth
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for df in (_frame([_row(1, "A", 1.0)]).iloc[0:0], _frame([_row(1, "A", 1.0), _row(2, "B", 2.0)])):
            kept, dropped = dedupe_growth(df)
            assert dropped.empty and "kept_code" in dropped.columns
            assert len(kept) == len(df)
