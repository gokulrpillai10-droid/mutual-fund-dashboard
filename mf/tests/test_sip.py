"""Unit tests for the SIP stage (mf/src/sip.py) on small hand-built NAV frames.

Expected values come from the convention in the project's SIP spec (not included in this repository) and are worked by hand
(or generated from a known rate), not recomputed with the code under test.
"""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sip import (JOURNEY_COLUMNS, ROLLING_COLUMNS, TRAILING_COLUMNS, build_journey, build_rolling, build_trailing,  # noqa: E402
                 category_rolling, rolling_sips, schedule, sip_journey, trailing_sip, xirr)


def _flows_at(rate: float, n: int = 36) -> tuple[np.ndarray, np.ndarray]:
    """Monthly -1 instalments (t in years) and the terminal value that makes `rate` the exact IRR."""
    t = np.arange(n) / 12.0
    T = n / 12.0
    value = float(np.sum((1 + rate) ** (T - t)))  # each instalment grown at `rate` to T
    return np.append(t, T), np.append(-np.ones(n), value)


@pytest.mark.parametrize("rate", [0.12, 0.0, -0.05])
def test_xirr_recovers_the_rate_the_cashflows_were_generated_at(rate):
    t, cf = _flows_at(rate)
    assert xirr(t, cf) == pytest.approx(rate, abs=1e-7)


def test_xirr_is_nan_when_npv_has_no_sign_change_on_the_bracket():
    assert math.isnan(xirr([0.0, 1.0], [-1.0, -0.5]))  # all outflows: no rate makes NPV zero


def test_xirr_solves_many_nan_padded_windows_at_once():
    t12, cf12 = _flows_at(0.12, n=36)
    t5, cf5 = _flows_at(-0.05, n=24)
    pad = len(t12) - len(t5)
    t = np.vstack([t12, np.append(t5, [np.nan] * pad)])
    cf = np.vstack([cf12, np.append(cf5, [np.nan] * pad)])
    assert xirr(t, cf) == pytest.approx([0.12, -0.05], abs=1e-7)


def _bdays(start, end, drop=()):
    """Weekday NAV dates, minus `drop` (holidays)."""
    d = pd.bdate_range(start, end)
    return d[~d.isin(pd.to_datetime(list(drop)))]


def test_schedule_rolls_weekend_and_holiday_instalments_to_the_next_nav_date():
    # Day 5: 2020-04-05 is a Sunday -> Mon 04-06; 2020-05-05 is a holiday -> 05-06; 2020-06-05 is a Friday.
    s = schedule(_bdays("2020-01-01", "2020-06-30", drop=["2020-05-05"]), day=5, n=3)
    assert s.scheduled.dt.strftime("%Y-%m-%d").tolist() == ["2020-04-05", "2020-05-05", "2020-06-05"]
    assert s.nav_date.dt.strftime("%Y-%m-%d").tolist() == ["2020-04-06", "2020-05-06", "2020-06-05"]
    assert s.in_month.tolist() == [True, True, True]


def test_schedule_last_instalment_is_latest_scheduled_date_on_or_before_latest_nav():
    # Latest NAV 2020-06-04 (before day 5) -> last instalment is May's.
    s = schedule(_bdays("2020-01-01", "2020-06-04"), day=5, n=2)
    assert s.scheduled.dt.strftime("%Y-%m-%d").tolist() == ["2020-04-05", "2020-05-05"]


def test_schedule_flags_an_instalment_whose_next_nav_falls_in_a_later_month():
    # No NAV from 2020-05-25 to 2020-06-02: the 25 May instalment would be priced in June.
    gap = pd.date_range("2020-05-25", "2020-06-02")
    s = schedule(_bdays("2020-01-01", "2020-06-30", drop=gap), day=25, n=3)
    assert s.in_month.tolist() == [True, False, True]
    assert s.nav_date.dt.strftime("%Y-%m-%d").tolist()[1] == "2020-06-03"


def _fund(dates, nav=10.0, last_nav=None):
    f = pd.DataFrame({"date": pd.DatetimeIndex(dates), "nav": float(nav)})
    if last_nav is not None:
        f.loc[f.index[-1], "nav"] = float(last_nav)
    return f


