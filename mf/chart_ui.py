"""The one place a chart is rendered (T010 ticket 13).

On a phone a chart zoomed or panned by accident, was hard to get back, and fought page scrolling. Every chart is
locked: no axis zoom or pan, no drag mode, no scroll or double-click zoom, no modebar. Hover tooltips and click
selection are untouched. `lock_figure` and `CHART_CONFIG` are Streamlit-free (unit-tested); every page and helper
renders through `plot_chart`, and tests/test_chart_ui.py fails if `st.plotly_chart` is called anywhere else.
"""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

# No modebar at all: a download-image button could not be judged safe for touch, so none is shown.
CHART_CONFIG = {
    "scrollZoom": False,
    "doubleClick": False,
    "displayModeBar": False,
    "displaylogo": False,
    "modeBarButtonsToRemove": ["zoom2d", "pan2d", "select2d", "lasso2d", "zoomIn2d", "zoomOut2d",
                               "autoScale2d", "resetScale2d"],
}


def lock_figure(fig: go.Figure) -> go.Figure:
    """Fix every x and y axis (also subplot axes) and turn drag mode off; returns the same figure."""
    fig.update_layout(dragmode=False, xaxis=dict(fixedrange=True), yaxis=dict(fixedrange=True))
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


def plot_chart(fig: go.Figure, key: str, **kwargs):
    """Render `fig` locked, with CHART_CONFIG; kwargs (selection_mode, on_select) pass through."""
    return st.plotly_chart(lock_figure(fig), theme=None, width="stretch", key=key, config=CHART_CONFIG, **kwargs)
