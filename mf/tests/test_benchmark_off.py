"""T010 ticket 9: benchmark comparisons are hidden. The mode comes from dash.db's `bench_meta` table through
benchmark_view (single reader, fails closed); figures show only for mode 'tri' AND a configured benchmark, and this
build configures none. Every odd table state reads as hidden, and no page shows a comparison in any of them."""
import json
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

import benchmark_view  # noqa: E402
import data  # noqa: E402
import ui  # noqa: E402
from tests.test_copy import _page, banned_hits, visible_strings  # noqa: E402

PAGES = ("Overview", "Rolling returns", "Drawdown", "Scheme explorer", "SIP returns")
HIDDEN_TEXT = ("beat", "Beat index", "benchmark,", "dashed", "Wilson")

# name -> statements building the table state (None: leave the table out)
STATES = {
    "missing_table": None,
    "empty_table": ["CREATE TABLE bench_meta (key TEXT, value TEXT)"],
    "two_rows": ["CREATE TABLE bench_meta (key TEXT, value TEXT)", "INSERT INTO bench_meta VALUES ('mode','off')",
                 "INSERT INTO bench_meta VALUES ('mode','off')"],
    "wrong_key": ["CREATE TABLE bench_meta (key TEXT, value TEXT)", "INSERT INTO bench_meta VALUES ('state','off')"],
    "value_ON": ["CREATE TABLE bench_meta (key TEXT, value TEXT)", "INSERT INTO bench_meta VALUES ('mode','ON')"],
    "value_empty": ["CREATE TABLE bench_meta (key TEXT, value TEXT)", "INSERT INTO bench_meta VALUES ('mode','')"],
    "value_tri_space": ["CREATE TABLE bench_meta (key TEXT, value TEXT)",
                        "INSERT INTO bench_meta VALUES ('mode','tri ')"],
    "sqlite_error": ["CREATE TABLE bench_meta (other TEXT)", "INSERT INTO bench_meta VALUES ('x')"],  # no key column
    "mode_off": ["CREATE TABLE bench_meta (key TEXT, value TEXT)", "INSERT INTO bench_meta VALUES ('mode','off')"],
    "mode_tri": ["CREATE TABLE bench_meta (key TEXT, value TEXT)", "INSERT INTO bench_meta VALUES ('mode','tri')"],
}


def _tiny_db(tmp_path, name, statements):
    path = tmp_path / f"{name}.db"
    con = sqlite3.connect(path)
    for stmt in statements or []:
        con.execute(stmt)
    con.commit()
    con.close()
    return path


# --- the accessor ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", [n for n in STATES if n not in ("mode_off", "mode_tri")])
def test_odd_table_states_read_as_hidden(tmp_path, name):
    db = _tiny_db(tmp_path, name, STATES[name])
    assert benchmark_view.benchmark_mode(db) is None
    assert benchmark_view.comparisons_shown(db) is False


def test_an_unreadable_file_reads_as_hidden(tmp_path):
    assert benchmark_view.comparisons_shown(tmp_path / "absent.db") is False


def test_mode_off_is_hidden(tmp_path):
    db = _tiny_db(tmp_path, "off", STATES["mode_off"])
    assert benchmark_view.benchmark_mode(db) == "off"
    assert benchmark_view.comparisons_shown(db) is False


def test_mode_tri_without_a_configured_benchmark_is_refused(tmp_path):
    db = _tiny_db(tmp_path, "tri", STATES["mode_tri"])
    assert benchmark_view.benchmark_mode(db) == "tri"
    assert benchmark_view.CONFIGURED_BENCHMARK is None
    assert benchmark_view.comparisons_shown(db) is False


def test_only_a_configured_benchmark_with_mode_tri_can_show_comparisons(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark_view, "CONFIGURED_BENCHMARK", "NIFTY 50 TRI")
    assert benchmark_view.comparisons_shown(_tiny_db(tmp_path, "tri", STATES["mode_tri"])) is True
    assert benchmark_view.comparisons_shown(_tiny_db(tmp_path, "off", STATES["mode_off"])) is False
    assert benchmark_view.comparisons_shown(_tiny_db(tmp_path, "on", STATES["value_ON"])) is False


