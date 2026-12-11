"""Drawdown page logic (no Streamlit): fund order and worst-3 preselection, the drawdown table, and the
sentences at the top of the page. Row selection, preselected rows and the fund cap are shared (state.py)."""
from __future__ import annotations

import pandas as pd

import plan_type

from state import CATEGORY_MIN_YEARS
from ui import DASH, DRAWDOWN_TAG, insight, tag_once

PRESELECT_N = 3   # funds drawn on first load per category (deepest full-history max drawdown)
MIN_YEARS = CATEGORY_MIN_YEARS   # category medians use funds with this much history (as category_summary does)


def order_funds(funds: pd.DataFrame) -> pd.DataFrame:
    """Fund table rows deepest full-history max drawdown first, missing last; ties keep their input order.
    Index reset, so a table row number is a position in the result."""
    return funds.sort_values("max_dd_full", ascending=True, na_position="last", kind="mergesort").reset_index(drop=True)


def preselect(funds: pd.DataFrame, n: int = PRESELECT_N) -> list:
    """Scheme codes of the `n` deepest full-history drawdowns (missing last); all of them when there are fewer."""
    return order_funds(funds).scheme_code.head(n).tolist()


def drawdown_table_style(funds: pd.DataFrame):
    """The fund table (Fund, Max DD 5Y, Max DD full, Peak, Trough, Recovered, Days to recover) as a Styler:
    percentages to one decimal, dates as ISO strings, days as integers (Int64), missing cells null and shown
    as "—" (for HTML; Streamlit's grid draws nulls itself, so the page also passes placeholder=DASH). A fund
    still below its peak has no Recovered date and no days. Numbers stay numeric, so the grid sorts by value."""
    def num(col):
        return pd.to_numeric(funds[col], errors="coerce").astype(float)

    def date(col):
        return funds[col].where(funds[col].notna(), None).astype(object)

    table = pd.DataFrame({"Fund": funds.display_name, "Max DD 5Y": num("max_dd_5y"), "Max DD full": num("max_dd_full"),
                          "Peak": date("peak_date"), "Trough": date("trough_date"),
                          "Recovered": date("recovery_date"),
                          "Days to recover": num("days_to_recover").round().astype("Int64")})
    return table.style.format({"Max DD 5Y": "{:.1%}", "Max DD full": "{:.1%}", "Days to recover": "{:d}"},
                              na_rep=DASH)


def _median_dd(funds: pd.DataFrame, min_years: float) -> tuple[float, int]:
    """(median max_dd_full, fund count) over funds with at least `min_years` of history and a drawdown."""
    pool = funds[(pd.to_numeric(funds.years_of_history, errors="coerce") >= min_years)]
    dd = pd.to_numeric(pool.max_dd_full, errors="coerce").dropna()
    return (float(dd.median()) if len(dd) else float("nan")), len(dd)


def _day(iso) -> str | None:
    """'2020-03-23' -> '23 Mar 2020'; None for a missing date."""
    if iso is None or pd.isna(iso):
        return None
    d = pd.Timestamp(iso)
    return f"{d.day} {d:%b %Y}"


def drawdown_insights(funds: pd.DataFrame, category: str, min_years: float = MIN_YEARS) -> list[str]:
    """Up to two sentences: the category's median full-history max drawdown (funds with `min_years`+ of
    history), ending with DRAWDOWN_TAG (the page's one tag); then the fund with the deepest drawdown, its peak
    and trough, and whether and when it got back to its peak. No benchmark comparison.
    funds: scheme_name, max_dd_full, years_of_history, peak_date, trough_date, recovery_date,
    days_to_recover. A sentence with a missing number or date is dropped."""
    out = []
    med, n = _median_dd(funds, min_years)
    out.append(insight("{c}'s median full-history max drawdown was {m:pct} across {n:int} funds with {y:int}+ years "
                       "of history.", c=category, m=med, n=n, y=min_years))

    ranked = funds.assign(max_dd_full=pd.to_numeric(funds.max_dd_full, errors="coerce")).dropna(subset=["max_dd_full"])
    if not ranked.empty:
        w = order_funds(ranked).iloc[0]
        peak, trough, rec = _day(w.peak_date), _day(w.trough_date), _day(w.recovery_date)
        if peak and trough:
            head = "{f} fell furthest in {c}: {dd:pct} from its peak on {peak} to {trough}, "
            if rec:
                out.append(insight(head + "and was back at that peak on {rec}, {d:int} days later.", f=plan_type.tagged(w.get("scheme_code"), w.scheme_name),
                                   c=category, dd=w.max_dd_full, peak=peak, trough=trough, rec=rec,
                                   d=pd.to_numeric(w.days_to_recover, errors="coerce")))
            else:
                out.append(insight(head + "and is still below that peak.", f=plan_type.tagged(w.get("scheme_code"), w.scheme_name), c=category,
                                   dd=w.max_dd_full, peak=peak, trough=trough))
    return tag_once([(out[0], True), *((x, False) for x in out[1:])], DRAWDOWN_TAG)
