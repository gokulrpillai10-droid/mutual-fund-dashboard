"""Narrow-width table helpers: the name column stays pinned (visible while the grid scrolls sideways).

Only the name column is pinned, at its natural width and in its original position: a fixed pin width would cut
long fund names at desktop, and moving a key column next to the name would change the column order there.
Streamlit drops pinning when the pinned columns exceed 60% of the grid, so a very long name at a 400px window
simply scrolls like any other column; the scroll hint (below) covers that case.
"""
from __future__ import annotations

SCROLL_HINT = "Scroll sideways for more columns."


def pin_plan(columns, name: str) -> list[str]:
    """The columns to pin: [name] when the table has it, else none."""
    return [name] if name in list(columns) else []


def pinned_config(columns, name: str) -> dict:
    """st.dataframe column_config pinning the name column (see pin_plan); no other column is configured."""
    import streamlit as st
    return {c: st.column_config.Column(pinned=True) for c in pin_plan(columns, name)}


def scroll_hint(name: str) -> None:
    """The 'scroll sideways' line under a wide table; CSS (ui.narrow_css) shows it at narrow widths only."""
    import streamlit as st
    with st.container(key=f"scroll_hint_{name}"):
        st.caption(SCROLL_HINT)
