"""Tests for the documented NAV override table (O1 override) in src/metrics.py. Synthetic data only."""
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from metrics import apply_overrides, clean, load_overrides, main  # noqa: E402

COLS = ["scheme_code", "date", "original_value", "corrected_value", "source_1", "source_2",
        "reason", "approved_by", "approved_on"]
REAL_CSV = Path(__file__).resolve().parents[1] / "data" / "nav_overrides.csv"


def nav_df(vals, code=1, start="2024-01-01"):
    d = pd.date_range(start, periods=len(vals))
    return pd.DataFrame({"scheme_code": code, "date": d, "nav": vals})


def ov(code=1, date="2024-01-03", orig=100.0, corr=101.0):
    return pd.DataFrame([[code, date, orig, corr, "s1", "s2", "why", "owner", "2026-12-09"]], columns=COLS)


def test_replaces_value_and_logs_one_row():
    n = nav_df([100.0, 100.0, 100.0, 100.0])
    out, log = apply_overrides(n, ov())
    assert out.loc[out.date == "2024-01-03", "nav"].item() == 101.0
    assert out.nav.tolist().count(101.0) == 1
    assert n.nav.tolist() == [100.0] * 4  # input untouched
    assert len(log) == 1
    row = log[0]
    assert row["rule"] == "O1 override" and row["scheme_code"] == 1
    assert str(row["date"]) == "2024-01-03" and row["nav"] == 101.0
    assert row["action"] == ("replaced 100.0 with 101.0 (owner-approved override; "
                             "sources in nav_overrides.csv)")


def test_original_mismatch_is_an_error():
    with pytest.raises(ValueError, match="original"):
        apply_overrides(nav_df([100.0, 100.0, 99.0, 100.0]), ov())


def test_missing_row_is_an_error():
    with pytest.raises(ValueError, match="not found|missing"):
        apply_overrides(nav_df([100.0] * 4), ov(date="2030-01-01"))
    with pytest.raises(ValueError, match="not found|missing"):
        apply_overrides(nav_df([100.0] * 4), ov(code=99))


def test_no_overrides_is_identity():
    n = nav_df([100.0, 101.0])
    out, log = apply_overrides(n, ov().iloc[0:0])
    assert out.equals(n) and log == []


def test_malformed_overrides_error():
    with pytest.raises(ValueError, match="column"):
        apply_overrides(nav_df([100.0] * 4), ov().drop(columns=["reason"]))
    bad = ov().astype({"original_value": object})
    bad.loc[0, "original_value"] = "abc"
    with pytest.raises(ValueError, match="numeric"):
        apply_overrides(nav_df([100.0] * 4), bad)


def test_duplicate_override_rows_error():
    with pytest.raises(ValueError, match="duplicate"):
        apply_overrides(nav_df([100.0] * 4), pd.concat([ov(), ov()], ignore_index=True))


def test_override_applies_before_r1_and_r2():
    # 100, 100, 130 (spike), 100: R1 drops the spike. Correcting 130 -> 100 first means nothing to drop.
    n = nav_df([100.0, 100.0, 130.0, 100.0])
    _, log_raw = clean(n)
    assert any(r["rule"] == "R1 spike" for r in log_raw)
    fixed, olog = apply_overrides(n, ov(date="2024-01-03", orig=130.0, corr=100.0))
    _, clog = clean(fixed)
    assert clog == [] and len(olog) == 1


def _make_db(path, vals):
    con = sqlite3.connect(path)
    pd.DataFrame({"scheme_code": [1], "scheme_name": ["X"], "fund_house": ["H"], "amfi_category": ["c"],
                  "plan": ["Direct"], "option": ["Growth"], "latest_nav": [1.0], "latest_date": ["2025-01-01"],
                  "category": ["Flexi Cap"]}).to_sql("schemes", con, index=False)
    n = nav_df(vals, start="2023-01-01")
    n["date"] = n.date.dt.strftime("%Y-%m-%d")
    n.to_sql("nav", con, index=False)
    con.close()


VALS = [100.0 + i * 0.1 for i in range(500)]


def test_main_without_file_unchanged_and_with_file_adds_log_row(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    _make_db(a / "mf.db", VALS)
    _make_db(b / "mf.db", VALS)
    main(str(a / "mf.db"), str(a / "out"))
    assert "O1 override" not in (a / "out" / "cleaning_log.csv").read_text()
    orig = VALS[100]
    pd.DataFrame([[1, "2023-04-11", orig, orig + 1, "s1", "s2", "r", "owner", "2026-12-09"]],
                 columns=COLS).to_csv(b / "nav_overrides.csv", index=False)
    main(str(b / "mf.db"), str(b / "out"))
    log = pd.read_csv(b / "out" / "cleaning_log.csv")
    assert log.rule.tolist() == ["O1 override"]
    # raw db untouched
    con = sqlite3.connect(b / "mf.db")
    assert con.execute("select nav from nav where date='2023-04-11'").fetchone()[0] == pytest.approx(orig)
    con.close()
    # no-file outputs identical for untouched tables other than the changed rows
    ra, rb = (pd.read_csv(p / "out" / "drawdown_daily.csv") for p in (a, b))
    assert (ra.nav != rb.nav).sum() == 1


def test_main_mismatch_stops_run(tmp_path):
    _make_db(tmp_path / "mf.db", VALS)
    pd.DataFrame([[1, "2023-04-11", 5.0, 6.0, "s1", "s2", "r", "owner", "2026-12-09"]],
                 columns=COLS).to_csv(tmp_path / "nav_overrides.csv", index=False)
    with pytest.raises(ValueError):
        main(str(tmp_path / "mf.db"), str(tmp_path / "out"))


def test_load_overrides_missing_file_is_none(tmp_path):
    assert load_overrides(tmp_path / "mf.db") is None


def test_committed_override_file_schema():
    df = pd.read_csv(REAL_CSV)
    assert list(df.columns) == COLS
    assert len(df) >= 1
    assert (df.corrected_value != df.original_value).all()
    assert not df.duplicated(["scheme_code", "date"]).any()
    assert df[["source_1", "source_2", "reason", "approved_by", "approved_on"]].notna().all().all()
