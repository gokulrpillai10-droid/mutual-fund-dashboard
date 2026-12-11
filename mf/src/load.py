"""Load raw mfapi JSON into SQLite with validation. Writes data/mf.db and data/dq_report.csv."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd

MAX_DAILY_MOVE = 0.20  # flag |daily NAV change| above 20%


def load_scheme(path: Path) -> pd.DataFrame:
    payload = json.loads(path.read_text())
    df = pd.DataFrame(payload["data"])
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df["scheme_code"] = int(path.stem)
    return df[["scheme_code", "date", "nav"]]


def main(universe: str, raw_dir: str, db: str, dq_out: str) -> None:
    uni = pd.read_csv(universe)
    frames, dq = [], []
    for code in uni.scheme_code:
        df = load_scheme(Path(raw_dir) / f"{code}.json")
        n0 = len(df)
        bad_date, bad_nav = int(df.date.isna().sum()), int((df.nav.isna() | (df.nav <= 0)).sum())
        df = df.dropna(subset=["date", "nav"]).query("nav > 0")
        dups = int(df.duplicated(["scheme_code", "date"]).sum())
        df = df.drop_duplicates(["scheme_code", "date"]).sort_values("date")
        ret = df.nav.pct_change()
        jumps = int((ret.abs() > MAX_DAILY_MOVE).sum())
        gaps = int((df.date.diff().dt.days > 7).sum())
        dq.append(dict(scheme_code=code, rows_raw=n0, bad_date=bad_date, bad_nav=bad_nav,
                       duplicates=dups, jumps_over_20pct=jumps, gaps_over_7d=gaps,
                       first_date=df.date.min().date(), last_date=df.date.max().date(), rows=len(df)))
        frames.append(df)
    nav = pd.concat(frames, ignore_index=True)
    nav["date"] = nav["date"].dt.strftime("%Y-%m-%d")

    if Path(db).exists():
        Path(db).unlink()
    con = sqlite3.connect(db)
    uni.to_sql("schemes", con, index=False)
    nav.to_sql("nav", con, index=False)
    con.execute("CREATE UNIQUE INDEX ix_nav ON nav(scheme_code, date)")
    con.commit()
    con.close()
    pd.DataFrame(dq).to_csv(dq_out, index=False)
    print(f"schemes={len(uni)} nav_rows={len(nav)}")
    d = pd.DataFrame(dq)
    print(d[["bad_date", "bad_nav", "duplicates", "jumps_over_20pct", "gaps_over_7d"]].sum().to_string())


if __name__ == "__main__":
    main(*sys.argv[1:5])
