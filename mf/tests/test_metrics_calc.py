"""Unit tests pinning the calculation core of mf/src/metrics.py on small hand-built series.

Expected values are worked by hand from the rules in mf/CLAUDE.md ("Metric definitions",
"Cleaning rules"); they are not recomputed with the code under test.
"""
import datetime as dt
import math
import sys
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(SRC))

from metrics import asof_back, clean, max_dd_detail, per_scheme  # noqa: E402


def D(s):
    return dt.date.fromisoformat(s)


def series(navs, start="2020-01-01", code=1, dates=None):
    """NAV frame with consecutive daily Timestamps (clean() needs Timestamps, not date objects)."""
    dates = pd.to_datetime(dates) if dates is not None else pd.date_range(start, periods=len(navs), freq="D")
    return pd.DataFrame({"scheme_code": code, "date": dates, "nav": [float(x) for x in navs]})


# ---------------------------------------------------------------- clean(): R1 spike

def test_r1_up_spike_that_reverses_drops_exactly_that_row():
    out, log = clean(series([100, 125, 100, 101]))  # +25% then -20%
    assert out.nav.tolist() == [100, 100, 101]
    assert out.date.dt.strftime("%Y-%m-%d").tolist() == ["2020-01-01", "2020-01-03", "2020-01-04"]
    assert log == [dict(scheme_code=1, rule="R1 spike", date=D("2020-01-02"), nav=125.0, action="row dropped")]


def test_r1_down_spike_that_reverses_is_dropped():
    out, log = clean(series([100, 75, 100, 101]))  # -25% then +33%
    assert out.nav.tolist() == [100, 100, 101]
    assert [e["rule"] for e in log] == ["R1 spike"]
    assert log[0]["date"] == D("2020-01-02")


def test_r1_big_move_that_does_not_reverse_is_kept():
    out, log = clean(series([100, 125, 126, 127]))
    assert out.nav.tolist() == [100, 125, 126, 127]
    assert log == []


def test_r1_reversal_under_15pct_is_kept():
    out, log = clean(series([100, 125, 110, 111]))  # +25% then -12%
    assert out.nav.tolist() == [100, 125, 110, 111]
    assert log == []


# ---------------------------------------------------------------- clean(): R2 break

def test_r2_discards_history_before_last_break_and_logs_every_break():
    # -20% on 01-02 (break 1), -26.8% on 01-05 (break 2, +1.7% next day so not an R1 spike)
    out, log = clean(series([100, 80, 81, 82, 60, 61]))
    assert out.nav.tolist() == [60, 61]
    assert out.date.dt.strftime("%Y-%m-%d").tolist() == ["2020-01-05", "2020-01-06"]
    action = "history before 2020-01-05 discarded"
    assert log == [
        dict(scheme_code=1, rule="R2 break", date=D("2020-01-02"), nav=80.0, action=action),
        dict(scheme_code=1, rule="R2 break", date=D("2020-01-05"), nav=60.0, action=action),
    ]


def test_r2_fall_under_15pct_is_not_a_break():
    out, log = clean(series([100, 86, 87]))   # -14%
    assert out.nav.tolist() == [100, 86, 87]
    assert log == []


def test_r2_fall_of_exactly_15pct_is_not_a_break():
    # 85/100 - 1 is -0.15000000000000002 in float; the spec says "over 15%", so this is not a break.
    out, log = clean(series([100, 85, 86]))
    assert out.nav.tolist() == [100, 85, 86]
    assert log == []


REVERSED_ACTION = "kept (next-day rebound > 15%)"


def test_r2_does_not_fire_on_a_15_to_20pct_dip_reversed_by_30pct():
    # -18% then +30%: too small for R1, reverses so not R2 -> everything kept, dip logged as "R2 reversed".
    out, log = clean(series([100, 82, 106.6, 107]))
    assert out.nav.tolist() == [100, 82, 106.6, 107]
    assert [(e["rule"], e["date"]) for e in log] == [("R2 reversed", D("2020-01-02"))]


def test_r2_18pct_fall_reversed_by_22pct_keeps_all_history_and_logs_one_reversed_row():
    s = series([100, 82, 100.04, 101])   # -18%, then +22%
    out, log = clean(s)
    pd.testing.assert_frame_equal(out, s)
    assert log == [dict(scheme_code=1, rule="R2 reversed", date=D("2020-01-02"), nav=82.0, action=REVERSED_ACTION)]


def test_r2_18pct_fall_reversed_by_16pct_logs_one_reversed_row():
    s = series([100, 82, 95.2, 96])   # -18%, then +16.1%
    out, log = clean(s)
    pd.testing.assert_frame_equal(out, s)
    assert log == [dict(scheme_code=1, rule="R2 reversed", date=D("2020-01-02"), nav=82.0, action=REVERSED_ACTION)]


def test_r2_reversed_dip_before_a_real_break_is_logged_and_history_still_cut_at_break():
    # 01-02: -18% then +22% (reversed dip, logged); 01-05: -20% then +1.25% (real break).
    # History is cut at the real break, so the logged dip lies in discarded history; its row is still emitted.
    out, log = clean(series([100, 82, 100.04, 100, 80, 81]))
    assert out.nav.tolist() == [80, 81]
    assert sorted((e["rule"], e["date"]) for e in log) == [
        ("R2 break", D("2020-01-05")),
        ("R2 reversed", D("2020-01-02")),
    ]


def test_r2_dip_with_partial_rebound_under_15pct_is_still_a_break():
    out, log = clean(series([100, 82, 90, 91]))   # -18% then +9.8%: does not reverse
    assert out.nav.tolist() == [82, 90, 91]
    assert [(e["rule"], e["date"]) for e in log] == [("R2 break", D("2020-01-02"))]


