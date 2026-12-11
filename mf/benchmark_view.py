"""Benchmark mode: the single reader of dash.db's `bench_meta` table (no Streamlit, read-only).

Comparisons with a benchmark are shown ONLY when bench_meta holds exactly one row, key 'mode', value exactly 'tri',
AND a benchmark is configured. This build has no configured benchmark (CONFIGURED_BENCHMARK is None) and no page
holds comparison code, so every page is in the "no benchmark" state whatever the table says. Anything unexpected
(no table, no rows, two rows, another key or value, any sqlite error) also reads as hidden: the check fails closed.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from data import read_rows

CONFIGURED_BENCHMARK = None   # no benchmark series is configured in this build; "tri" alone cannot enable anything
MODE_KEY = "mode"


def benchmark_mode(db: Path | None = None) -> str | None:
    """'off' or 'tri' when bench_meta holds exactly one row (key 'mode') with exactly that value; else None."""
    try:
        rows = read_rows("SELECT key, value FROM bench_meta", db=db)
    except (sqlite3.Error, ValueError, OSError):
        return None
    if len(rows) != 1 or rows.key.iloc[0] != MODE_KEY or rows.value.iloc[0] not in ("off", "tri"):
        return None
    return rows.value.iloc[0]


def comparisons_shown(db: Path | None = None) -> bool:
    """True only for mode 'tri' with a configured benchmark. Never True in this build."""
    return benchmark_mode(db) == "tri" and CONFIGURED_BENCHMARK is not None
