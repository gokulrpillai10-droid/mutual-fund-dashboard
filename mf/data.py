"""Read-only access to data/dash.db shared by every page. All values go through bound `?` parameters."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

DB = Path(__file__).parent / "data" / "dash.db"


def read_rows(sql: str, params: tuple = (), db: Path | None = None) -> pd.DataFrame:
    """Uncached read-only query (bound parameters only) on `db` (default: dash.db); raises sqlite3.Error as is."""
    with sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=10) as con:
        return pd.read_sql_query(sql, con, params=params)


@st.cache_data(show_spinner=False)
def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Run a read-only SQL query. All values go through bound parameters."""
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=10) as con:
        return pd.read_sql_query(sql, con, params=params)


def in_clause(codes: list) -> str:
    """Placeholder list '?,?,?' for an IN (...) clause; the values themselves are passed as parameters."""
    return ",".join("?" * len(codes))
