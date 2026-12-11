"""Where the plan-type disclosure shows, one test per location, on the REAL flagged codes (133035, 119589).

Two forms (owner decision 2026-12-10). The START MARKER "† " is in every table name cell and every chart end label
(one line; it survives a cut at the end of a long name). The FULL text " (plan type unverified)" is in chart hover
names (trace names), the Explorer scatter hover, the Explorer detail header, the SIP journey title and the page
sentences. Every page that shows a marker shows the FOOTNOTE under that table or chart, and never shows it without
one. Each test checks the disclosure is present for the flagged fund AND absent for an unflagged fund in the same
output, and absent for the removed duplicates (119767, 119588: not in the data, so they appear as extra rows in the
logic-level tests and must stay unmarked everywhere). Both texts are spelled out here on purpose, so a change of
plan_type.MARKER, SUFFIX or FOOTNOTE cannot hide a missing disclosure.

AppTest level (real data/dash.db): Rolling table + chart, Drawdown table + chart, Explorer scatter hover, top-10
table and detail panel, SIP table and journey title, Data notes Universe list and cleaning-log table.
Logic level (real rows, one crafted value so the flagged fund is the one named): charts.fund_names, the Rolling
best-3Y sentence, the two Drawdown recovery sentences, the Explorer sentence, sip_view.category_funds.
"""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"
SUFFIX = " (plan type unverified)"
DAGGER = "†"
MARKER = "† "
FOOTNOTE = "† Plan type unverified: no document with the ISIN confirms this is the Direct Growth plan. See Data notes."
MARK = "unverified"
FLAGGED = {133035: "Aggressive Hybrid", 119589: "Small Cap"}
REMOVED = {119767: "Aggressive Hybrid", 119588: "Small Cap"}     # IDCW plans dropped from the universe
BOTH = pytest.mark.parametrize("code", sorted(FLAGGED))


def _db(sql, params=()):
    with sqlite3.connect(DB) as con:
        return con.execute(sql, params).fetchall()


def _name(code):
    return _db("SELECT scheme_name FROM dim_scheme WHERE scheme_code = ?", (code,))[0][0]


def _summary(cat):
    with sqlite3.connect(DB) as con:
        return pd.read_sql_query("""SELECT scheme_code, scheme_name, category, years_of_history, cagr_1y, cagr_3y, cagr_5y,
                                    vol_3y, max_dd_5y, max_dd_full, peak_date, trough_date, recovery_date,
                                    days_to_recover, calmar_5y FROM scheme_summary WHERE category = ?
                                    ORDER BY scheme_name""", con, params=(cat,))


def _with_removed_duplicate(df, cat):
    """`df` plus one unlabelled-by-rule row for the removed duplicate of this category (a copy of the first row)."""
    dup = next(c for c, k in REMOVED.items() if k == cat)
    row = df.iloc[[0]].copy()
    row["scheme_code"] = dup
    row["scheme_name"] = "Removed Duplicate Plan"
    return pd.concat([df, row], ignore_index=True), dup


def _page(page, cat):
    from streamlit.testing.v1 import AppTest
    from state import CATEGORY_KEY
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state[CATEGORY_KEY] = cat
    at.run()
    at.sidebar.radio[0].set_value(page).run()
    assert len(at.exception) == 0, list(at.exception)
    assert len(at.error) == 0, [e.value for e in at.error]
    return at


def _select(at, rows):
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": rows, "columns": [], "cells": []}}
    at.run()
    assert len(at.exception) == 0, list(at.exception)


def _grid(at, col):
    return [str(v) for v in at.dataframe[0].value[col]]


def _only_flagged(names, code):
    """The table names mark exactly the flagged fund, with the marker at the START; nobody else, no removed code,
    and never the long text in a cell."""
    base = _name(code)
    marked = [n for n in names if DAGGER in n]
    assert marked == [MARKER + base], marked
    assert not any(MARK in n for n in names)
    assert not any(f"({c})" in n for n in names for c in REMOVED)
    assert sum(n.removeprefix(MARKER).startswith(base) for n in names) == 1