def test_r2_fall_on_last_row_counts_as_not_reversing():
    out, log = clean(series([100, 101, 85]))   # -15.8% on the final day
    assert out.nav.tolist() == [85]
    assert [(e["rule"], e["date"]) for e in log] == [("R2 break", D("2020-01-03"))]


# ---------------------------------------------------------------- clean(): general

def test_clean_series_passes_through_unchanged():
    s = series([100, 101, 99.5, 102, 103])
    out, log = clean(s)
    pd.testing.assert_frame_equal(out, s)
    assert log == []


def test_clean_sorts_by_date_within_scheme():
    s = series([100, 101, 102]).iloc[[2, 0, 1]]
    out, _ = clean(s)
    assert out.nav.tolist() == [100, 101, 102]


def test_multiple_schemes_cleaned_independently():
    a = series([100, 125, 100, 101], code=1)           # R1 spike
    b = series([50, 51, 52, 53], code=2)               # clean
    c = series([10, 8, 8.1], code=3)                   # R2 break at 01-02
    # interleave rows so grouping, not row order, decides
    nav = pd.concat([a, b, c]).sample(frac=1, random_state=0)
    out, log = clean(nav)
    by = {k: g.nav.tolist() for k, g in out.groupby("scheme_code")}
    assert by == {1: [100, 100, 101], 2: [50, 51, 52, 53], 3: [8, 8.1]}
    assert sorted((e["scheme_code"], e["rule"]) for e in log) == [(1, "R1 spike"), (3, "R2 break")]


# ---------------------------------------------------------------- asof_back()

def _g(dates, navs, index=None):
    g = pd.DataFrame({"date": pd.to_datetime(dates), "nav": [float(x) for x in navs]})
    if index is not None:
        g.index = index
    return g


def test_asof_back_exact_gap_and_before_first():
    g = _g(["2019-01-01", "2019-01-04", "2020-01-01", "2020-01-03", "2020-01-05"],
           [10, 11, 12, 13, 14], index=[10, 11, 12, 13, 14])
    got = asof_back(g, 1)
    assert list(got.index) == [10, 11, 12, 13, 14]       # aligned to input index
    assert math.isnan(got[10]) and math.isnan(got[11])   # target 2018-xx precedes first NAV
    assert got[12] == 10    # 2019-01-01 exact
    assert got[13] == 10    # 2019-01-03 is a gap -> last on/before = 2019-01-01
    assert got[14] == 11    # 2019-01-05 -> 2019-01-04


def test_asof_back_multi_year():
    g = _g(["2017-06-30", "2018-01-01", "2020-06-30", "2020-07-01"], [1, 2, 3, 4])
    got = asof_back(g, 3).tolist()
    assert math.isnan(got[0]) and math.isnan(got[1])
    assert got[2:] == [1, 1]   # 2017-06-30 exact; 2017-07-01 gap -> 2017-06-30


def test_asof_back_leap_day():
    # pandas DateOffset(years=1): 2024-02-29 -> 2023-02-28; 2021-02-28 -> 2020-02-28.
    g = _g(["2020-02-29", "2021-02-28", "2021-03-01", "2023-02-28", "2024-02-29"], [5, 6, 7, 9, 8])
    got = asof_back(g, 1).tolist()
    assert math.isnan(got[0])
    assert math.isnan(got[1])   # 2020-02-28 is one day before the first NAV (2020-02-29)
    assert got[2] == 5          # 2020-03-01 -> 2020-02-29
    assert got[3] == 7          # 2022-02-28 -> 2021-03-01
    assert got[4] == 9          # 2023-02-28 exact
    assert asof_back(g, 4).tolist()[4] == 5   # 2024-02-29 - 4y = 2020-02-29


# ---------------------------------------------------------------- max_dd_detail()

def dd_of(navs):
    return per_scheme(series(navs))[1]


def test_max_dd_recovered():
    r = max_dd_detail(dd_of([100, 120, 90, 110, 120, 130]))
    assert r["max_drawdown"] == pytest.approx(-0.25)
    assert r["peak_date"] == D("2020-01-02")
    assert r["trough_date"] == D("2020-01-03")
    assert r["recovery_date"] == D("2020-01-05")
    assert r["days_to_recover"] == 2


def test_max_dd_unrecovered():
    r = max_dd_detail(dd_of([100, 120, 90, 100]))
    assert r["max_drawdown"] == pytest.approx(-0.25)
    assert (r["peak_date"], r["trough_date"]) == (D("2020-01-02"), D("2020-01-03"))
    assert r["recovery_date"] is None
    assert r["days_to_recover"] is None


def test_max_dd_reports_the_deeper_of_two_drawdowns():
    r = max_dd_detail(dd_of([100, 80, 100, 110, 66, 110]))   # -20% then -40%
    assert r["max_drawdown"] == pytest.approx(-0.40)
    assert r["peak_date"] == D("2020-01-04")
    assert r["trough_date"] == D("2020-01-05")
    assert r["recovery_date"] == D("2020-01-06")
    assert r["days_to_recover"] == 1


def test_max_dd_peak_date_is_last_day_at_the_peak():
    r = max_dd_detail(dd_of([100, 120, 120, 90, 120]))
    assert r["peak_date"] == D("2020-01-03")
    assert r["days_to_recover"] == 1


def test_max_dd_monotonic_rise_has_no_recovery():
    # No drawdown at all: there is nothing to recover from, so recovery fields are None.
    r = max_dd_detail(dd_of([100, 101, 102]))
    assert r == dict(max_drawdown=0.0, peak_date=D("2020-01-01"), trough_date=D("2020-01-01"),
                     recovery_date=None, days_to_recover=None)
