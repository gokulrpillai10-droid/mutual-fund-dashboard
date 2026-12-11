"""Plan type unverified label (T010 ticket 10 A): one data file, shown wherever a flagged fund is named."""
import csv
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import charts  # noqa: E402
import plan_type  # noqa: E402
import sip_view  # noqa: E402
import rolling_logic  # noqa: E402
from formatting import hex_to_rgba  # noqa: E402,F401


@pytest.fixture
def flagged(tmp_path, monkeypatch):
    p = tmp_path / "pt.csv"
    p.write_text("scheme_code,note\n111,test note\n")
    monkeypatch.setattr(plan_type, "FILE", p)
    return p


def test_committed_file_holds_the_two_kept_growth_plans():
    rows = list(csv.DictReader(open(Path(__file__).parent.parent / "data" / "plan_type_unverified.csv")))
    assert [r["scheme_code"] for r in rows] == ["133035", "119589"] and all(r["note"] for r in rows)


def test_load_and_missing_file(flagged, tmp_path):
    assert plan_type.load() == {111: "test note"}
    assert plan_type.load(tmp_path / "none.csv") == {}


def test_constants_are_spelled_out_here_so_a_change_cannot_hide_a_missing_marker():
    assert plan_type.MARKER == "† " and plan_type.SUFFIX == " (plan type unverified)"
    assert plan_type.FOOTNOTE == ("† Plan type unverified: no document with the ISIN confirms this is the Direct Growth "
                                  "plan. See Data notes.")
    assert plan_type.FOOTNOTE.startswith(plan_type.MARKER.strip()) and "upper bound" not in plan_type.FOOTNOTE.lower()
    assert not hasattr(plan_type, "LABEL_SUFFIX")           # the two-line end label is gone


def test_tagged_only_for_flagged_code(flagged):
    assert plan_type.tagged(111, "A Fund") == "A Fund (plan type unverified)"      # the full text (hover, sentences)
    assert plan_type.tagged(222, "B Fund") == "B Fund"
    assert plan_type.tagged("x", "B Fund") == "B Fund"


def test_marked_puts_the_marker_at_the_start_for_a_flagged_code_only(flagged):
    assert plan_type.marked(111, "A Fund") == "† A Fund"
    assert plan_type.marked(222, "B Fund") == "B Fund" and plan_type.marked("x", "B Fund") == "B Fund"


def test_any_flagged_and_footnote_text(flagged):
    assert plan_type.any_flagged([222, 111]) and not plan_type.any_flagged([222, 333]) and not plan_type.any_flagged([])
    assert plan_type.footnote([222, 111]) == plan_type.FOOTNOTE and plan_type.footnote([222]) is None


def test_fund_names_display_and_label(flagged):
    f = pd.DataFrame({"scheme_code": [111, 222], "scheme_name": ["Alpha Fund", "Beta Fund"]})
    out = charts.fund_names(f)
    assert out.display_name[0] == "† Alpha Fund" and out.display_name[1] == "Beta Fund"           # table cell
    assert out.hover_name[0] == "Alpha Fund (plan type unverified)" and out.hover_name[1] == "Beta Fund"
    assert out.label[0] == "† Alpha Fund" and out.label[1] == "Beta Fund" and "<br>" not in out.label[0]
    assert list(out.scheme_name) == ["Alpha Fund", "Beta Fund"]  # stored name untouched


def test_sip_category_funds_display_name(flagged):
    rows = pd.DataFrame({"category": ["X", "X"], "scheme_code": [111, 222], "scheme_name": ["Alpha", "Beta"],
                         "xirr": [0.2, 0.1]})
    out = sip_view.category_funds(rows, "X")
    assert out.display_name[0] == "† Alpha" and out.display_name[1] == "Beta"
    assert out.hover_name[0] == "Alpha (plan type unverified)" and out.hover_name[1] == "Beta"
    assert list(out.scheme_name) == ["Alpha", "Beta"]


def test_rolling_sentence_names_flagged_fund(flagged):
    funds = pd.DataFrame({"scheme_code": [111], "scheme_name": ["Alpha"], "cagr_3y": [0.1], "cagr_5y": [0.1],
                          "years_of_history": [9.0]})
    empty = pd.DataFrame(columns=["month", "median", "n_schemes"])
    out = rolling_logic.rolling_insights(empty, funds, "X")
    assert any("Alpha (plan type unverified)" in (t[0] if isinstance(t, tuple) else t) for t in out)


REAL_CODES = (133035, 119589)  # the committed file's two codes: tests here use the real file, not a fixture


@pytest.mark.parametrize("code", REAL_CODES)
def test_committed_codes_are_labelled_everywhere_a_fund_is_named(code):
    assert plan_type.is_unverified(code) and plan_type.tagged(code, "X") == "X (plan type unverified)"
    assert plan_type.marked(code, "X") == "† X"
    f = pd.DataFrame({"scheme_code": [code, 1], "scheme_name": ["Alpha Fund", "Beta Fund"]})
    out = charts.fund_names(f)
    assert out.display_name[0] == "† Alpha Fund" and out.display_name[1] == "Beta Fund"
    assert out.hover_name[0] == "Alpha Fund (plan type unverified)"
    assert out.label[0] == "† Alpha Fund" and out.label[1] == "Beta Fund"
    rows = pd.DataFrame({"category": ["X", "X"], "scheme_code": [code, 1], "scheme_name": ["Alpha", "Beta"],
                         "xirr": [0.2, 0.1]})
    d = sip_view.category_funds(rows, "X")
    assert d.display_name[0] == "† Alpha" and d.display_name[1] == "Beta"
    assert d.hover_name[0] == "Alpha (plan type unverified)" and d.hover_name[1] == "Beta"


def test_each_committed_code_is_checked_on_its_own_not_only_the_first():
    assert plan_type.tagged(133035, "A") != plan_type.tagged(1, "A") and plan_type.tagged(119589, "A") != "A"
    assert plan_type.tagged(119767, "A") == "A" and plan_type.tagged(119588, "A") == "A"  # removed duplicates
    assert plan_type.marked(133035, "A") == "† A" and plan_type.marked(119589, "A") == "† A"
    assert plan_type.marked(119767, "A") == "A" and plan_type.marked(119588, "A") == "A"


def test_a_flagged_end_label_is_one_line_starts_with_the_marker_and_fits_the_label_width(flagged):
    long_name = "Aditya Birla Sun Life Small Cap Fund Direct Growth"
    f = pd.DataFrame({"scheme_code": [111, 222, 333, 333], "scheme_name": [long_name, long_name, "Same", "Same"]})
    out = charts.fund_names(f)
    assert all("<br>" not in x and len(x) <= charts.LABEL_MAX_CHARS for x in out.label), list(out.label)
    assert out.label[0].startswith("† ") and not out.label[1].startswith("†")
    assert out.label[2].endswith("(333)") and out.label[3].endswith("(333)")      # a repeated name keeps its code
    assert out.hover_name[2] == "Same (333)" and out.display_name[2] == "Same (333)"