def _row(names, code):
    return next(i for i, n in enumerate(names) if n.removeprefix(MARKER).startswith(_name(code)))


def _captions(at):
    return [c.value for c in at.caption]


def _footnotes(at):
    """How many times the footnote is on the page (one per table or chart block that shows a marker)."""
    return _captions(at).count(FOOTNOTE)


def _spec(at, i=0):
    return json.loads(at.get("plotly_chart")[i].proto.spec)


def _only_flagged_lines(spec, code):
    """Fund traces and end labels of a line chart: only the flagged fund's trace name and hover carry the full text,
    and only its end label carries the marker, at the start, on one line."""
    traces = [t for t in spec["data"] if t.get("customdata") and isinstance(t["customdata"][0], int)]
    assert len(traces) >= 2
    for t in traces:
        flagged = t["customdata"][0] == code
        assert (MARK in t["name"]) == flagged and (MARK in t["hovertemplate"]) == flagged, t["name"]
        if flagged:
            assert t["name"] == _name(code) + SUFFIX
    notes = [a["text"] for a in spec["layout"]["annotations"]]
    assert [x for x in notes if DAGGER in x] == [x for x in notes if x.startswith(MARKER)]
    assert sum(DAGGER in x for x in notes) == 1
    assert not any(MARK in x or "<br>" in x for x in notes)                       # no long text, one line


# --- logic level ---

@BOTH
def test_charts_fund_names_display_name_and_end_label(code):
    from charts import fund_names
    cat = FLAGGED[code]
    funds, dup = _with_removed_duplicate(_summary(cat), cat)
    out = fund_names(funds).set_index("scheme_code")
    assert out.at[code, "display_name"] == MARKER + _name(code)                    # table cell
    assert out.at[code, "hover_name"] == _name(code) + SUFFIX                      # hover, detail header
    assert out.at[code, "label"].startswith(MARKER) and "<br>" not in out.at[code, "label"]
    assert len(out.at[code, "label"]) <= 20
    others = out.drop(index=code)
    for col in ("display_name", "hover_name", "label"):
        assert not others[col].str.contains(MARK).any() and not others[col].str.contains(DAGGER).any(), col
    for col in ("display_name", "hover_name", "label"):
        assert MARK not in out.at[dup, col] and DAGGER not in out.at[dup, col]


@BOTH
def test_rolling_best_3y_sentence(code):
    from rolling_logic import rolling_insights
    cat = FLAGGED[code]
    funds, dup = _with_removed_duplicate(_summary(cat), cat)
    for top, want in ((code, True), (dup, False), (int(funds[~funds.scheme_code.isin([code, dup])].scheme_code.iloc[0]), False)):
        f = funds.copy()
        f.loc[f.scheme_code == top, "cagr_3y"] = 9.0
        text = " ".join(rolling_insights(pd.DataFrame(), f, cat))
        assert "has the highest 3-year CAGR" in text
        assert (MARK in text) == want, text
        if want:
            assert f"{_name(code)}{SUFFIX} has the highest" in text


@pytest.mark.parametrize("recovered", [True, False])
@BOTH
def test_drawdown_recovery_sentences(code, recovered):
    from drawdown_logic import drawdown_insights
    cat = FLAGGED[code]
    funds, dup = _with_removed_duplicate(_summary(cat), cat)
    for top, want in ((code, True), (dup, False), (int(funds[~funds.scheme_code.isin([code, dup])].scheme_code.iloc[0]), False)):
        f = funds.copy()
        f.loc[f.scheme_code == top, ["max_dd_full", "peak_date", "trough_date"]] = [-0.99, "2020-01-01", "2020-03-01"]
        f.loc[f.scheme_code == top, "recovery_date"] = "2021-01-01" if recovered else None
        f.loc[f.scheme_code == top, "days_to_recover"] = 306 if recovered else None
        text = " ".join(drawdown_insights(f, cat))
        assert ("back at that peak" in text) == recovered and "fell furthest" in text
        assert (MARK in text) == want, text
        if want:
            assert f"{_name(code)}{SUFFIX} fell furthest" in text


