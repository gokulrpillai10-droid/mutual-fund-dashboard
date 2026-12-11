"""Data notes: release facts always, status and accepted items only when approved; plan-type list (T010 ticket 10)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from tests.test_copy import _notes, _section  # noqa: E402
from views import notes  # noqa: E402

FACT = "3-year returns: 8 of 19 sample funds verified against factsheets."


def rec(approved, accepted):
    return {"status": "released with unresolved items", "approved": approved,
            "facts": {"three_year_returns": {"verified": 8, "sample": 19}},
            "items": [{"id": "a", "summary": "Item A", "reason": "Because A.", "accepted": accepted},
                      {"id": "b", "summary": "Item B", "reason": "Because B.", "accepted": False}]}


def test_facts_always_status_and_items_only_when_approved():
    assert notes.release_lines(rec(False, True)) == [FACT]
    out = notes.release_lines(rec(True, True))
    assert out[0] == FACT and "Release status: released with unresolved items." in out
    assert any("Item A" in x for x in out) and not any("Item B" in x for x in out)
    assert notes.release_lines({}) == [] and notes.release_lines(rec(True, False))[1:] == [
        "Release status: released with unresolved items."]


def test_load_record_missing_or_bad(tmp_path):
    assert notes.load_record(tmp_path / "none.json") == {}
    (tmp_path / "x.json").write_text("[1]")
    assert notes.load_record(tmp_path / "x.json") == {}


def test_committed_draft_shows_fact_but_no_status():
    text = _section(_notes(), "Caveats")
    assert FACT in text and "Release status" not in text and "Accepted:" not in text


def test_approved_record_shows_status_and_accepted_in_app(tmp_path, monkeypatch):
    p = tmp_path / "r.json"
    p.write_text(json.dumps(rec(True, True)))
    monkeypatch.setattr(notes, "RECORD", p)
    text = _section(_notes(), "Caveats")
    assert FACT in text and "Release status: released with unresolved items." in text and "Item A" in text


def test_universe_lists_flagged_funds_from_the_file(tmp_path, monkeypatch):
    text = _section(_notes(), "Universe")
    assert "Plan type unverified" in text and "Kotak Aggressive Hybrid Fund (133035)" in text
    assert "Sundaram Small Cap Fund (119589)" in text
    p = tmp_path / "pt.csv"
    p.write_text("scheme_code,note\n")
    monkeypatch.setattr(notes.plan_type, "FILE", p)
    assert "Plan type unverified" not in _section(_notes(), "Universe")


def test_three_year_returns_is_never_listed_as_accepted():
    r = rec(True, True)
    r["items"] = [{"id": "three_year_returns", "check": "three_year_returns", "summary": "S", "reason": "R",
                   "accepted": True}]
    assert not any(x.startswith("Accepted") for x in notes.release_lines(r))


def test_notes_names_a_browser_item_a_limitation_and_others_a_risk():
    r = rec(True, True)
    r["items"] = [{"id": "e2e_browser", "check": "e2e_browser", "summary": "S1", "reason": "R1", "accepted": True},
                  {"id": "break_scan", "check": "break_scan", "summary": "S2", "reason": "R2", "accepted": True}]
    out = notes.release_lines(r)
    assert any(x.startswith("Accepted limitation: S1") for x in out)
    assert any(x.startswith("Accepted risk: S2") for x in out)


def test_committed_amfi_item_says_no_permission_on_file():
    item = next(i for i in notes.load_record()["items"] if i["id"] == "amfi_nav_terms")
    assert item["summary"].lower().startswith("no permission on file") and item["accepted"] is False
