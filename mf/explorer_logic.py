"""Scheme explorer page logic (no Streamlit): filtering, the top Calmar funds, one fund's detail figures,
click and row selection to a scheme code, and the sentences at the top of the page."""
from __future__ import annotations

import pandas as pd

import plan_type

from state import CATEGORY_MIN_YEARS
from ui import MIXED_TAG, insight, tag_once

TOP_N = 10   # rows of the top Calmar table
MIN_YEARS_MIN, MIN_YEARS_MAX = 0.0, 12.0   # the min-years slider's range (history starts Jan 2013)
MIN_YEARS_STEP = 0.5
MIN_YEARS_DEFAULT = float(CATEGORY_MIN_YEARS)   # as category_summary: funds with 5Y figures
CALMAR_CAVEAT_CATEGORY = "Corporate Bond"   # shallow drawdowns put it top on Calmar (a stated limitation)


def filter_funds(summary: pd.DataFrame, categories, min_years: float) -> pd.DataFrame:
    """Funds of `categories` with at least `min_years` of history (missing years excluded); index reset."""
    years = pd.to_numeric(summary.years_of_history, errors="coerce")
    keep = summary.category.isin(list(categories)) & (years >= min_years)
    return summary[keep].reset_index(drop=True)


def top_calmar(funds: pd.DataFrame, n: int = TOP_N) -> pd.DataFrame:
    """The `n` funds with the highest calmar_5y, best first; missing Calmar excluded, ties in input order."""
    ranked = funds.assign(calmar_5y=pd.to_numeric(funds.calmar_5y, errors="coerce")).dropna(subset=["calmar_5y"])
    return ranked.sort_values("calmar_5y", ascending=False, kind="mergesort").head(n).reset_index(drop=True)


# (tile label, scheme_summary column, ui format kind) of the detail panel, in display order
DETAIL_TILES = (("5Y CAGR", "cagr_5y", "pct"), ("Volatility (3Y)", "vol_3y", "pct"),
                ("Max DD (5Y)", "max_dd_5y", "pct"), ("Calmar (5Y)", "calmar_5y", "ratio"))


def as_float(x):
    """A float, or None for a missing or non-numeric value (tiles, sentences and scatter customdata)."""
    x = pd.to_numeric(x, errors="coerce")
    return None if pd.isna(x) else float(x)


def fund_detail(row) -> dict:
    """{tile label: value} for one scheme_summary row (DETAIL_TILES order); missing values are None."""
    return {label: as_float(row.get(col)) for label, col, _ in DETAIL_TILES}


# --- scatter: hover fields and customdata from one list ---------------------------------------------------

# (scheme_summary column, hover label, d3 format) after the scheme code in each point's customdata
HOVER_FIELDS = (("calmar_5y", "Calmar (5Y)", ".2f"), ("max_dd_5y", "Max DD (5Y)", ".1%"),
                ("years_of_history", "Years of history", ".1f"))


def scatter_customdata(funds: pd.DataFrame) -> list[list]:
    """One row per fund: [scheme code, *HOVER_FIELDS values]; missing values are None (null in the spec)."""
    return [[int(r["scheme_code"]), *(as_float(r[col]) for col, _, _ in HOVER_FIELDS)] for _, r in funds.iterrows()]


def scatter_hovertemplate(category: str) -> str:
    """Hover of one category's trace: fund name (hovertext), category, 5Y CAGR (y), volatility (x), then
    HOVER_FIELDS read from customdata[1:] in the same order scatter_customdata writes them."""
    extra = "".join(f"<br>{label} %{{customdata[{i}]:{fmt}}}" for i, (_, label, fmt) in enumerate(HOVER_FIELDS, 1))
    return f"%{{hovertext}}<br>{category}<br>5Y CAGR %{{y:.1%}}<br>Volatility (3Y) %{{x:.1%}}{extra}<extra></extra>"


# --- selection --------------------------------------------------------------------------------------------
# Rule: the selected fund is the most recent pick from either source. A scatter click sets it (an empty click
# clears it); the top-10 table sets it only on a change of its own selection (next_fund), so a later dot
# click is not overridden by a row that is still ticked.