@BOTH
def test_explorer_top_calmar_sentence(code):
    from explorer_logic import explorer_insights
    cat = FLAGGED[code]
    funds, dup = _with_removed_duplicate(_summary(cat), cat)
    for top, want in ((code, True), (dup, False), (int(funds[~funds.scheme_code.isin([code, dup])].scheme_code.iloc[0]), False)):
        f = funds.copy()
        f.loc[f.scheme_code == top, ["calmar_5y", "cagr_5y", "max_dd_5y"]] = [99.0, 0.2, -0.1]
        text = " ".join(explorer_insights(f, [cat], 5))
        assert "highest Calmar ratio" in text
        assert (MARK in text) == want, text
        if want:
            assert f"{_name(code)}{SUFFIX} has the highest Calmar" in text


@BOTH
def test_sip_category_funds_display_name(code):
    import sip_view
    cat = FLAGGED[code]
    with sqlite3.connect(DB) as con:
        rows = pd.read_sql_query("""SELECT d.category, d.scheme_code, d.scheme_name, s.xirr FROM sip_trailing s
                                    JOIN dim_scheme d USING (scheme_code) WHERE d.category = ? AND s.sip_day = 1
                                    AND s.horizon_y = 3""", con, params=(cat,))
    rows, dup = _with_removed_duplicate(rows, cat)
    out = sip_view.category_funds(rows, cat).set_index("scheme_code")
    assert out.at[code, "display_name"] == MARKER + _name(code)                   # table cell
    assert out.at[code, "hover_name"] == _name(code) + SUFFIX                     # journey title
    rest = out.drop(index=code)
    assert not rest.display_name.str.contains(DAGGER).any() and not rest.hover_name.str.contains(MARK).any()
    assert out.at[dup, "display_name"] == out.at[dup, "hover_name"] == "Removed Duplicate Plan"


def test_notes_plan_type_lines_list_exactly_the_flagged_codes(tmp_path, monkeypatch):
    from views import notes
    lines = notes.plan_type_lines()
    assert sorted(lines) == sorted(f"{_name(c)} ({c})" for c in FLAGGED)
    assert not any(f"({c})" in x for x in lines for c in REMOVED)
    for keep in FLAGGED:                                   # a file with one code lists that one only
        p = tmp_path / f"{keep}.csv"
        p.write_text(f"scheme_code,note\n{keep},x\n")
        monkeypatch.setattr(notes.plan_type, "FILE", p)
        assert notes.plan_type_lines() == [f"{_name(keep)} ({keep})"]


# --- AppTest level, real data/dash.db ---

@BOTH
def test_rolling_table_fund_column(code):
    at = _page("Rolling returns", FLAGGED[code])
    _only_flagged(_grid(at, "Fund"), code)
    assert _footnotes(at) >= 1


@BOTH
def test_rolling_chart_names_hover_and_end_labels(code):
    at = _page("Rolling returns", FLAGGED[code])
    names = _grid(at, "Fund")
    i = _row(names, code)
    _select(at, [i, 0 if i else 1])
    _only_flagged_lines(_spec(at), code)
    assert _footnotes(at) == 2                                   # under the chart and under the table
    other = next(k for k in range(len(names)) if k != i)
    _select(at, [other])                                         # the flagged line is no longer drawn
    assert _footnotes(at) == 1 and not any(DAGGER in a["text"] for a in _spec(at)["layout"]["annotations"])


@BOTH
def test_drawdown_table_fund_column(code):
    at = _page("Drawdown", FLAGGED[code])
    _only_flagged(_grid(at, "Fund"), code)
    assert _footnotes(at) >= 1


@BOTH
def test_drawdown_chart_names_hover_and_end_labels(code):
    at = _page("Drawdown", FLAGGED[code])
    i = _row(_grid(at, "Fund"), code)
    _select(at, [i, 0 if i else 1])
    _only_flagged_lines(_spec(at), code)
    assert _footnotes(at) == 2                                   # under the chart and under the table
    other = next(k for k in range(len(_grid(at, "Fund"))) if k != i)
    _select(at, [other])
    assert _footnotes(at) == 1 and not any(DAGGER in a["text"] for a in _spec(at)["layout"]["annotations"])


