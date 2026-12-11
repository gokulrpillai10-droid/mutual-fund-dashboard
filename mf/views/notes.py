"""Data notes: sources, universe, cleaning rules, metric definitions, SIP method, caveats and the cleaning log.

The full reasoning behind every caveat lives here; the other pages carry at most one short tag each.
The cleaning thresholds and trading-day count are quoted from rules.py. The app is read-only and never imports
pipeline code; tests/test_rules.py parses src/metrics.py as text and fails if rules.py drifts from it.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

import plan_type
import rules
from data import q
from state import CATEGORY_MIN_YEARS, INDEX_CATEGORY
from table_ui import pinned_config, scroll_hint
from ui import DASH

SECTIONS = ("Data sources", "Universe", "Cleaning rules", "Metric definitions", "SIP returns", "Caveats",
            "Cleaning log")
CALMAR_CAVEAT_CATEGORY = "Corporate Bond"
ACTION_CHAR_PX = 7.5       # px per character of the cleaning-log Action text (14px sans-serif, with margin)
ACTION_MIN_PX = 120
RECORD = Path(__file__).resolve().parent.parent / "data" / "release_record.json"  # also read by src/check_audit.py


def load_record(path=None) -> dict:
    """The release record (data/release_record.json); an unreadable file reads as an empty record."""
    try:
        rec = json.loads(Path(path or RECORD).read_text())
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) else {}


def release_lines(record: dict) -> list[str]:
    """Markdown bullets for Caveats. The 3-year-returns fact always shows; the release status and the accepted
    items only once the owner has approved the record (approved is true)."""
    out = []
    t = (record.get("facts") or {}).get("three_year_returns") or {}
    if isinstance(t.get("verified"), int) and isinstance(t.get("sample"), int):
        out.append(f"3-year returns: {t['verified']} of {t['sample']} sample funds verified against factsheets.")
    if record.get("approved") is True:
        out.append(f"Release status: {record.get('status', '')}.")
        for it in record.get("items") or []:
            if it.get("accepted") is True and it.get("check") != "three_year_returns":  # never acceptable
                kind = "Accepted limitation" if it.get("check") == "e2e_browser" else "Accepted risk"
                out.append(f"{kind}: {it.get('summary', '')}. {it.get('reason', '')}")
    return out


def plan_type_lines() -> list[str]:
    """Funds whose plan type is unverified (data/plan_type_unverified.csv), by scheme name from the data."""
    codes = plan_type.load()
    if not codes:
        return []
    names = q(f"SELECT scheme_code, scheme_name FROM dim_scheme WHERE scheme_code IN ({','.join('?' * len(codes))})",
              tuple(codes))
    return [f"{r.scheme_name} ({r.scheme_code})" for r in names.sort_values("scheme_name").itertuples()]


def _sources() -> None:
    meta = q("SELECT COUNT(*) AS n, (SELECT MAX(date) FROM drawdown_daily) AS last FROM dim_scheme").iloc[0]
    st.markdown(
        "- The scheme list and categories come from the AMFI NAV file.\n"
        "- Daily NAV history comes from mfapi.in, which mirrors AMFI and lags it by about a day.\n"
        f"- The data holds {int(meta.n)} schemes, with NAV history to {meta['last']}.")


def _universe() -> None:
    counts = q("SELECT category, COUNT(*) AS n FROM dim_scheme GROUP BY category ORDER BY n DESC, category")
    cats = ", ".join(f"{r.category} ({r.n})" for r in counts.itertuples())
    st.markdown(
        "Only Direct plans with the Growth option are included; IDCW and dividend options are left out, "
        "because payouts would show up as false drawdowns.\n\n"
        f"Categories and fund counts: {cats}.\n\n"
        f"{INDEX_CATEGORY} means plain NIFTY 50 trackers only. Next 50, equal-weight, factor, arbitrage, midcap "
        "and smallcap index funds are excluded.")
    unverified = plan_type_lines()
    if unverified:
        st.markdown("Plan type unverified: no document with the ISIN confirms that these funds are the Direct Growth "
                    "plan rather than an IDCW series labelled Growth. They were kept by the higher-NAV rule and are "
                    "marked with a dagger in every table and chart: " + "; ".join(unverified) + ".")


def _cleaning_rules() -> None:
    spike, brk = f"{rules.SPIKE:.0%}", f"{rules.BREAK:.0%}"
    st.markdown(
        "The raw NAV data is never modified; cleaning happens on a copy.\n"
        f"- R1, spike: a one-day move of more than {spike} that reverses the next day by more than {brk} the "
        "other way. The spike row is dropped.\n"
        f"- R2, break: a one-day fall of more than {brk} that does not reverse. All history before the last such "
        "break is discarded.\n"
        f"- R2 reversed: a fall of more than {brk} that rebounds by more than {brk} the next day. The data is "
        "kept and the dip is logged.\n"
        "- R3: rows with a NAV of zero or below are removed when the data is loaded.")


def _metrics() -> None:
    st.markdown(
        "- Rolling return: NAV on a date divided by the NAV on the last day on or before that date minus N "
        "calendar years. 1Y is an absolute return; 3Y and 5Y are CAGR.\n"
        f"- Volatility: standard deviation of daily NAV changes times the square root of {rules.TRADING_DAYS}, over "
        "the trailing 3 years.\n"
        "- Max drawdown: the lowest NAV relative to its running peak. The 5Y figure uses the trailing 5 years, "
        "rebased to their own peak; the full figure uses the whole cleaned history.\n"
        "- Calmar: 5Y CAGR divided by the size of the 5Y max drawdown. No risk-free rate is used, so there is no "
        "Sharpe ratio.\n"
        "- Index benchmark: switched off. Comparing a category with the median 3Y CAGR of "
        f"{INDEX_CATEGORY} funds with {CATEGORY_MIN_YEARS}+ years of history is not shown on any page, because "
        "that is the only benchmark in this data and it is not a total-return index. The same applies to "
        "share-of-funds-above-the-index figures and to index lines on the charts.")


def _sip() -> None:
    st.markdown(
        "XIRR is the annualised return that accounts for when each instalment was paid. Every instalment and the "
        "final value are dated cash flows, and XIRR is the rate that brings them to zero (day count act/365). It "
        "does not depend on the instalment amount.\n\n"
        "A SIP puts in one instalment on the chosen day of each month. If that day has no NAV, the next NAV date "
        "is used. If a data gap pushes an instalment into the next month, the whole SIP window is excluded. A "
        "fund counts only if its cleaned history covers the first scheduled instalment. The trailing SIP is "
        "valued at the fund's latest NAV.\n\n"
        "There is no SIP CAGR, because CAGR assumes a single lump sum invested on day one. A SIP's money goes in "
        "month by month, so each instalment is invested for a different length of time, and XIRR handles that.")


def _caveats() -> None:
    st.markdown(
        "- Survivors only: closed or merged funds are missing, and they were typically the weaker ones. Return "
        "figures (CAGR, rolling returns, SIP XIRR) and Calmar are likely overstated, maximum drawdowns are likely "
        "understated, and no direction is established for volatility. The direction is expected, not measured "
        "here, because the database holds surviving funds only.\n"
        f"- No benchmark comparison is shown. The only benchmark in this data is {INDEX_CATEGORY} funds after "
        "their costs, not a TRI series, so every comparison with it is switched off until a total-return "
        "benchmark is configured.\n"
        "- A trailing figure rests on a single start date, so the SIP page leads with rolling SIPs ending in "
        "every month.\n"
        f"- Category summaries use funds with {CATEGORY_MIN_YEARS}+ years of history, so newer funds appear "
        "only in the fund-level views.\n"
        f"- {CALMAR_CAVEAT_CATEGORY} ranks first on Calmar because its drawdowns are shallow. Compare equity "
        "categories separately.\n"
        "- Growth plans only. Returns are NAV-based, pre-tax and before exit load.")
    extra = release_lines(load_record())
    if extra:
        st.markdown("\n".join(f"- {x}" for x in extra))


def _cleaning_log() -> None:
    st.markdown("Actions applied to the raw NAV series, plus reversing dips that were kept.")
    log = q("""SELECT c.scheme_code AS code, COALESCE(d.scheme_name, CAST(c.scheme_code AS TEXT)) AS "Fund", c.rule AS "Rule",
                      c.date AS "Date", c.nav AS "NAV", c.action AS "Action"
               FROM cleaning_log c LEFT JOIN dim_scheme d USING (scheme_code)
               ORDER BY "Fund", "Date" """)
    log_codes = log["code"].tolist()
    log["Fund"] = [plan_type.marked(c, n) for c, n in zip(log["code"], log["Fund"])]
    log = log.drop(columns="code")
    log["NAV"] = pd.to_numeric(log["NAV"], errors="coerce")
    # The Action text is long: give its column the pixels its longest text needs (the grid cuts text off).
    action_px = max(ACTION_MIN_PX, int(log["Action"].astype(str).str.len().max() * ACTION_CHAR_PX) + 24)
    st.dataframe(log.style.format({"NAV": "{:.2f}"}, na_rep=DASH), width="stretch", hide_index=True,
                 placeholder=DASH, column_config={**pinned_config(log.columns, "Fund"),
                                "Action": st.column_config.TextColumn(width=action_px)})
    scroll_hint("notes")
    plan_type.show_footnote(log_codes)


def render() -> None:
    st.header("Data notes")
    for title, body in zip(SECTIONS, (_sources, _universe, _cleaning_rules, _metrics, _sip, _caveats,
                                      _cleaning_log)):
        st.subheader(title)
        body()
