"""UI helpers: Indian-rupee formatting, KPI tiles, insight sentences.

Formatting logic is pure; only `kpi()` touches Streamlit (imported lazily) so tests need no app.
"""
from __future__ import annotations

import math
import string

DASH = "—"
FORMAT_KINDS = ("inr", "pct", "int", "ratio")  # specs accepted by fmt_value() and insight()
# The one short caveat tag a page may carry (at most one per page; the reasoning lives in Data notes, Caveats).
OVERSTATED_TAG = "Likely overstated: surviving funds only."                  # return medians (CAGR, XIRR)
DRAWDOWN_TAG = "Drawdowns likely understated: surviving funds only."          # drawdown medians (closed funds fell further)
MIXED_TAG = ("Surviving funds only: returns and Calmar likely overstated, drawdowns likely understated, "
             "volatility direction not established.")  # pages showing returns, drawdowns and Calmar (owner-approved text)
CAVEAT_TAGS = (OVERSTATED_TAG, DRAWDOWN_TAG, MIXED_TAG)


NO_BENCHMARK_LINE = ("No benchmark comparison is shown: the only benchmark in this data is the NIFTY 50 index funds, "
                    "not a total-return index.")


def show_no_benchmark_line() -> None:
    """Render the one line (a caption) saying why no comparison is shown, on each page that would carry one.
    Shown unless benchmark_view.comparisons_shown() (never true in this build)."""
    import streamlit as st
    from benchmark_view import comparisons_shown
    if not comparisons_shown():
        st.caption(NO_BENCHMARK_LINE)


def _missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def _group_indian(digits: str) -> str:
    """'12345678' -> '1,23,45,678': last three digits, then groups of two."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def inr(x, decimals: int = 0) -> str:
    """Rupee amount with Indian digit grouping: 100000 -> '₹1,00,000'; -1234 -> '-₹1,234'; None/NaN -> '—'."""
    if _missing(x):
        return DASH
    text = f"{abs(x):.{decimals}f}"
    whole, _, frac = text.partition(".")
    sign = "-" if x < 0 and float(text) != 0 else ""
    return f"{sign}₹{_group_indian(whole)}" + (f".{frac}" if frac else "")


def fmt_value(x, kind: str = "inr") -> str:
    """Format a number for display: kind 'inr' (₹ Indian grouping), 'pct' (decimal -> 1dp %), 'int', 'ratio'
    (2dp, e.g. Calmar)."""
    if kind not in FORMAT_KINDS:
        raise ValueError(f"unknown format kind {kind!r}")
    if _missing(x):
        return DASH
    if kind == "inr":
        return inr(x)
    if kind == "pct":
        return f"{x:.1%}"
    if kind == "ratio":
        return f"{x:.2f}"
    return f"{x:,.0f}"  # "int"


class _InsightFormatter(string.Formatter):
    def format_field(self, value, format_spec):
        if format_spec in FORMAT_KINDS:
            if _missing(value):
                raise _MissingValue
            return fmt_value(value, format_spec)
        return super().format_field(value, format_spec)


class _MissingValue(Exception):
    pass


def insight(template: str, **values) -> str | None:
    """Fill a sentence template; fields use specs {x:pct}, {amt:inr}, {n:int}, {r:ratio}.

    Returns None if any formatted number is None/NaN, so the caller drops the sentence
    rather than showing a placeholder in prose.
    """
    try:
        return _InsightFormatter().format(template, **values)
    except _MissingValue:
        return None


def tag_once(sentences, tag: str = OVERSTATED_TAG) -> list[str]:
    """Page sentences with the one caveat tag. `sentences`: (text or None, takes_tag) pairs in display order.
    None texts (a sentence dropped for a missing number) are removed, and `tag` is appended to the last kept
    sentence that takes a tag, so a page never shows it twice."""
    kept = [(s, t) for s, t in sentences if s]
    last = max((i for i, (_, t) in enumerate(kept) if t), default=None)
    return [f"{s} {tag}" if i == last else s for i, (s, _) in enumerate(kept)]


_SIDEBAR_RADIO = '[data-testid="stSidebar"] [data-testid="stRadioOption"]'


def sidebar_nav_css() -> str:
    """Style tag for the sidebar page radio: labels semibold, selected page bold.

    Weight only; the selected dot's colour comes from config.toml [theme.sidebar] primaryColor.
    Selectors checked in the browser on Streamlit 1.68: each option is
    label[data-testid="stRadioOption"] with data-selected="true" on the chosen one. Scoped to the
    sidebar so main-page widgets are untouched.
    """
    return (
        "<style>"
        f"{_SIDEBAR_RADIO} p {{ font-weight: 600; }}"
        f'{_SIDEBAR_RADIO}[data-selected="true"] p {{ font-weight: 700; }}'
        "</style>"
    )


NARROW_MAX_PX = 640   # Streamlit's mobile breakpoint: at or below this the sidebar is an overlay


def narrow_css() -> str:
    """Style tag: the scroll hint under wide tables (containers keyed scroll_hint_*) is hidden by default and
    shown only on narrow windows."""
    return (
        "<style>"
        '[class*="st-key-scroll_hint"] { display: none; }'
        f"@media (max-width: {NARROW_MAX_PX}px) {{"
        ' [class*="st-key-scroll_hint"] { display: block; }'
        "}</style>"
    )


def sidebar_autoclose_js() -> str:
    """Script (run through st.html(unsafe_allow_javascript=True)): after a page is chosen in the sidebar on a
    narrow window, press the sidebar's collapse button so the overlay does not cover the page. One delegated
    listener, installed once (the script runs again with every rerun of the page that carries it)."""
    return (
        "(function () {"
        " if (window.__mfNavClose) { return; }"
        " window.__mfNavClose = true;"
        " document.addEventListener('click', function (e) {"
        f" if (window.innerWidth > {NARROW_MAX_PX}) {{ return; }}"
        " var t = e.target && e.target.closest ? e.target.closest('[data-testid=\"stSidebar\"] "
        "[data-testid=\"stRadioOption\"]') : null;"
        " if (!t) { return; }"
        " setTimeout(function () {"
        " var b = document.querySelector('[data-testid=\"stSidebarCollapseButton\"] button')"
        " || document.querySelector('[data-testid=\"stSidebarCollapseButton\"]');"
        " if (b) { b.click(); } }, 150);"
        " }, true);"
        "})();"
    )


def kpi(label: str, value, kind: str = "inr", help: str | None = None, delta: str | None = None) -> None:
    """Render one KPI tile (st.metric) with the value formatted by `fmt_value`."""
    import streamlit as st
    st.metric(label, fmt_value(value, kind), delta=delta, help=help, border=True)
