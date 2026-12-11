"""Clean NAV series, compute rolling returns / drawdowns / category comparisons, write CSVs for the dashboard database.

Cleaning rules (all logged to out/cleaning_log.csv; raw data in mf.db is never modified):
  R1 spike   : one-day jump > 20% that reverses next day by > 15% the other way -> drop the spike row.
  R2 break   : one-day NAV fall of more than 15% (exactly 15.00% is not a break; 1e-9 tolerance) that does
               not reverse, i.e. the next day is not a rise of more than 15% (a fall on the last row does not
               reverse) -> history before the last break is discarded (cause unverified).
  R2 reversed: a fall that meets the R2 condition but reverses next day is kept (data unchanged) and logged
               as rule "R2 reversed", action "kept (next-day rebound > 15%)", for an audit trail.
  R3 zero    : NAV <= 0 rows were already removed at load time.
  O1 override: documented, owner-approved single-value corrections from nav_overrides.csv (next to the db),
               applied after reading the NAV and before R1/R2; the original value must match or the run stops.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TRADING_DAYS = 250
SPIKE, BREAK = 0.20, 0.15
EPS = 1e-9  # float tolerance so an exact 15.00% move is not "more than 15%" (R2)
HORIZONS = {"1y": 1, "3y": 3, "5y": 5}


OVERRIDE_COLS = ["scheme_code", "date", "original_value", "corrected_value", "source_1", "source_2",
                 "reason", "approved_by", "approved_on"]
OVERRIDE_TOL = 1e-9


def load_overrides(db: str | Path) -> pd.DataFrame | None:
    """Read nav_overrides.csv from the db's folder; None when the file does not exist."""
    path = Path(db).parent / "nav_overrides.csv"
    if not path.exists():
        return None
    return pd.read_csv(path)


def apply_overrides(nav: pd.DataFrame, overrides: pd.DataFrame | None) -> tuple[pd.DataFrame, list[dict]]:
    """Replace documented NAV values. Every override must match an existing row whose NAV equals
    original_value (else ValueError). Returns (new frame, one O1 cleaning_log row per override)."""
    if overrides is None or (len(overrides) == 0 and set(OVERRIDE_COLS) <= set(overrides.columns)):
        return nav, []
    missing = [c for c in OVERRIDE_COLS if c not in overrides.columns]
    if missing:
        raise ValueError(f"nav_overrides: missing column(s) {missing}")
    ov = overrides.copy()
    for c in ("scheme_code", "original_value", "corrected_value"):
        conv = pd.to_numeric(ov[c], errors="coerce")
        if conv.isna().any():
            raise ValueError(f"nav_overrides: column {c} must be numeric and non-empty")
        ov[c] = conv
    ov["date"] = pd.to_datetime(ov["date"], errors="coerce")
    if ov["date"].isna().any():
        raise ValueError("nav_overrides: column date must be a valid date")
    if ov.duplicated(["scheme_code", "date"]).any():
        raise ValueError("nav_overrides: duplicate (scheme_code, date) row")
    nav = nav.copy()
    log: list[dict] = []
    for r in ov.itertuples(index=False):
        hit = nav.index[(nav.scheme_code == int(r.scheme_code)) & (nav.date == r.date)]
        if len(hit) != 1:
            raise ValueError(f"nav_overrides: row not found for scheme {int(r.scheme_code)} on {r.date.date()}")
        cur = nav.at[hit[0], "nav"]
        if abs(cur - r.original_value) > OVERRIDE_TOL:
            raise ValueError(f"nav_overrides: original value mismatch for scheme {int(r.scheme_code)} on "
                             f"{r.date.date()}: data has {cur}, file says {r.original_value}")
        nav.at[hit[0], "nav"] = r.corrected_value
        log.append(dict(scheme_code=int(r.scheme_code), rule="O1 override", date=r.date.date(),
                        nav=float(r.corrected_value),
                        action=f"replaced {float(r.original_value)} with {float(r.corrected_value)} "
                               "(owner-approved override; sources in nav_overrides.csv)"))
    return nav, log