@BOTH
def test_explorer_scatter_hover_names(code):
    at = _page("Scheme explorer", FLAGGED[code])
    hover = {cd[0]: h for t in _spec(at)["data"] for cd, h in zip(t["customdata"], t["hovertext"])}
    assert hover[code] == _name(code) + SUFFIX
    assert [c for c, h in hover.items() if MARK in h] == [code]
    assert not any(c in hover for c in REMOVED)


@BOTH
def test_explorer_top10_table_scheme_column(code):
    at = _page("Scheme explorer", FLAGGED[code])
    names = _grid(at, "Scheme")
    assert len(names) == 10
    _only_flagged(names, code)
    assert _footnotes(at) == 1                                   # under the table; no fund is picked yet


@BOTH
def test_explorer_detail_header_flagged_and_unflagged(code):
    from views.explorer import FUND_KEY
    cat = FLAGGED[code]
    at = _page("Scheme explorer", cat)
    other = int(_summary(cat).query("scheme_code != @code").dropna(subset=["cagr_5y", "vol_3y"]).scheme_code.iloc[0])
    for pick, head in ((code, f"**{_name(code)}{SUFFIX}**, {cat}"), (other, f"**{_name(other)}**, {cat}")):
        at.session_state[FUND_KEY] = pick
        at.run()
        assert len(at.exception) == 0
        text = [m.value for m in at.markdown if m.value.startswith("**") and m.value.endswith(f", {cat}")]
        assert text == [head], text
        notes = [a["text"] for a in _spec(at, -1)["layout"]["annotations"]]
        assert any(x.startswith(MARKER) for x in notes) == (pick == code)
        assert not any(MARK in x or "<br>" in x for x in notes)
        assert _footnotes(at) == (2 if pick == code else 1)      # table, plus the detail chart when flagged
    at.session_state[FUND_KEY] = next(iter(REMOVED))      # a removed duplicate opens nothing
    at.run()
    assert not any(MARK in m.value for m in at.markdown if m.value.startswith("**") and m.value.endswith(f", {cat}"))


@BOTH
def test_sip_table_scheme_column(code):
    at = _page("SIP returns", FLAGGED[code])
    _only_flagged(_grid(at, "Scheme"), code)
    assert _footnotes(at) == 1


@BOTH
def test_sip_journey_title(code):
    cat = FLAGGED[code]
    at = _page("SIP returns", cat)
    names = _grid(at, "Scheme")
    i = _row(names, code)
    j = 0 if i else 1
    for row, expect in ((i, _name(code) + SUFFIX), (j, names[j])):
        _select(at, [row])
        titles = [m.value for m in at.markdown if "-year SIP of" in m.value]
        assert len(titles) == 1 and titles[0].startswith(f"**{expect}: "), titles
        assert (MARK in titles[0]) == (row == i) and DAGGER not in titles[0]
        assert _footnotes(at) == 1                               # the journey chart has no fund end label


def test_notes_universe_lists_the_flagged_funds():
    from tests.test_copy import _notes, _section
    text = _section(_notes(), "Universe")
    assert "Plan type unverified" in text
    for c in FLAGGED:
        assert f"{_name(c)} ({c})" in text
    assert not any(f"({c})" in text for c in REMOVED)
    flagged_part = text.split("marked with a dagger in every table and chart: ")[1]
    assert DAGGER not in text
    assert flagged_part.count("(") == len(FLAGGED)   # only the flagged names are listed
    unflagged = _summary("Flexi Cap").scheme_name.iloc[0]
    assert unflagged not in flagged_part


