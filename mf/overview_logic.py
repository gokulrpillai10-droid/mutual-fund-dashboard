"""Overview page logic (no Streamlit): the insight sentences at the top of the page."""
from __future__ import annotations

import pandas as pd

from ui import MIXED_TAG, OVERSTATED_TAG, insight, tag_once  # noqa: F401  (the page's one caveat tag is MIXED_TAG)


def overview_insights(summary: pd.DataFrame, selected) -> list[str]:
    """One or two sentences from category_summary rows (category, n_schemes, median_5y, median_max_dd_5y):
    the category with the highest median 5Y CAGR, then the selected category's median 5Y CAGR and median 5Y
    max drawdown, on their own (no benchmark comparison). The last one ends with MIXED_TAG (the page's one tag: CAGR and drawdown are biased in opposite directions).
    A sentence with a missing number is dropped (never "nan"); with no usable row there are none."""
    usable = summary.dropna(subset=["median_5y"]).set_index("category")
    if usable.empty:
        return []
    lead = usable["median_5y"].idxmax()
    out = [insight("{lead} had the highest median 5-year CAGR: {m:pct} across {n:int} funds.",
                   lead=lead, m=usable.at[lead, "median_5y"], n=usable.at[lead, "n_schemes"])]
    by_cat = summary.set_index("category")
    if selected in by_cat.index:
        out.append(insight("{c}: median 5-year CAGR {m:pct} and median 5-year max drawdown {d:pct} across {n:int} "
                           "funds.", c=selected, m=by_cat.at[selected, "median_5y"],
                           d=by_cat.at[selected, "median_max_dd_5y"], n=by_cat.at[selected, "n_schemes"]))
    return tag_once([(x, True) for x in out], MIXED_TAG)