def clean(nav: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    log: list[dict] = []
    out = []
    for code, g in nav.groupby("scheme_code"):
        g = g.sort_values("date").reset_index(drop=True)
        # R1: reversing spikes (iterate: removing one can expose another)
        while True:
            r = g.nav.pct_change()
            nxt = r.shift(-1)
            idx = g.index[(r.abs() > SPIKE) & (np.sign(nxt) == -np.sign(r)) & (nxt.abs() > BREAK)]
            if len(idx) == 0:
                break
            i = idx[0]
            log.append(dict(scheme_code=code, rule="R1 spike", date=g.date[i].date(), nav=g.nav[i], action="row dropped"))
            g = g.drop(i).reset_index(drop=True)
        # R2: persistent breaks - keep only history after the last one
        r = g.nav.pct_change()
        fall, rebound = (r < -BREAK - EPS), (r.shift(-1) > BREAK + EPS)
        brk = g.index[fall & ~rebound]
        for j in g.index[fall & rebound]:  # reversing dips: logged only, data kept
            log.append(dict(scheme_code=code, rule="R2 reversed", date=g.date[j].date(), nav=g.nav[j],
                            action=f"kept (next-day rebound > {BREAK:.0%})"))
        if len(brk):
            i = brk[-1]
            for j in brk:
                log.append(dict(scheme_code=code, rule="R2 break", date=g.date[j].date(), nav=g.nav[j],
                                action=f"history before {g.date[brk[-1]].date()} discarded"))
            g = g.loc[i:].reset_index(drop=True)
        out.append(g)
    return pd.concat(out, ignore_index=True), log


def asof_back(g: pd.DataFrame, years: int) -> pd.Series:
    """NAV at the last available date on/before (date - years). NaN if before first observation."""
    left = pd.DataFrame({"target": g.date - pd.DateOffset(years=years)})
    right = g[["date", "nav"]].rename(columns={"date": "d0", "nav": "nav0"})
    m = pd.merge_asof(left, right, left_on="target", right_on="d0", direction="backward")
    m.loc[m.target < g.date.min(), "nav0"] = np.nan
    return m.nav0.set_axis(g.index)


def per_scheme(g: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    g = g.sort_values("date").reset_index(drop=True)
    rr = g[["scheme_code", "date"]].copy()
    for name, y in HORIZONS.items():
        base = asof_back(g, y)
        ratio = g.nav / base
        rr[f"ret_{name}"] = ratio - 1 if y == 1 else ratio ** (1 / y) - 1  # 1y absolute; 3y/5y CAGR
    peak = g.nav.cummax()
    dd = pd.DataFrame({"scheme_code": g.scheme_code, "date": g.date, "nav": g.nav,
                       "running_peak": peak, "drawdown": g.nav / peak - 1})
    return rr, dd


def max_dd_detail(dd: pd.DataFrame) -> dict:
    t = dd.drawdown.idxmin()
    trough = dd.loc[t]
    peak_date = dd.loc[:t].loc[dd.loc[:t].nav == trough.running_peak, "date"].iloc[-1]
    after = dd.loc[t:]
    rec = after[after.nav >= trough.running_peak] if trough.drawdown < 0 else after.iloc[:0]  # no drawdown -> no recovery
    return dict(max_drawdown=trough.drawdown, peak_date=peak_date.date(), trough_date=trough.date.date(),
                recovery_date=rec.date.iloc[0].date() if len(rec) else None,
                days_to_recover=(rec.date.iloc[0] - trough.date).days if len(rec) else None)


def main(db: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    schemes = pd.read_sql("select * from schemes", con)
    nav = pd.read_sql("select scheme_code, date, nav from nav", con, parse_dates=["date"])
    con.close()

    nav, o_log = apply_overrides(nav, load_overrides(db))
    nav, log = clean(nav)
    log = o_log + log
    pd.DataFrame(log).to_csv(out / "cleaning_log.csv", index=False)
    print("cleaning actions:", len(log))

    rr_all, dd_all, rows = [], [], []
    for code, g in nav.groupby("scheme_code"):
        rr, dd = per_scheme(g)
        rr_all.append(rr)
        dd_all.append(dd)
        g = g.sort_values("date")
        last = g.date.max()
        latest = rr.iloc[-1]
        # trailing-3y volatility and trailing-5y max drawdown (comparable windows across funds)
        w3 = g[g.date > last - pd.DateOffset(years=3)]
        vol3 = w3.nav.pct_change().std() * np.sqrt(TRADING_DAYS) if g.date.min() <= last - pd.DateOffset(years=3) else np.nan
        w5 = g[g.date >= last - pd.DateOffset(years=5)]
        has5 = g.date.min() <= last - pd.DateOffset(years=5)
        dd5 = (w5.nav / w5.nav.cummax() - 1).min() if has5 else np.nan
        rows.append(dict(scheme_code=code, history_start=g.date.min().date(), history_end=last.date(),
                         years_of_history=round((last - g.date.min()).days / 365.25, 2),
                         cagr_1y=latest.ret_1y, cagr_3y=latest.ret_3y, cagr_5y=latest.ret_5y,
                         vol_3y=vol3, max_dd_5y=dd5, max_dd_full=max_dd_detail(dd)["max_drawdown"],
                         **{k: v for k, v in max_dd_detail(dd).items() if k != "max_drawdown"}))
    summ = schemes.merge(pd.DataFrame(rows), on="scheme_code")
    summ["calmar_5y"] = summ.cagr_5y / summ.max_dd_5y.abs()

    rr_all = pd.concat(rr_all, ignore_index=True)
    dd_all = pd.concat(dd_all, ignore_index=True)

    # Category-level monthly rolling-3y distribution (month-end observation per scheme)
    r = rr_all.merge(schemes[["scheme_code", "category"]], on="scheme_code").dropna(subset=["ret_3y"])
    r["month"] = r.date.dt.to_period("M")
    me = r.sort_values("date").groupby(["scheme_code", "month"]).tail(1)
    cat_roll = (me.groupby(["category", "month"]).ret_3y
                .agg(median="median", p25=lambda s: s.quantile(.25), p75=lambda s: s.quantile(.75), n_schemes="size")
                .reset_index())
    cat_roll["month"] = cat_roll.month.dt.to_timestamp("M").dt.date

    # Category summary on funds with >=5y history only (same-window comparability)
    elig = summ[summ.years_of_history >= 5]
    cat_sum = (elig.groupby("category")
               .agg(n_schemes=("scheme_code", "size"), median_1y=("cagr_1y", "median"), median_3y=("cagr_3y", "median"),
                    median_5y=("cagr_5y", "median"), median_vol_3y=("vol_3y", "median"),
                    median_max_dd_5y=("max_dd_5y", "median"), median_calmar_5y=("calmar_5y", "median"))
               .reset_index())

    # Write: dates as ISO strings
    rr_all.assign(date=rr_all.date.dt.strftime("%Y-%m-%d")).to_csv(out / "rolling_returns.csv", index=False, float_format="%.6f")
    dd_all.assign(date=dd_all.date.dt.strftime("%Y-%m-%d")).to_csv(out / "drawdown_daily.csv", index=False, float_format="%.6f")
    summ.to_csv(out / "scheme_summary.csv", index=False, float_format="%.6f")
    cat_sum.to_csv(out / "category_summary.csv", index=False, float_format="%.6f")
    cat_roll.to_csv(out / "category_rolling_3y.csv", index=False, float_format="%.6f")
    schemes.to_csv(out / "dim_scheme.csv", index=False)
    print(cat_sum.round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
