"""SIP (monthly systematic investment) returns from the cleaned NAV series.

Run from mf/ after metrics.py, before build_dash_db.py:
    python3 src/sip.py out

Input : out/drawdown_daily.csv (cleaned NAV: scheme_code, date, nav) and out/dim_scheme.csv.
Output: out/sip_trailing.csv, one row per ELIGIBLE scheme x sip_day x horizon_y (ineligible windows are
        omitted; their counts are printed).
        out/sip_rolling_category.csv, category x sip_day x horizon_y x end_month: median, p25, p75 and
        n_schemes of the XIRRs of eligible rolling SIPs ending in that month.
        out/sip_journey.csv, per eligible trailing window: one row per instalment (cumulative invested and
        value per Rs 1 at the instalment NAV date) plus a final valuation row equal to sip_trailing's value.

Convention (values per Rs 1 instalment; the app multiplies by the chosen amount, XIRR is amount-free):
  - Instalment on day d of each month, at the fund's first NAV date on/after the scheduled date.
    If that NAV date falls in a later calendar month than scheduled, the window is ineligible ("gap").
  - Trailing window: 36 (3Y) or 60 (5Y) instalments; the last one is the latest scheduled date on/before
    the fund's own latest NAV date; valued at that latest NAV.
  - Eligible only if the fund's cleaned history starts on/before the first scheduled instalment date
    ("short history" otherwise), so the first instalment is never priced at a later launch NAV.
  - Rolling window ending in month M: last instalment on day d of M (same gap/eligibility rules),
    valued at the fund's last NAV in M; end_month is the ISO calendar month-end of M.
  - XIRR: cashflows -1 per instalment, +value at valuation, act/365 from the first instalment;
    vectorised bisection on NPV over [-0.99, 10]; NaN when NPV does not change sign on the bracket.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

XIRR_LO, XIRR_HI, XIRR_ITERS = -0.99, 10.0, 100


def xirr(t, cf):
    """IRR r solving sum(cf * (1+r)**-t) = 0 by bisection.

    t, cf: 1-D arrays (one problem -> float) or 2-D arrays (rows = problems -> array); NaN-padded
    entries in cf are ignored. t is in years from the first cashflow.
    """
    single = np.ndim(cf) == 1
    t, cf = np.atleast_2d(np.asarray(t, float)), np.atleast_2d(np.asarray(cf, float))
    cf = np.where(np.isnan(cf), 0.0, cf)
    t = np.where(np.isnan(t), 0.0, t)

    def npv(r):
        return np.sum(cf * (1.0 + r[:, None]) ** -t, axis=1)

    lo = np.full(len(cf), XIRR_LO)
    hi = np.full(len(cf), XIRR_HI)
    f_lo = npv(lo)
    ok = np.sign(f_lo) * np.sign(npv(hi)) < 0
    for _ in range(XIRR_ITERS):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        same = np.sign(f_mid) == np.sign(f_lo)
        lo, f_lo = np.where(same, mid, lo), np.where(same, f_mid, f_lo)
        hi = np.where(same, hi, mid)
    out = np.where(ok, (lo + hi) / 2, np.nan)
    return float(out[0]) if single else out


def schedule(nav_dates, day: int, n: int, end_month=None) -> pd.DataFrame:
    """The n monthly instalments on `day` ending in `end_month` (anything pd.Period accepts, e.g.
    "2020-05"); by default ending at the latest scheduled date on/before the last NAV date (trailing).

    Columns: scheduled, nav_date (first NAV date on/after scheduled; NaT if none), in_month (nav_date
    in the scheduled calendar month). nav_dates: sorted dates of one fund.
    """
    dates = pd.DatetimeIndex(nav_dates)
    last = dates[-1]
    if end_month is None:
        end = last.to_period("M") if last.day >= day else last.to_period("M") - 1
    else:
        end = pd.Period(end_month, freq="M")
    months = pd.period_range(end=end, periods=n, freq="M")
    scheduled = months.to_timestamp() + pd.Timedelta(days=day - 1)
    pos = dates.searchsorted(scheduled, side="left")
    found = pos < len(dates)
    nav_date = pd.DatetimeIndex(np.where(found, dates[np.minimum(pos, len(dates) - 1)], pd.NaT))
    return pd.DataFrame({"scheduled": scheduled, "nav_date": nav_date,
                         "in_month": found & (nav_date.to_period("M") == months)})


def _window(fund: pd.DataFrame, day: int, n: int, end_month=None):
    """The one eligibility + pricing step shared by trailing_sip and sip_journey.

    Returns ((fund cut to the window's valuation month, schedule, units bought per instalment), None)
    or (None, reason).
    """
    if end_month is not None:
        fund = fund[fund.date <= pd.Period(end_month, freq="M").end_time]
        if fund.empty:
            return None, "short history"
    s = schedule(fund.date, day, n, end_month)
    if fund.date.iloc[0] > s.scheduled.iloc[0]:
        return None, "short history"
    if not s.in_month.all():
        return None, "gap"
    nav = fund.set_index("date").nav
    return (fund, s, 1.0 / nav.loc[s.nav_date].to_numpy()), None


def trailing_sip(fund: pd.DataFrame, day: int, n: int, end_month=None) -> tuple[dict | None, str | None]:
    """SIP for one fund (columns date, nav; sorted). Returns (row, None) or (None, reason).

    Default: the trailing SIP, valued at the latest NAV. With `end_month` (e.g. "2020-05"): the SIP whose
    last instalment is on day `day` of that month, valued at the fund's last NAV in that month.
    reason: "short history" (history starts after the first scheduled instalment) or
    "gap" (an instalment's next NAV date falls in a later month, or there is none).
    """
    w, reason = _window(fund, day, n, end_month)
    if w is None:
        return None, reason
    fund, s, units = w
    units = units.sum()
    val_date, val_nav = fund.date.iloc[-1], fund.nav.iloc[-1]
    value = units * val_nav
    days = np.append((s.nav_date - s.nav_date.iloc[0]).dt.days.to_numpy(), (val_date - s.nav_date.iloc[0]).days)
    rate = xirr(days / 365.0, np.append(-np.ones(n), value))
    return dict(first_date=f"{s.nav_date.iloc[0]:%Y-%m-%d}", last_date=f"{s.nav_date.iloc[-1]:%Y-%m-%d}",
                valuation_date=f"{val_date:%Y-%m-%d}", n_instalments=n, invested_per_1=float(n),
                value_per_1=value, xirr=rate), None


def rolling_sips(fund: pd.DataFrame, day: int, n: int) -> pd.DataFrame:
    """Every eligible SIP of one fund (columns date, nav; sorted), one per end month: the same windows as
    trailing_sip(fund, day, n, end_month=M) for each month M, solved together.

    Returns columns end_month (ISO calendar month-end) and xirr; ineligible end months are omitted.
    """
    dates = pd.DatetimeIndex(fund.date)
    first_m, last_m = dates[0].to_period("M"), dates[-1].to_period("M")
    n_all = (last_m - first_m).n + 1
    if n_all < n:
        return pd.DataFrame({"end_month": pd.Series(dtype=str), "xirr": pd.Series(dtype=float)})
    s = schedule(dates, day, n_all, end_month=last_m)  # every month of the fund's history
    nav = fund.nav.to_numpy(float)
    pos = dates.searchsorted(s.nav_date[s.in_month], side="left")
    units = np.full(n_all, np.nan)
    units[s.in_month.to_numpy()] = 1.0 / nav[pos]
    months = pd.period_range(end=last_m, periods=n_all, freq="M")
    val_pos = dates.searchsorted(months.to_timestamp(how="end"), side="right") - 1  # last NAV in each month

    win = np.lib.stride_tricks.sliding_window_view
    j = np.arange(n - 1, n_all)                       # window end positions
    ok = win(s.in_month.to_numpy(), n).all(axis=1) & (dates[0] <= s.scheduled.to_numpy()[j - n + 1])
    j = j[ok]
    if not len(j):
        return pd.DataFrame({"end_month": pd.Series(dtype=str), "xirr": pd.Series(dtype=float)})
    rows = j[:, None] - n + 1 + np.arange(n)          # instalment positions per window
    day_no = s.nav_date.to_numpy().astype("datetime64[D]").astype("int64")  # NaT only outside eligible windows
    t0 = day_no[rows[:, 0]]
    val_day = dates.to_numpy().astype("datetime64[D]").astype("int64")[val_pos[j]]
    days = np.hstack([day_no[rows] - t0[:, None], (val_day - t0)[:, None]])
    value = np.ascontiguousarray(units[rows]).sum(axis=1) * nav[val_pos[j]]
    cf = np.hstack([-np.ones((len(j), n)), value[:, None]])
    return pd.DataFrame({"end_month": [f"{m.end_time:%Y-%m-%d}" for m in months[j]],
                         "xirr": xirr(days / 365.0, cf)})


SIP_DAYS = (1, 5, 10, 15, 20, 25)
HORIZONS = {3: 36, 5: 60}  # horizon_y -> instalments
TRAILING_COLUMNS = ["scheme_code", "sip_day", "horizon_y", "first_date", "last_date", "valuation_date",
                    "n_instalments", "invested_per_1", "value_per_1", "xirr"]


def build_trailing(nav: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Trailing SIPs for every fund x SIP day x horizon (nav: scheme_code, date, nav).

    Returns (eligible rows in TRAILING_COLUMNS order, {reason: count of ineligible windows}).
    """
    rows, skipped = [], {}
    for code, g in nav.sort_values(["scheme_code", "date"]).groupby("scheme_code"):
        g = g.reset_index(drop=True)
        for day in SIP_DAYS:
            for horizon_y, n in HORIZONS.items():
                row, reason = trailing_sip(g, day, n)
                if row is None:
                    skipped[reason] = skipped.get(reason, 0) + 1
                else:
                    rows.append(dict(scheme_code=code, sip_day=day, horizon_y=horizon_y, **row))
    return pd.DataFrame(rows, columns=TRAILING_COLUMNS), skipped


JOURNEY_COLUMNS = ["scheme_code", "sip_day", "horizon_y", "step", "date", "invested_per_1", "value_per_1"]


def sip_journey(fund: pd.DataFrame, day: int, n: int) -> tuple[pd.DataFrame | None, str | None]:
    """How the trailing SIP of one fund (columns date, nav; sorted) built up. Returns (rows, None) or
    (None, reason), eligible exactly when trailing_sip(fund, day, n) is.

    Rows: step 1..n = instalments (date = instalment NAV date, invested_per_1 = step, value_per_1 =
    units accumulated so far x that day's NAV); step n+1 = the valuation row at the latest NAV date
    (invested n, value = the trailing SIP's value_per_1 exactly, same summation).
    """
    w, reason = _window(fund, day, n)
    if w is None:
        return None, reason
    fund, s, units = w
    nav = fund.set_index("date").nav
    val_date, val_nav = fund.date.iloc[-1], fund.nav.iloc[-1]
    dates = [f"{d:%Y-%m-%d}" for d in s.nav_date] + [f"{val_date:%Y-%m-%d}"]
    values = np.append(np.cumsum(units) * nav.loc[s.nav_date].to_numpy(), units.sum() * val_nav)
    return pd.DataFrame({"step": np.arange(1, n + 2), "date": dates,
                         "invested_per_1": np.append(np.arange(1, n + 1), n).astype(float),
                         "value_per_1": values}), None


def build_journey(nav: pd.DataFrame) -> pd.DataFrame:
    """SIP journeys for every fund x SIP day x horizon with an eligible trailing SIP (nav: scheme_code,
    date, nav). Columns JOURNEY_COLUMNS."""
    parts = []
    for code, g in nav.sort_values(["scheme_code", "date"]).groupby("scheme_code"):
        g = g.reset_index(drop=True)
        for day in SIP_DAYS:
            for horizon_y, n in HORIZONS.items():
                j, _ = sip_journey(g, day, n)
                if j is not None:
                    parts.append(j.assign(scheme_code=code, sip_day=day, horizon_y=horizon_y))
    return pd.concat(parts, ignore_index=True)[JOURNEY_COLUMNS] if parts else pd.DataFrame(columns=JOURNEY_COLUMNS)


ROLLING_COLUMNS = ["category", "sip_day", "horizon_y", "end_month", "median", "p25", "p75", "n_schemes"]


def build_rolling(nav: pd.DataFrame) -> pd.DataFrame:
    """Rolling SIPs for every fund x SIP day x horizon x end month (nav: scheme_code, date, nav).

    Returns eligible windows only: scheme_code, sip_day, horizon_y, end_month, xirr.
    """
    parts = []
    for code, g in nav.sort_values(["scheme_code", "date"]).groupby("scheme_code"):
        g = g.reset_index(drop=True)
        for day in SIP_DAYS:
            for horizon_y, n in HORIZONS.items():
                r = rolling_sips(g, day, n)
                parts.append(r.assign(scheme_code=code, sip_day=day, horizon_y=horizon_y))
    cols = ["scheme_code", "sip_day", "horizon_y", "end_month", "xirr"]
    return pd.concat(parts, ignore_index=True)[cols] if parts else pd.DataFrame(columns=cols)


def category_rolling(rows: pd.DataFrame, categories: pd.DataFrame) -> pd.DataFrame:
    """Per category x sip_day x horizon_y x end_month: median, p25, p75 (linear) and n_schemes of fund
    XIRRs. Windows with a missing XIRR are not counted. categories: scheme_code, category."""
    d = rows.dropna(subset=["xirr"]).merge(categories[["scheme_code", "category"]], on="scheme_code")
    out = (d.groupby(ROLLING_COLUMNS[:4]).xirr
           .agg(median="median", p25=lambda s: s.quantile(.25), p75=lambda s: s.quantile(.75), n_schemes="size")
           .reset_index())
    return out[ROLLING_COLUMNS]


def main(out_dir: str) -> None:
    out = Path(out_dir)
    nav = pd.read_csv(out / "drawdown_daily.csv", usecols=["scheme_code", "date", "nav"], parse_dates=["date"])
    dim = pd.read_csv(out / "dim_scheme.csv", usecols=["scheme_code", "category"])
    nav = nav[nav.scheme_code.isin(dim.scheme_code)]
    trailing, skipped = build_trailing(nav)
    trailing.to_csv(out / "sip_trailing.csv", index=False, float_format="%.6f")
    total = nav.scheme_code.nunique() * len(SIP_DAYS) * len(HORIZONS)
    print(f"sip_trailing: {len(trailing):,} eligible windows of {total:,}; ineligible: {skipped or 'none'}; "
          f"xirr NaN: {int(trailing.xirr.isna().sum())}")
    t0 = time.perf_counter()
    journey = build_journey(nav)
    journey.to_csv(out / "sip_journey.csv", index=False, float_format="%.6f")
    print(f"sip_journey: {len(journey):,} rows in {time.perf_counter() - t0:.1f}s")
    t0 = time.perf_counter()
    rolling = build_rolling(nav)
    cat = category_rolling(rolling, dim)
    cat.to_csv(out / "sip_rolling_category.csv", index=False, float_format="%.6f")
    print(f"sip_rolling_category: {len(cat):,} rows from {len(rolling):,} eligible fund windows "
          f"(xirr NaN: {int(rolling.xirr.isna().sum())}) in {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1])