def test_the_real_db_has_no_bench_meta_and_reads_as_hidden():
    assert benchmark_view.comparisons_shown() is False


def test_the_line_text_is_plain():
    line = ui.NO_BENCHMARK_LINE
    assert "NIFTY 50" in line and "total-return" in line and "beat" not in line.lower()
    assert banned_hits(line) == []


# --- whole pages, in every table state --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def db_copy(tmp_path_factory):
    path = tmp_path_factory.mktemp("bench") / "dash.db"
    shutil.copy(data.DB, path)
    return path


def _set_state(path, name):
    con = sqlite3.connect(path)
    con.execute("DROP TABLE IF EXISTS bench_meta")
    for stmt in STATES[name] or []:
        con.execute(stmt)
    con.commit()
    con.close()


def _trace_names(at):
    return [t.get("name") or "" for c in at.get("plotly_chart") for t in json.loads(c.proto.spec)["data"]]


def _dashed(at):
    return [t.get("name") for c in at.get("plotly_chart") for t in json.loads(c.proto.spec)["data"]
            if (t.get("line") or {}).get("dash") == "dash"]


def _assert_no_comparison(at, page, name, cat):
    text = " ".join(visible_strings(at))
    for hidden in HIDDEN_TEXT:
        assert hidden not in text, (name, page, hidden)
    if cat != "Index Fund":   # for the Index Fund category its own median is an ordinary line
        assert "Index Fund median" not in text and not any("Index Fund median" in n for n in _trace_names(at)), (name, page)
    assert _dashed(at) == [], (name, page)
    assert text.count(ui.NO_BENCHMARK_LINE) == (0 if page == "Scheme explorer" else 1), (name, page)
    for df in (d.value for d in at.dataframe):
        assert not any("Beat" in str(c) for c in df.columns), (name, page)


@pytest.mark.parametrize("name", list(STATES))
def test_no_page_shows_a_comparison_in_any_table_state(db_copy, monkeypatch, name):
    _set_state(db_copy, name)
    monkeypatch.setattr(data, "DB", db_copy)
    for page in PAGES:
        for cat in ("Mid Cap", "Index Fund"):
            at = _page(page, lambda a, c=cat: a.session_state.__setitem__("category", c))
            _assert_no_comparison(at, page, name, cat)


def test_sip_journey_has_no_index_trace():
    def setup(a):
        a.session_state["category"] = "Mid Cap"
    at = _page("SIP returns", setup)
    at.session_state[at.dataframe[0].key] = {"selection": {"rows": [0], "columns": [], "cells": []}}
    at.run()
    names = _trace_names(at)
    assert "Value" in names and not any("Index Fund median" in n for n in names) and _dashed(at) == []
    assert "dashed" not in " ".join(visible_strings(at))


def test_caveat_tags_stay_on_their_pages():
    for page, tag in (("Overview", ui.MIXED_TAG), ("Scheme explorer", ui.MIXED_TAG), ("Rolling returns", ui.OVERSTATED_TAG),
                      ("SIP returns", ui.OVERSTATED_TAG), ("Drawdown", ui.DRAWDOWN_TAG)):
        for cat in ("Mid Cap", "Index Fund"):
            at = _page(page, lambda a, c=cat: a.session_state.__setitem__("category", c))
            assert " ".join(visible_strings(at)).count(tag) == 1, (page, cat)


def test_overview_table_keeps_its_seven_figure_columns_and_the_index_row():
    df = _page("Overview").dataframe[0].value
    assert list(df.columns) == ["Schemes", "1Y", "3Y CAGR", "5Y CAGR", "Vol (3Y)", "Max DD (5Y)", "Calmar (5Y)"]
    assert "Index Fund" in df.index


def test_index_fund_stays_an_ordinary_category():
    at = _page("Rolling returns", lambda a: a.session_state.__setitem__("category", "Index Fund"))
    assert at.button_group(key="category").value == "Index Fund"
    assert "Index Fund" in " ".join(visible_strings(at))


def test_data_notes_say_the_comparison_is_switched_off():
    at = _page("Data notes")
    text = " ".join(m.value for m in at.markdown)
    assert "switched off" in text and "not a total-return index" in text and "not a TRI" in text
    assert "Wilson" not in text