def _code(x):
    """An int scheme code, or None."""
    try:
        return None if x is None or pd.isna(x) else int(x)
    except (TypeError, ValueError):
        return None


def fund_from_click(payload):
    """Scheme code of the first clicked scatter point (customdata[0]); None for an empty or codeless event."""
    for point in ((payload or {}).get("selection") or {}).get("points") or []:
        cd = point.get("customdata")
        code = _code(cd[0]) if isinstance(cd, (list, tuple)) and cd else None
        if code is not None:
            return code
    return None


def fund_from_rows(rows, codes):
    """Scheme code of the first selected table row (a position in `codes`); None if none or out of range."""
    rows = [r for r in rows if 0 <= r < len(codes)]
    return _code(codes[rows[0]]) if rows else None


def next_fund(current, pick, last_pick):
    """The selected fund after a run in which the table's own pick is `pick` (last run: `last_pick`):
    `pick` when the table selection changed (None = the row was deselected), else `current` unchanged."""
    return pick if pick != last_pick else current


def highlight_plan(trace_codes, fund) -> list:
    """Per scatter trace, the point indices to draw as selected for `fund`: the list (empty for the traces that do
    not hold it) when some trace holds it, else None for every trace (no selection: nothing is dimmed).
    `trace_codes`: per trace, the scheme codes of its points in order. The selected fund is the one the detail
    panel shows, so the highlight follows a dot click, a table pick and the first load alike."""
    code = _code(fund)
    plan = [[i for i, c in enumerate(codes) if _code(c) == code] for codes in trace_codes]
    return plan if code is not None and any(plan) else [None] * len(plan)


def seed_categories(choice, shared, valid) -> list:
    """Value of the explorer's category pills on a run: the user's own `choice` once they have changed the
    pills (None = never touched; an empty list is a choice), else just the `shared` category. Unknown
    categories are dropped."""
    valid = list(valid)
    picked = [shared] if choice is None else list(choice)
    return [c for c in picked if c in valid]


# --- sentences -------------------------------------------------------------------------------------------

def _and(items) -> str:
    """['A'] -> 'A'; ['A', 'B', 'C'] -> 'A, B and C'."""
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _years(y: float) -> str:
    """5.0 -> '5'; 2.5 -> '2.5'."""
    return f"{y:g}"


def explorer_insights(funds: pd.DataFrame, categories, min_years: float) -> list[str]:
    """Up to three sentences: how many funds pass the filters; the top Calmar fund with its 5Y CAGR and 5Y max
    drawdown; and, when CALMAR_CAVEAT_CATEGORY is in the filter, why it ranks high on Calmar. The Calmar sentence (the one with figures) ends
    with ui.MIXED_TAG (the page's one tag: it shows CAGR and drawdown, biased in opposite directions). Empty `funds` gives no sentences; a
    sentence with a missing number is dropped."""
    if funds.empty:
        return []
    n = len(funds)
    count = "{n:int} fund in {c}" if n == 1 else "{n:int} funds in {c}"
    if min_years > 0:
        count += " has" if n == 1 else " have"
        count += " at least {y} years of history"
    out = [(insight(count + ".", n=n, c=_and(categories), y=_years(min_years)), False)]

    top = top_calmar(funds, 1)
    if not top.empty:
        t = top.iloc[0]
        out.append((insight("{f} has the highest Calmar ratio here, {r:ratio}: a {c:pct} 5-year CAGR against a "
                           "{dd:pct} maximum drawdown in the last 5 years.", f=plan_type.tagged(t.get("scheme_code"), t.scheme_name), r=as_float(t.calmar_5y),
                           c=as_float(t.cagr_5y), dd=as_float(t.max_dd_5y)), True))
    if CALMAR_CAVEAT_CATEGORY in categories:
        out.append((f"Calmar favours shallow drawdowns, so {CALMAR_CAVEAT_CATEGORY} funds rank high on it; "
                    "compare equity categories on their own.", False))
    return tag_once(out, MIXED_TAG)