def test_trailing_sip_values_per_rupee_instalment_at_the_latest_nav():
    # 3 instalments on 1 Apr/May/Jun 2020 at NAV 10 (0.1 unit each) -> 0.3 units valued at NAV 10.5 on 30 Jun.
    row, reason = trailing_sip(_fund(_bdays("2020-01-01", "2020-06-30"), last_nav=10.5), day=1, n=3)
    assert reason is None
    assert row["first_date"] == "2020-04-01" and row["last_date"] == "2020-06-01"
    assert row["valuation_date"] == "2020-06-30"
    assert row["n_instalments"] == 3 and row["invested_per_1"] == 3
    assert row["value_per_1"] == pytest.approx(3.15)
    # Hand estimate: +5% over a mean holding of (90+60+29)/3 days -> 1.05**(365/59.67) - 1 ~= 0.348.
    assert row["xirr"] == pytest.approx(0.348, abs=0.01)


def test_trailing_sip_xirr_is_nan_beyond_the_bracket():
    # Doubling within 3 months annualises above the 1000% bracket ceiling -> NaN, not a wrong number.
    row, _ = trailing_sip(_fund(_bdays("2020-01-01", "2020-06-30"), last_nav=20), day=1, n=3)
    assert row["value_per_1"] == pytest.approx(6.0) and math.isnan(row["xirr"])


def test_trailing_sip_flat_nav_has_zero_xirr():
    row, _ = trailing_sip(_fund(_bdays("2020-01-01", "2020-06-30")), day=1, n=3)
    assert row["value_per_1"] == pytest.approx(3.0)
    assert row["xirr"] == pytest.approx(0.0, abs=1e-7)


def test_trailing_sip_month_crossing_gap_makes_the_window_ineligible():
    gap = pd.date_range("2020-05-25", "2020-06-02")
    row, reason = trailing_sip(_fund(_bdays("2020-01-01", "2020-06-30", drop=gap)), day=25, n=3)
    assert row is None and reason == "gap"


@pytest.mark.parametrize("start, eligible", [("2020-04-01", True), ("2020-04-02", False)])
def test_trailing_sip_history_must_start_on_or_before_the_first_instalment(start, eligible):
    # First instalment scheduled 2020-04-01, a NAV date (Wednesday).
    row, reason = trailing_sip(_fund(_bdays(start, "2020-06-30")), day=1, n=3)
    assert (row is not None) == eligible
    assert reason == (None if eligible else "short history")


def test_build_trailing_writes_one_row_per_eligible_fund_day_and_horizon():
    nav = pd.concat([
        _fund(_bdays("2014-01-01", "2020-06-30")).assign(scheme_code=1),  # covers 5Y for every day
        _fund(_bdays("2017-01-02", "2020-06-30")).assign(scheme_code=2),  # covers 3Y only
        _fund(_bdays("2018-01-01", "2020-06-30")).assign(scheme_code=3),  # covers neither
    ])
    out, skipped = build_trailing(nav)
    assert list(out.columns) == TRAILING_COLUMNS
    assert sorted(set(out.sip_day)) == [1, 5, 10, 15, 20, 25]
    assert out.groupby(["scheme_code", "horizon_y"]).size().to_dict() == {(1, 3): 6, (1, 5): 6, (2, 3): 6}
    assert not out.duplicated(["scheme_code", "sip_day", "horizon_y"]).any()
    assert (out.invested_per_1 == out.n_instalments).all()
    assert set(out.n_instalments) == {36, 60}
    assert skipped == {"short history": 18}


# --- rolling SIPs (one window per end month) ---


def test_schedule_with_an_end_month_ends_on_day_d_of_that_month():
    s = schedule(_bdays("2020-01-01", "2020-12-31"), day=1, n=3, end_month="2020-05")
    assert s.scheduled.dt.strftime("%Y-%m-%d").tolist() == ["2020-03-01", "2020-04-01", "2020-05-01"]
    # 2020-03-01 is a Sunday -> Mon 03-02; 2020-04-01 Wed; 2020-05-01 Fri.
    assert s.nav_date.dt.strftime("%Y-%m-%d").tolist() == ["2020-03-02", "2020-04-01", "2020-05-01"]
    assert s.in_month.all()


def test_schedule_end_month_after_the_last_nav_date_is_not_in_month():
    # Last NAV 2020-05-04; the 5 May instalment has no NAV date left -> not in month, not an error.
    s = schedule(_bdays("2020-01-01", "2020-05-04"), day=5, n=2, end_month="2020-05")
    assert s.in_month.tolist() == [True, False]


