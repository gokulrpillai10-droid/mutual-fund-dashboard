"""Load the metric CSVs from out/ into data/dash.db (SQLite) with indexes, for the Streamlit app."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd

TABLES = {
    "dim_scheme": "dim_scheme.csv",
    "scheme_summary": "scheme_summary.csv",
    "rolling_returns": "rolling_returns.csv",
    "drawdown_daily": "drawdown_daily.csv",
    "category_summary": "category_summary.csv",
    "category_rolling_3y": "category_rolling_3y.csv",
    "cleaning_log": "cleaning_log.csv",
    "sip_trailing": "sip_trailing.csv",
    "sip_rolling_category": "sip_rolling_category.csv",
    "sip_journey": "sip_journey.csv",
}
INDEXES = [
    "CREATE INDEX ix_rr ON rolling_returns(scheme_code, date)",
    "CREATE INDEX ix_dd ON drawdown_daily(scheme_code, date)",
    "CREATE UNIQUE INDEX ix_dim ON dim_scheme(scheme_code)",
    "CREATE INDEX ix_sip_tr ON sip_trailing(sip_day, horizon_y, scheme_code)",
    "CREATE INDEX ix_sip_rc ON sip_rolling_category(sip_day, horizon_y, category, end_month)",
    "CREATE INDEX ix_sip_j ON sip_journey(sip_day, horizon_y, scheme_code)",
]


def main(out_dir: str, db: str) -> None:
    if Path(db).exists():
        Path(db).unlink()
    con = sqlite3.connect(db)
    for table, fname in TABLES.items():
        df = pd.read_csv(Path(out_dir) / fname)
        df.to_sql(table, con, index=False)
        print(f"{table}: {len(df):,} rows")
    for stmt in INDEXES:
        con.execute(stmt)
    con.commit()
    con.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
