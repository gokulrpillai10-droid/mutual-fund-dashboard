"""Rolling returns page logic (no Streamlit): fund order and preselection, the fund table and the sentences at
the top of the page. Row selection, preselected rows and the fund cap are shared (state.py)."""
from __future__ import annotations

import pandas as pd

import plan_type

from ui import OVERSTATED_TAG, insight, tag_once  # noqa: F401  (OVERSTATED_TAG: the page's one tag)

PRESELECT_N = 3   # funds drawn on first load per category (top by 3Y CAGR)
ROLL_MIN_FUNDS = 5   # months with fewer funds in the category band are hidden (noisy); SQL param and caption


def order_funds(funds: pd.DataFrame) -> pd.DataFrame:
    """Fund table rows best 3Y CAGR first, missing CAGR last; ties keep their input order. Index reset, so a
    table row number is a position in the result."""
    return funds.sort_values("cagr_3y", ascending=False, na_position="last", kind="mergesort").reset_index(drop=True)


def preselect(funds: pd.DataFrame, n: int = PRESELECT_N) -> list:
    """Scheme codes of the top `n` funds by 3Y CAGR (missing last); all of them when there are fewer."""
    return order_funds(funds).scheme_code.head(n).tolist()


def fund_table_style(funds: pd.DataFrame):
    """The fund table (Fund, 3Y CAGR, 5Y CAGR, Years of history) as a Styler: percentages to one decimal, years
    to one decimal, missing values as "—" (for HTML; Streamlit's grid draws null cells itself, so the page also
    passes placeholder=DASH). Numbers are coerced to float, so the grid sorts them by value."""
    def num(col):
        return pd.to_numeric(funds[col], errors="coerce").astype(float)
    table = pd.DataFrame({"Fund": funds.display_name, "3Y CAGR": num("cagr_3y"), "5Y CAGR": num("cagr_5y"),
                          "Years of history": num("years_of_history")})
    return table.style.format({"3Y CAGR": "{:.1%}", "5Y CAGR": "{:.1%}", "Years of history": "{:.1f}"}, na_rep="—")


def rolling_insights(cat_roll: pd.DataFrame, funds: pd.DataFrame, category: str) -> list[str]:
    """Up to two sentences: the category's latest median rolling 3Y CAGR (category_rolling_3y rows: month,
    median, n_schemes) and the best fund by 3Y CAGR (funds: scheme_name, cagr_3y). No benchmark comparison.
    The page's one OVERSTATED_TAG ends the median sentence. A sentence with a missing number is dropped."""
    out = []
    if not cat_roll.empty:
        last = cat_roll.sort_values("month").iloc[-1]
        out.append((insight("{c}'s median rolling 3-year CAGR was {m:pct} in {month}, across {n:int} funds.",
                            c=category, m=last["median"], n=last["n_schemes"],
                           month=f"{pd.Timestamp(last['month']):%b %Y}"), True))
    ranked = funds.dropna(subset=["cagr_3y"])
    if not ranked.empty:
        best = order_funds(ranked).iloc[0]
        out.append((insight("{f} has the highest 3-year CAGR in {c}: {x:pct}.", f=plan_type.tagged(best.get("scheme_code"), best.scheme_name), c=category,
                            x=best.cagr_3y), False))
    return tag_once(out)