def test_sip_ending_in_a_given_month_is_valued_at_that_months_last_nav():
    # NAV 10 throughout, except 29 May 2020 (last NAV date of May) at 11 and later dates at 20.
    f = _fund(_bdays("2020-01-01", "2020-08-31"))
    f.loc[f.date == "2020-05-29", "nav"] = 11.0
    f.loc[f.date > "2020-05-29", "nav"] = 20.0
    row, reason = trailing_sip(f, day=1, n=3, end_month="2020-05")
    assert reason is None
    assert (row["first_date"], row["last_date"], row["valuation_date"]) == ("2020-03-02", "2020-05-01", "2020-05-29")
    assert row["n_instalments"] == 3 and row["value_per_1"] == pytest.approx(0.3 * 11)


def test_sip_ending_in_a_month_with_no_nav_on_or_after_day_d_is_ineligible():
    row, reason = trailing_sip(_fund(_bdays("2020-01-01", "2020-05-04")), day=5, n=2, end_month="2020-05")
    assert row is None and reason == "gap"


def _growing(start, end, drop=(), rate=0.10):
    """NAV compounding at `rate` a year from 10, on weekday NAV dates minus `drop`."""
    d = _bdays(start, end, drop)
    return pd.DataFrame({"date": d, "nav": 10 * (1 + rate) ** ((d - d[0]).days / 365.0)})


def test_rolling_sips_one_eligible_window_per_end_month():
    # History 2020-01-01..2020-08-31, 3 instalments on day 1: windows end Mar..Aug 2020 (first instalment
    # Jan 1 is the history start, so the Mar window is eligible; nothing earlier has 3 instalments).
    r = rolling_sips(_growing("2020-01-01", "2020-08-31"), day=1, n=3)
    assert r.end_month.tolist() == ["2020-03-31", "2020-04-30", "2020-05-31", "2020-06-30", "2020-07-31", "2020-08-31"]
    assert r.xirr.to_numpy() == pytest.approx(0.10, abs=0.01)  # instalments grow at ~10% a year


def test_rolling_sips_exclude_windows_containing_a_gap():
    # No NAV from 2020-04-25 to 2020-05-04: the 25 Apr instalment is priced in May -> every 2-instalment
    # window containing April (ending Apr, May) is ineligible.
    gap = pd.date_range("2020-04-25", "2020-05-04")
    r = rolling_sips(_growing("2020-01-01", "2020-07-31", drop=gap), day=25, n=2)
    assert r.end_month.tolist() == ["2020-02-29", "2020-03-31", "2020-06-30", "2020-07-31"]


def test_rolling_sips_match_the_single_window_calculation_for_every_end_month():
    f = _growing("2019-06-03", "2020-11-30", drop=["2020-02-05", "2020-03-02"], rate=0.07)
    f.loc[f.date.between("2020-03-01", "2020-05-15"), "nav"] *= 0.8  # a drawdown, so windows differ
    r = rolling_sips(f, day=5, n=6).set_index("end_month")
    eligible = [f"{m.end_time:%Y-%m-%d}" for m in pd.period_range("2019-06", "2020-11", freq="M")
                if trailing_sip(f, day=5, n=6, end_month=m)[0] is not None]
    assert r.index.tolist() == eligible and len(eligible) > 0
    for end_month, got in r.xirr.items():
        row, _ = trailing_sip(f, day=5, n=6, end_month=end_month[:7])
        assert got == pytest.approx(row["xirr"], abs=1e-9), end_month
    # The window ending in the latest month equals the trailing SIP (valued 2020-11-30, in that month).
    trailing, _ = trailing_sip(f, day=5, n=6)
    assert r.xirr.iloc[-1] == pytest.approx(trailing["xirr"], abs=1e-12) and r.index[-1] == "2020-11-30"


def test_category_rolling_median_quartiles_and_count_per_end_month():
    rows = pd.DataFrame({
        "scheme_code": [1, 2, 3, 4, 5, 1, 2, 6],
        "sip_day": 1, "horizon_y": 3,
        "end_month": ["2020-03-31"] * 5 + ["2020-04-30"] * 2 + ["2020-03-31"],
        "xirr": [0.10, 0.20, 0.30, 0.40, np.nan, 0.05, 0.15, 0.08],
    })
    cats = pd.DataFrame({"scheme_code": [1, 2, 3, 4, 5, 6],
                         "category": ["Mid Cap"] * 5 + ["Index Fund"]})
    out = category_rolling(rows, cats)
    assert list(out.columns) == ROLLING_COLUMNS
    got = out.set_index(["category", "end_month"])
    # Mid Cap March: 0.10..0.40 (the NaN window is not counted): median 0.25, linear p25 0.175, p75 0.325.
    mar = got.loc[("Mid Cap", "2020-03-31")]
    assert (mar["median"], mar.p25, mar.p75, mar.n_schemes) == pytest.approx((0.25, 0.175, 0.325, 4))
    apr = got.loc[("Mid Cap", "2020-04-30")]
    assert (apr["median"], apr.p25, apr.p75, apr.n_schemes) == pytest.approx((0.10, 0.075, 0.125, 2))
    assert got.loc[("Index Fund", "2020-03-31")].n_schemes == 1


