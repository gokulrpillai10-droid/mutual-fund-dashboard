"""Funds whose plan type (Direct Growth versus an IDCW series labelled Growth) is not proven by a document.

The codes live in ONE committed file, data/plan_type_unverified.csv (scheme_code, note), read at runtime. A code absent
from the file shows no label. Streamlit-free. Selection and sorting stay by scheme_code and the stored scheme_name;
only the displayed text carries the marker.

Two forms of the disclosure (owner decision 2026-12-10): MARKER ("† ") at the START of the name in every table name
cell and chart end label (it survives a cut at the end of a long name), and the full SUFFIX text in hover names, the
Explorer detail header, the SIP journey title and the page sentences. Every page that can show a MARKER also shows
FOOTNOTE under that table or chart (`show_footnote`), only when a flagged fund is displayed there.
"""
from __future__ import annotations

import csv
from pathlib import Path

FILE = Path(__file__).parent / "data" / "plan_type_unverified.csv"
MARKER = "† "                                  # the short disclosure, at the start of a name (tables, chart end labels)
SUFFIX = " (plan type unverified)"             # the full text (hover, detail header, journey title, sentences)
FOOTNOTE = ("† Plan type unverified: no document with the ISIN confirms this is the Direct Growth plan. "
            "See Data notes.")


def load(path=None) -> dict[int, str]:
    """{scheme_code: note} from the file; a missing or unreadable file means no flagged fund."""
    try:
        with open(path or FILE, newline="") as f:
            return {int(r["scheme_code"]): (r.get("note") or "").strip() for r in csv.DictReader(f)
                    if (r.get("scheme_code") or "").strip().isdigit()}
    except (OSError, KeyError):
        return {}


def is_unverified(code, path=None) -> bool:
    try:
        return int(code) in load(path)
    except (TypeError, ValueError):
        return False


def tagged(code, name: str, path=None) -> str:
    """`name` with the plan-type suffix when `code` is flagged."""
    return name + SUFFIX if is_unverified(code, path) else name


def marked(code, name: str, path=None) -> str:
    """`name` with the start marker when `code` is flagged (table cells, chart end labels)."""
    return MARKER + name if is_unverified(code, path) else name


def any_flagged(codes, path=None) -> bool:
    flagged = load(path)
    out = False
    for c in codes:
        try:
            out = out or int(c) in flagged
        except (TypeError, ValueError):
            pass
    return out


def footnote(codes, path=None) -> str | None:
    """FOOTNOTE when any of `codes` is flagged, else None."""
    return FOOTNOTE if any_flagged(codes, path) else None


def show_footnote(codes) -> None:
    """Render the footnote (a caption) under a table or chart that shows `codes`, only if one of them is flagged."""
    text = footnote(codes)
    if text:
        import streamlit as st
        st.caption(text)
