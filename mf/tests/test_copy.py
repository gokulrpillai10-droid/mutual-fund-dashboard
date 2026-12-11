"""Copy rules: no machine-sounding wording on any page, and at most one caveat tag per page.

BANNED_WORDS and the patterns in banned_hits() mirror the "Banned wording" section of
the project's UI checklist (not included in this repository). The scanner runs on visible strings only (what AppTest exposes), so code
identifiers such as ui.insight() never reach it.
"""
from __future__ import annotations

import html
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))
APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"
PAGES = ["Overview", "Rolling returns", "Drawdown", "Scheme explorer", "SIP returns", "Data notes"]

BANNED_WORDS = ("insight", "insights", "explore", "dive into", "delve", "leverage", "unlock", "seamless",
                "seamlessly", "robust", "comprehensive")

_WORDS = re.compile(r"\b(" + "|".join(re.escape(w) for w in BANNED_WORDS) + r")\b", re.IGNORECASE)
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
# A bold label that opens a paragraph or list item and is followed by a colon or a dash: "**Label:** text",
# "**Label**: text", "**Label** - text". Bold headings used on the pages ("**Funds.** Select rows...",
# "**Name**, Category", "**Category: title of the chart**") do not match.
_BOLD_LEAD = re.compile(r"^\s*(?:(?:[-*+]|\d+\.)\s+)?\*\*[^*\n]+(?:\*\*:|:\*\*|\*\*\s+[-\u2013\u2014]\s)",
                        re.MULTILINE)
_BACK_TO_BACK = re.compile(r"\)\s?\(")


def _nested_bracket(text: str) -> bool:
    depth = 0
    for ch in text:
        if ch == "(":
            if depth:
                return True
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
    return False


def banned_hits(text: str) -> list[str]:
    """Every banned word or pattern found in one visible string (empty list: clean)."""
    hits = [f"word {m.group(0)!r}" for m in _WORDS.finditer(text)]
    if "·" in text:
        hits.append("middle-dot separator")
    if "!" in text:
        hits.append("exclamation mark")
    if _EMOJI.search(text):
        hits.append("emoji")
    if _BOLD_LEAD.search(text):
        hits.append("bold lead-in")
    if _nested_bracket(text) or _BACK_TO_BACK.search(text):
        hits.append("stacked brackets")
    return hits


# --- the scanner itself ---

@pytest.mark.parametrize("text", [
    "Small Cap insights for you.", "Let us explore the data.", "Dive into returns.", "A ROBUST method.",
    "Returns · Drawdown · SIP", "Up 20%!", "Rolling returns \U0001F4C8", "- **Survivorship bias:** missing funds.",
    "- **Benchmark**: index funds.", "Median 12% (a (rough) guess).", "Median (5Y) (survivors only).",
    "Median (5Y)(survivors only).", "Seamlessly unlock leverage.",
    "**Survivorship bias:** missing funds.", "**Benchmark**: index funds.", "**Benchmark** - index funds.",
    "Intro line.\n\n**Note:** more text.",
])
def test_scanner_flags_planted_banned_wording(text):
    assert banned_hits(text), text


@pytest.mark.parametrize("text", [
    "Scheme explorer", "Beats index 80% (56–93%, n=20)", "Text column",
    "**Median 5-year CAGR by category.** Click a bar to select a category.", "- Growth plans only.",
    "**Funds.** Select rows to draw them on the chart.", "**Top 10 by Calmar ratio.** Select a row for its detail.",
    "**Some Fund**, Flexi Cap", "**Flexi Cap: rolling 3-year CAGR, median and middle 50% of funds**",
    "**Fall from the previous peak, full history**", "Plain text with a - dash and a: colon.",
    "Mid Cap's median 5-year SIP beat the Index Fund median in 85 of 107 months. Likely overstated: surviving funds only.",
])
def test_scanner_passes_plain_wording(text):
    assert banned_hits(text) == [], text


def test_scanner_reads_dataframe_cells_and_plotly_trace_text():
    import pandas as pd
    df = pd.DataFrame({"Action": ["we leverage this", "ok"]}, index=["Fund A", "Fund B"])
    assert any(banned_hits(t) for t in _df_strings(df))
    assert not any(banned_hits(t) for t in _df_strings(df.assign(Action=["fine", "ok"])))
    for key, value in (("name", "Seamless median"), ("text", ["ok", "Robust 12%"]), ("hovertext", ["Unlock"]),
                       ("hovertemplate", "Comprehensive %{y}<extra></extra>")):
        spec = {"data": [{key: value}], "layout": {}}
        assert any(banned_hits(t) for t in _plotly_strings(spec)), key
    spec = {"data": [], "layout": {"annotations": [{"text": "Delve!"}], "xaxis": {"ticktext": ["a", "Explore"]}}}
    assert len([t for t in _plotly_strings(spec) if banned_hits(t)]) == 2