def test_build_rolling_excludes_gap_windows_from_the_category_count():
    gap = pd.date_range("2019-04-25", "2019-05-04")  # fund 2's 25 Apr 2019 instalment priced in May
    nav = pd.concat([_growing("2014-01-01", "2020-06-30").assign(scheme_code=1),
                     _growing("2014-01-01", "2020-06-30", drop=gap).assign(scheme_code=2)])
    rows = build_rolling(nav)
    assert set(rows.sip_day) == {1, 5, 10, 15, 20, 25} and set(rows.horizon_y) == {3, 5}
    out = category_rolling(rows, pd.DataFrame({"scheme_code": [1, 2], "category": ["Mid Cap"] * 2})).set_index(
        ["sip_day", "horizon_y", "end_month"])
    # Day 25, 3Y: windows ending Apr 2019 .. Mar 2022 contain April 2019 -> only fund 1 counts.
    assert out.loc[(25, 3, "2019-04-30")].n_schemes == 1
    assert out.loc[(25, 3, "2019-03-31")].n_schemes == 2
    assert out.loc[(25, 3, "2020-06-30")].n_schemes == 1
    assert out.loc[(1, 3, "2019-04-30")].n_schemes == 2   # day 1 is unaffected by the gap
    # First eligible 3Y window: history starts 2014-01-01, so 36 instalments end Dec 2016.
    assert out.loc[(1, 3)].index.min() == "2016-12-31"


# --- SIP journey (trailing window, one row per instalment + a valuation row) ---


def test_journey_invested_steps_by_one_and_value_uses_accumulated_units():
    # Instalments 1 Apr/May/Jun 2020 at NAV 10, 20, 10 -> units 0.1, 0.05, 0.1 (cumulative 0.1, 0.15, 0.25);
    # valued at NAV 15 on 30 Jun. Value at each step = cumulative units x that day's NAV.
    f = _fund(_bdays("2020-01-01", "2020-06-30"), last_nav=15)
    f.loc[f.date == "2020-05-01", "nav"] = 20.0
    j, reason = sip_journey(f, day=1, n=3)
    assert reason is None
    assert j.step.tolist() == [1, 2, 3, 4]
    assert j.date.tolist() == ["2020-04-01", "2020-05-01", "2020-06-01", "2020-06-30"]
    assert j.invested_per_1.tolist() == [1, 2, 3, 3]          # valuation row adds no instalment
    assert j.value_per_1.tolist() == pytest.approx([1.0, 3.0, 2.5, 3.75])


def test_journey_is_ineligible_exactly_when_the_trailing_sip_is():
    gap = pd.date_range("2020-05-25", "2020-06-02")
    j, reason = sip_journey(_fund(_bdays("2020-01-01", "2020-06-30", drop=gap)), day=25, n=3)
    assert j is None and reason == "gap"
    j, reason = sip_journey(_fund(_bdays("2020-04-02", "2020-06-30")), day=1, n=3)
    assert j is None and reason == "short history"


def test_build_journey_last_row_equals_the_trailing_sip_for_every_fund_day_and_horizon():
    nav = pd.concat([
        _growing("2014-01-01", "2020-06-30").assign(scheme_code=1),
        _growing("2017-01-02", "2020-06-30", rate=-0.03).assign(scheme_code=2),  # 3Y only
    ])
    journey = build_journey(nav)
    trailing, _ = build_trailing(nav)
    assert list(journey.columns) == JOURNEY_COLUMNS
    keys = ["scheme_code", "sip_day", "horizon_y"]
    last = journey.sort_values("step").groupby(keys).tail(1).set_index(keys).sort_index()
    t = trailing.set_index(keys).sort_index()
    assert last.index.tolist() == t.index.tolist()
    assert last.invested_per_1.tolist() == t.invested_per_1.tolist()
    assert last.value_per_1.to_numpy() == pytest.approx(t.value_per_1.to_numpy(), rel=1e-12)
    assert last.date.tolist() == t.valuation_date.tolist()
    sizes = journey.groupby(keys).size()
    assert (sizes == t.n_instalments + 1).all()
