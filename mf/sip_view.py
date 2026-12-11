"""SIP page view logic (no Streamlit): per-category stats, fund-row selection, journey helpers, insight sentences."""
from __future__ import annotations

import math

import pandas as pd

import plan_type

from ui import insight, inr, tag_once


def category_sip_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Per category: median XIRR and fund count n (rows with a missing XIRR are dropped)."""
    out = df.dropna(subset=["xirr"]).groupby("category").xirr.agg(median="median", n="size")
    out["n"] = out["n"].astype(int)
    return out.reset_index()


def selected_scheme(rows, codes):
    """Scheme code of the selected table row (`rows`: the dataframe selection's row positions; `codes`:
    scheme codes in display order), or None when nothing (or an out-of-range row) is selected."""
    if not rows:
        return None
    i = rows[0]
    return codes[i] if 0 <= i < len(codes) else None


def rupee_ticks(hi: float, n: int = 4) -> tuple[list, list[str]]:
    """Round y-axis ticks from 0 to just above `hi` (about `n` steps of 1, 2 or 5 x 10^k), labelled ₹ Indian."""
    raw = hi / n if hi > 0 else 1
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    count = math.ceil(hi / step) if hi > 0 else 1
    vals = [int(step * i) if float(step * i).is_integer() else step * i for i in range(count + 1)]
    return vals, [inr(v) for v in vals]


def category_funds(rows: pd.DataFrame, category: str) -> pd.DataFrame:
    """One category's trailing-SIP rows, best XIRR first, with display_name: a name repeated within the
    category (e.g. two Sundaram Small Cap plans) gets its scheme code appended. A flagged fund's display_name (the
    table cell) starts with plan_type.MARKER; hover_name (the journey title) carries the full plan-type text."""
    sel = rows[rows.category == category].sort_values("xirr", ascending=False).reset_index(drop=True)
    dup = sel.scheme_name.duplicated(keep=False)
    display = sel.scheme_name.where(~dup, sel.scheme_name + " (" + sel.scheme_code.astype(str) + ")")
    return sel.assign(display_name=[plan_type.marked(c, n) for c, n in zip(sel.scheme_code, display)],
                      hover_name=[plan_type.tagged(c, n) for c, n in zip(sel.scheme_code, display)])


def sip_insights(stats: pd.DataFrame, category: str, day: int, horizon: int) -> list[str]:
    """Up to two sentences for the top of the SIP page, from category_sip_stats() output: the category with the
    highest median XIRR, then the selected category's median XIRR and fund count, on their own (no benchmark
    comparison). Sentences with a missing number are dropped. The page's one OVERSTATED_TAG ends the last one."""
    s = stats.dropna(subset=["median"]).set_index("category")
    if s.empty:
        return []
    lead = s["median"].idxmax()
    out = [(insight("{lead} had the highest median {h}-year SIP XIRR on day {d}: {m:pct} across {n:int} funds.",
                    lead=lead, h=horizon, d=day, m=s.at[lead, "median"], n=s.at[lead, "n"]), True)]
    if category in s.index:
        out.append((insight("{c}: median SIP XIRR {m:pct} across {n:int} funds.", c=category,
                            m=s.at[category, "median"], n=s.at[category, "n"]), True))
    return tag_once(out)