def test_scanner_names_what_it_found():
    assert banned_hits("Explore · insights") == ["word 'Explore'", "word 'insights'", "middle-dot separator"]


# --- every visible string on every page ---

def _db(sql, params=()):
    with sqlite3.connect(DB) as con:
        return con.execute(sql, params).fetchall()


def _title_text(part) -> str | None:
    title = part.get("title") if isinstance(part, dict) else None
    return title.get("text") if isinstance(title, dict) else title


def _flat(value) -> list[str]:
    """Strings in a str or a (nested) list of str; anything else ignored."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [t for v in value for t in _flat(v)]
    return []


def _plotly_strings(spec: dict) -> list[str]:
    """Titles, axis titles and tick text, annotations, and per trace: name, text on bars or markers, hover text
    and hover templates."""
    layout = spec.get("layout", {})
    out = []
    axes = [layout.get(k, {}) for k in layout if k.startswith(("xaxis", "yaxis"))]
    for part in [layout, *axes]:
        out += _flat(_title_text(part))
    for axis in axes:
        out += _flat(axis.get("ticktext"))
    out += [t for a in layout.get("annotations", []) for t in _flat(a.get("text"))]
    for trace in spec.get("data", []):
        for key in ("name", "text", "hovertext", "hovertemplate"):
            out += _flat(trace.get(key))
    return out


def _df_strings(df) -> list[str]:
    """Column names, index labels and every string cell of a table."""
    out = [str(c) for c in df.columns] + [str(i) for i in df.index if isinstance(i, str)]
    for col in df.columns:
        out += [v for v in df[col] if isinstance(v, str)]
    return out


# Element types the scanner reads, and layout-only types that carry no text. A page rendering any other type
# fails test_every_rendered_element_type_is_scanned until the scanner learns it.
TEXT_TYPES = ("title", "header", "subheader", "markdown", "caption", "text", "code", "latex", "info", "warning",
              "success", "error", "exception")
WIDGET_TYPES = ("button_group", "slider", "radio", "number_input", "selectbox", "multiselect", "toggle", "checkbox",
                "text_input", "text_area", "date_input", "button", "select_slider")
LABELLED_BLOCKS = ("expander", "tab")
OTHER_SCANNED = ("metric", "dataframe", "plotly_chart")
LAYOUT_ONLY = ("main", "sidebar", "flex_container", "column", "tabs", "divider", "empty", "form", "fragment")
SCANNED_TYPES = {*TEXT_TYPES, "html", *WIDGET_TYPES, *LABELLED_BLOCKS, *OTHER_SCANNED}


def html_visible_text(body: str) -> str:
    """Text a viewer can read in an st.html body: script and style elements dropped, tags stripped."""
    body = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", body)
    body = re.sub(r"(?s)<[^>]*>", " ", body)
    return html.unescape(" ".join(body.split()))


def _walk(node):
    yield node
    for child in (getattr(node, "children", None) or {}).values():
        yield from _walk(child)


def element_types(at) -> set[str]:
    return {n.type for root in (at.main, at.sidebar) for n in _walk(root)}


def visible_strings(at) -> list[str]:
    """Every string a viewer can read in the main area and the sidebar (style tags excluded)."""
    out = []
    for root in (at.main, at.sidebar):
        for n in _walk(root):
            kind = n.type
            if kind in TEXT_TYPES:
                for attr in ("value", "message"):
                    v = getattr(n, attr, None)
                    if isinstance(v, str) and not v.startswith("<style"):
                        out.append(v)
            elif kind == "html":
                out.append(html_visible_text(str(getattr(n, "value", "") or "")))
            elif kind in WIDGET_TYPES or kind in LABELLED_BLOCKS:
                out.append(str(getattr(n, "label", "") or ""))
                out += [str(o) for o in (getattr(n, "options", None) or [])]
            elif kind == "metric":
                out += [n.label, str(n.value), str(getattr(n, "delta", "") or "")]
            elif kind == "dataframe":
                out += _df_strings(n.value)
            elif kind == "plotly_chart":
                out += _plotly_strings(json.loads(n.proto.spec))
    return [t for t in out if t]


def _page(name, setup=None):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(name).run()
    if setup:
        setup(at)
        at.run()
    assert len(at.exception) == 0, list(at.exception)
    return at


def _explorer_pick(at):
    code = _db("""SELECT scheme_code FROM scheme_summary WHERE category = 'Flexi Cap' AND years_of_history >= 5
                  AND calmar_5y IS NOT NULL ORDER BY calmar_5y DESC LIMIT 1""")[0][0]
    at.session_state["explorer_fund"] = code


def _sip_pick(at):
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": [0], "columns": [], "cells": []}}


STATES = [(p, None) for p in PAGES] + [("Scheme explorer", _explorer_pick), ("SIP returns", _sip_pick)]


@pytest.fixture(scope="module")
def _apps():
    """{(page, state): AppTest} for the six default pages plus the Explorer and SIP selection states."""
    return {(page, setup.__name__ if setup else "default"): _page(page, setup) for page, setup in STATES}


@pytest.fixture(scope="module")
def rendered(_apps):
    return {key: visible_strings(at) for key, at in _apps.items()}


@pytest.fixture(scope="module")
def rendered_types(_apps):
    return set().union(*(element_types(at) for at in _apps.values()))


def test_selection_states_include_the_detail_panels(rendered):
    assert any("Volatility (3Y)" == s for s in rendered[("Scheme explorer", "_explorer_pick")])
    assert any(s == "SIP journey" for s in rendered[("SIP returns", "_sip_pick")])


def test_no_page_shows_banned_wording(rendered):
    found = {key: {s: banned_hits(s)} for key, strings in rendered.items() for s in strings if banned_hits(s)}
    assert found == {}


# --- one caveat tag per page ---

def test_each_page_carries_at_most_one_caveat_tag(rendered):
    from ui import CAVEAT_TAGS
    for key, strings in rendered.items():
        text = " ".join(strings)
        assert sum(text.count(tag) for tag in CAVEAT_TAGS) <= 1, key


def test_drawdown_page_uses_the_drawdown_tag_not_the_overstated_tag(rendered):
    from ui import DRAWDOWN_TAG, OVERSTATED_TAG
    text = " ".join(rendered[("Drawdown", "default")])
    assert DRAWDOWN_TAG in text and OVERSTATED_TAG not in text


@pytest.mark.parametrize("page", ["Rolling returns", "SIP returns"])
def test_return_pages_carry_the_overstated_tag(rendered, page):
    from ui import OVERSTATED_TAG
    assert " ".join(rendered[(page, "default")]).count(OVERSTATED_TAG) == 1


@pytest.mark.parametrize("page", ["Overview", "Scheme explorer"])
def test_pages_showing_returns_and_drawdowns_carry_the_mixed_tag_with_both_directions(rendered, page):
    from ui import MIXED_TAG
    text = " ".join(rendered[(page, "default")])
    assert text.count(MIXED_TAG) == 1 and "returns and Calmar likely overstated" in text
    assert "drawdowns likely understated" in text and "volatility direction not established" in text


def test_mixed_tag_is_the_owner_approved_text_exactly_and_is_not_a_second_tag():
    from ui import CAVEAT_TAGS, MIXED_TAG
    assert MIXED_TAG == ("Surviving funds only: returns and Calmar likely overstated, drawdowns likely understated, "
                         "volatility direction not established.")                       # independent literal
    assert len(MIXED_TAG) == 127 and "upper bound" not in MIXED_TAG.lower()
    assert MIXED_TAG in CAVEAT_TAGS and CAVEAT_TAGS.count(MIXED_TAG) == 1


def test_drawdown_tag_says_understated_never_overstated_and_matches_one_independent_literal(rendered):
    from ui import DRAWDOWN_TAG
    text = " ".join(rendered[("Drawdown", "default")])
    assert "Drawdowns likely understated: surviving funds only." in text  # literal, not the constant
    assert DRAWDOWN_TAG == "Drawdowns likely understated: surviving funds only."
    assert "overstated" not in text.lower()


def test_notes_state_each_direction_and_that_it_is_expected_not_measured():
    text = _section(_notes(), "Caveats")
    for phrase in ("likely overstated", "likely understated", "no direction is established for volatility",
                   "direction is expected, not measured here, because the database holds surviving funds only."):
        assert phrase in text, phrase


def test_tag_text_is_likely_overstated_and_upper_bound_appears_nowhere(rendered):
    import re
    from pathlib import Path
    from ui import OVERSTATED_TAG
    assert OVERSTATED_TAG.startswith("Likely overstated: surviving funds only")
    root = Path(__file__).resolve().parents[2]
    for key, strings in rendered.items():  # every visible string of every page
        assert not re.search(r"upper.bound", " ".join(strings), re.I), key
    docs = ["CLAUDE.md", "README.draft.md", "mf/CLAUDE.md", "mf/README.md", "mf/PROJECT.md", "mf/ui.py",
            "docs/decisions.md"]
    for name in docs:
        assert not re.search(r"upper.bound", (root / name).read_text(), re.I), name


# --- footer ---

def test_footer_is_one_short_line():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert at.caption[-1].value == "Source: AMFI via mfapi.in. Not investment advice."


# --- Data notes ---

def _notes():
    return _page("Data notes")


def test_data_notes_sections_in_order():
    at = _notes()
    assert [s.value for s in at.subheader] == ["Data sources", "Universe", "Cleaning rules", "Metric definitions",
                                               "SIP returns", "Caveats", "Cleaning log"]


def _section(at, title):
    """Markdown text between the subheader `title` and the next subheader."""
    out, on = [], False
    for e in at.main:
        if e.type == "subheader":
            on = e.value == title
        elif on and e.type == "markdown":
            out.append(e.value)
    return " ".join(out)


def test_caveats_hold_every_limit_the_dashboard_must_state():
    from state import CATEGORY_MIN_YEARS
    text = _section(_notes(), "Caveats")
    for phrase in ("Survivors only", "closed or merged", "likely overstated", "not a TRI", "single start date",
                   f"{CATEGORY_MIN_YEARS}+ years", "Corporate Bond ranks first on Calmar", "equity categories",
                   "Growth plans only", "pre-tax", "exit load", "No benchmark comparison is shown"):
        assert phrase in text, phrase


def test_cleaning_rules_name_each_rule_with_thresholds_from_the_pipeline():
    text = _section(_notes(), "Cleaning rules")
    for phrase in ("R1, spike", "R2, break", "R2 reversed", "R3", "20%", "15%", "never modified"):
        assert phrase in text, phrase


def test_metric_definitions_cover_each_metric_and_the_benchmark():
    text = _section(_notes(), "Metric definitions")
    for phrase in ("Rolling return", "Volatility", "Max drawdown", "Calmar", "Index benchmark", "250", "5+ years"):
        assert phrase in text, phrase


def test_cleaning_log_is_a_styled_non_interactive_table_with_dash_for_missing():
    from ui import DASH
    at = _notes()
    grid = at.dataframe[0]
    assert grid.proto.placeholder == DASH
    assert list(grid.value.columns) == ["Fund", "Rule", "Date", "NAV", "Action"]
    assert not grid.proto.selection_mode


# --- ui.tag_once ---

def test_tag_once_tags_the_last_taggable_kept_sentence():
    from ui import OVERSTATED_TAG, tag_once
    assert tag_once([("A.", True), ("B.", False), ("C.", True), (None, True)]) == ["A.", "B.", "C. " + OVERSTATED_TAG]
    assert tag_once([("A.", False), (None, True)]) == ["A."]
    assert tag_once([], "T") == []


# --- the scanner covers every element type the pages render ---

def test_every_rendered_element_type_is_scanned(rendered_types):
    unknown = rendered_types - SCANNED_TYPES - set(LAYOUT_ONLY)
    assert not unknown, f"teach visible_strings() these element types: {sorted(unknown)}"


# --- the checklist and the test share one banned list ---

def test_checklist_banned_words_match_the_test_constant():
    text = (MF.parent / ".scratch" / "sip-returns" / "ui-checklist.md").read_text()
    section = text.split("## Banned wording", 1)[1]
    line = next(l for l in section.splitlines() if l.startswith("- [ ] Words"))
    listed = line.split("): ", 1)[1].split(". ", 1)[0]
    assert tuple(w.strip() for w in listed.split(",")) == BANNED_WORDS


# --- st.html is scanned as visible text: script and style bodies are ignored ---

def test_banned_wording_inside_an_st_html_body_is_caught():
    from streamlit.testing.v1 import AppTest

    def app(word):
        import streamlit as st
        st.html(f"<p>This is {word}</p>")
    at = AppTest.from_function(app, args=(BANNED_WORDS[0],)).run()
    assert any(banned_hits(t) for t in visible_strings(at))


def test_a_script_or_style_body_in_st_html_is_not_scanned():
    assert html_visible_text("<script>var x = '%s';</script><style>.%s{}</style><b>ok</b>" % (BANNED_WORDS[0], BANNED_WORDS[0])) == "ok"
