"""Independent expected values for the e2e assertions: plain sqlite3 + pandas on mf/data/dash.db.
No app module is imported here (independence rule: expected values come straight from the database)."""
from __future__ import annotations

import math
import sqlite3
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

DB = Path(__file__).resolve().parents[2] / "data" / "dash.db"
if not (DB.exists() and DB.stat().st_size > 0):   # public export: the database is not included, so every e2e module that imports this one skips
    import pytest
    pytest.skip("needs mf/data/dash.db (not included in this export: build it from AMFI data, see README.md)",
                allow_module_level=True)
INDEX = "Index Fund"
MIN_HISTORY_Y = 5          # category medians and "beat index" use funds with 5+ years (documented in CLAUDE.md)
SIP_MIN_FUNDS = 5          # months with fewer funds are hidden on the rolling charts
CAP = 5                    # most fund lines drawn at once


def sql(query: str, params=()) -> pd.DataFrame:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(query, con, params=params)
    finally:
        con.close()


@lru_cache(maxsize=None)
def table(name: str) -> pd.DataFrame:
    return sql(f"SELECT * FROM {name}")


def cats() -> list[str]:
    return sorted(table("dim_scheme").category.unique())


def summary(cat: str | None = None) -> pd.DataFrame:
    s = table("scheme_summary").sort_values("scheme_name", kind="mergesort").reset_index(drop=True)
    return s if cat is None else s[s.category == cat].reset_index(drop=True)


def with_display(df: pd.DataFrame) -> pd.DataFrame:
    """Table name of a fund: the scheme name, plus " (code)" when the name repeats within `df`; a flagged fund
    (plan type unverified) starts with the dagger marker "† " (spelled out here, not read from the app); `hover` is
    the name with the full " (plan type unverified)" text instead (chart trace names, the detail header)."""
    dup = df.scheme_name.duplicated(keep=False)
    base = np.where(dup, df.scheme_name + " (" + df.scheme_code.astype(str) + ")", df.scheme_name)
    flagged = df.scheme_code.isin(unverified_codes())  # plan type unverified: marker at the start of the name
    return df.assign(display=np.where(flagged, "† " + base, base),
                     hover=np.where(flagged, base + " (plan type unverified)", base))   # chart trace names, detail header


def unverified_codes() -> list[int]:
    """Codes in mf/data/plan_type_unverified.csv, read here as plain CSV (not through the app's module)."""
    return pd.read_csv(Path(__file__).resolve().parents[2] / "data" / "plan_type_unverified.csv").scheme_code.tolist()


def desc_nan_last(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """Rows by `col` descending, missing last, ties in the incoming order."""
    return df.sort_values(col, ascending=False, na_position="last", kind="mergesort").reset_index(drop=True)


def asc_nan_last(df: pd.DataFrame, col: str) -> pd.DataFrame:
    return df.sort_values(col, ascending=True, na_position="last", kind="mergesort").reset_index(drop=True)


def rolling_funds(cat: str) -> pd.DataFrame:
    return with_display(desc_nan_last(summary(cat), "cagr_3y"))


def drawdown_funds(cat: str) -> pd.DataFrame:
    return with_display(asc_nan_last(summary(cat), "max_dd_full"))


def explorer_funds(chosen, min_years: float) -> pd.DataFrame:
    s = summary()
    s = s[s.category.isin(list(chosen)) & (s.years_of_history >= min_years)].reset_index(drop=True)
    return with_display(s)


def top_calmar(funds: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    return desc_nan_last(funds.dropna(subset=["calmar_5y"]), "calmar_5y").head(n).reset_index(drop=True)


def sip_rows(cat: str, day: int, horizon: int) -> pd.DataFrame:
    """Trailing SIP rows of the category (per 1 rupee instalments), best XIRR first, with table names."""
    t = table("sip_trailing")
    d = table("dim_scheme")[["scheme_code", "scheme_name", "category"]]
    r = t[(t.sip_day == day) & (t.horizon_y == horizon)].merge(d, on="scheme_code")
    r = r[r.category == cat].sort_values("scheme_name", kind="mergesort").reset_index(drop=True)
    return with_display(desc_nan_last(r, "xirr"))


def sip_categories(day: int, horizon: int) -> list[str]:
    t = table("sip_trailing")
    d = table("dim_scheme")[["scheme_code", "category"]]
    r = t[(t.sip_day == day) & (t.horizon_y == horizon)].merge(d, on="scheme_code")
    return sorted(r.category.unique())


def sip_rolling(cat: str, day: int, horizon: int) -> pd.DataFrame:
    t = table("sip_rolling_category")
    r = t[(t.category == cat) & (t.sip_day == day) & (t.horizon_y == horizon) & (t.n_schemes >= SIP_MIN_FUNDS)]
    return r.sort_values("end_month").reset_index(drop=True)


def rolling_3y(cat: str) -> pd.DataFrame:
    t = table("category_rolling_3y")
    return t[(t.category == cat) & (t.n_schemes >= SIP_MIN_FUNDS)].sort_values("month").reset_index(drop=True)


def fund_rolling(code: int) -> pd.DataFrame:
    return _series("rolling_returns", "ret_3y", code)


def fund_drawdown(code: int) -> pd.DataFrame:
    return _series("drawdown_daily", "drawdown", code)


@lru_cache(maxsize=512)
def _series(tbl: str, col: str, code: int) -> pd.DataFrame:
    return sql(f"SELECT date, {col} FROM {tbl} WHERE scheme_code = ? AND {col} IS NOT NULL ORDER BY date", (int(code),))


def journey(code: int, day: int, horizon: int) -> pd.DataFrame:
    return sql("""SELECT step, date, invested_per_1, value_per_1 FROM sip_journey
                  WHERE scheme_code = ? AND sip_day = ? AND horizon_y = ? ORDER BY step""", (int(code), day, horizon))


def inr(x: float) -> str:
    """Indian digit grouping of a whole-rupee amount, e.g. 600000 -> ₹6,00,000."""
    s = f"{round(x):d}"
    neg = s.startswith("-")
    s = s.lstrip("-")
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ("-" if neg else "") + "₹" + ",".join(parts + [tail])


def same(a, b, tol: float = 1e-9) -> bool:
    """Equal numbers within tol; two missing values are equal."""
    a_nan = a is None or (isinstance(a, float) and math.isnan(a)) or pd.isna(a)
    b_nan = b is None or (isinstance(b, float) and math.isnan(b)) or pd.isna(b)
    if a_nan or b_nan:
        return a_nan and b_nan
    return abs(float(a) - float(b)) <= tol


def same_seq(a, b, tol: float = 1e-9) -> bool:
    a, b = list(a), list(b)
    return len(a) == len(b) and all(same(x, y, tol) for x, y in zip(a, b))