def test_notes_cleaning_log_fund_column(monkeypatch):
    from tests.test_copy import _notes
    from views import notes
    real = notes.q

    def fake(sql, params=()):
        df = real(sql, params)
        if "cleaning_log" in sql:
            extra = [(c, _name(c), "R2 reversed", "2020-01-01", 1.0, "kept") for c in FLAGGED]
            extra.append((119767, "Kotak Aggressive Hybrid Fund", "R2 reversed", "2020-01-01", 1.0, "kept"))
            df = pd.concat([df, pd.DataFrame(extra, columns=list(df.columns))], ignore_index=True)
        return df
    monkeypatch.setattr(notes, "q", fake)
    at = _notes()
    grid = at.dataframe[-1].value
    funds = [str(v) for v in grid["Fund"]]
    assert sorted(f for f in funds if DAGGER in f) == sorted(MARKER + _name(c) for c in FLAGGED)
    assert not any(MARK in f for f in funds)
    assert "Kotak Aggressive Hybrid Fund" in funds                         # removed duplicate: untouched
    assert all(DAGGER not in f for f in funds if not any(f.endswith(_name(c)) and f.startswith(MARKER) for c in FLAGGED))
    assert _footnotes(at) == 1


# --- footnote rules: a marker anywhere visible <=> the footnote on the page ---

def _visible_strings(at):
    """Every string a reader can see that could carry a marker: markdown, captions other than the footnote itself,
    table cells and chart annotations (end labels)."""
    out = [m.value for m in at.markdown] + [c for c in _captions(at) if c != FOOTNOTE]
    for df in at.dataframe:
        out += [str(v) for col in df.value.columns for v in df.value[col]]
    for i in range(len(at.get("plotly_chart"))):
        out += [a["text"] for a in _spec(at, i)["layout"].get("annotations", [])]
    return out


PAGES = ["Rolling returns", "Drawdown", "Scheme explorer", "SIP returns"]


@pytest.mark.parametrize("cat", ["Aggressive Hybrid", "Small Cap", "Flexi Cap"])
@pytest.mark.parametrize("page", PAGES)
def test_marker_visible_if_and_only_if_footnote_shown_every_page_and_category(page, cat):
    at = _page(page, cat)
    has_marker = any(DAGGER in s for s in _visible_strings(at))
    assert has_marker == (FOOTNOTE in _captions(at)), (page, cat)
    if cat == "Flexi Cap":                                                  # no flagged fund: neither
        assert not has_marker and _footnotes(at) == 0


@pytest.mark.parametrize("code", sorted(FLAGGED))
@pytest.mark.parametrize("page", ["Rolling returns", "Drawdown"])
def test_marker_iff_footnote_after_the_flagged_fund_is_drawn_and_after_it_is_cleared(page, code):
    at = _page(page, FLAGGED[code])
    i = _row(_grid(at, "Fund"), code)
    for rows, drawn in (([i], True), ([], False)):
        _select(at, rows)
        marks = [a["text"] for a in _spec(at)["layout"]["annotations"]] if at.get("plotly_chart") else []
        assert any(x.startswith(MARKER) for x in marks) == drawn
        assert any(DAGGER in s for s in _visible_strings(at)) and _footnotes(at) == (2 if drawn else 1)


def test_the_footnote_is_not_a_caveat_tag_and_one_tag_per_page_still_holds():
    import ui
    assert FOOTNOTE not in ui.CAVEAT_TAGS and not any(t in FOOTNOTE for t in ui.CAVEAT_TAGS)
    for page, tag in (("Rolling returns", ui.OVERSTATED_TAG), ("Drawdown", ui.DRAWDOWN_TAG),
                      ("SIP returns", ui.OVERSTATED_TAG), ("Scheme explorer", ui.MIXED_TAG)):
        cat = "Aggressive Hybrid"
        at = _page(page, cat)
        text = " ".join(m.value for m in at.markdown) + " " + " ".join(_captions(at))
        assert text.count(tag) == 1 and sum(text.count(t) for t in ui.CAVEAT_TAGS) == 1, page
        assert "upper bound" not in text.lower()


def test_footnote_helper_only_for_flagged_codes():
    import plan_type
    assert plan_type.footnote([133035, 1]) == FOOTNOTE and plan_type.footnote([119589]) == FOOTNOTE
    assert plan_type.footnote([1, 2, 119767, 119588]) is None and plan_type.footnote([]) is None
