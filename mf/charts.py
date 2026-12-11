"""Shared chart builders (no Streamlit): the direct-label line chart and the category highlight.

Every figure uses template theme.TEMPLATE_NAME, no legend and automargin; titles are page text above the
chart (Plotly titles clip at phone width), so no builder sets one. Render with chart_ui.plot_chart (locked, no zoom or modebar).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import pandas as pd
import plotly.graph_objects as go

import plan_type
from formatting import hex_to_rgba
from theme import BAND_ALPHA, CAT_COLORS, HIGHLIGHT_MUTED_ALPHA, TEMPLATE_NAME

DIRECT_LABEL_MAX = 6     # above this many lines, end labels would pile up: names move to the hover only
LINE_LABEL_MARGIN = 150  # px right margin for the direct labels; fits "Middle 50% of funds" (tested)
LINE_PLOT_PX = 380       # approx. plot-area height (Plotly default 450px minus margins), for label spacing
LINE_LABEL_GAP = 16      # min px between direct labels at the line ends
LINE_X_PAD_DAYS = 15     # x-axis ends this far past the last point; labels sit in the right margin
CHART_TOP_PX = 16        # top margin of charts whose title is page text
NO_LABEL_MARGIN = 16     # right margin when there are no end labels (the template's)
BAND_NAME = "Middle 50% of funds"
LABEL_MAX_CHARS = 20     # fund end labels fit LINE_LABEL_MARGIN at 12px; longer names are cut at a word


@dataclass(frozen=True)
class Line:
    """One line. `label` is its end label (defaults to `name`); `hovertemplate` overrides the default hover."""
    x: Sequence
    y: Sequence
    name: str
    color: str
    label: str | None = None
    width: float = 2
    dash: str | None = None
    shape: str | None = None
    customdata: Sequence | None = None
    hovertemplate: str | None = None


@dataclass(frozen=True)
class Band:
    """A p25-p75 fill between `lower` and `upper` in `color` at theme.BAND_ALPHA, labelled at the upper end."""
    x: Sequence
    lower: Sequence
    upper: Sequence
    color: str
    name: str = BAND_NAME
    upper_name: str = "75th percentile"
    label: str | None = None


def label_yshifts(ys, y_span: float, plot_px: float, min_gap: float) -> list[float]:
    """Pixel y-shifts that keep direct labels at least `min_gap` px apart (labels pushed upward in order).

    ys: label positions in data units; y_span: the axis span in data units drawn over `plot_px` pixels.
    """
    scale = plot_px / y_span if y_span else 0.0
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    shifts, prev = [0.0] * len(ys), None
    for i in order:
        pos = ys[i] * scale
        if prev is not None and pos - prev < min_gap:
            shifts[i] = prev + min_gap - pos
            pos = prev + min_gap
        prev = pos
    return shifts


def line_chart(lines: Sequence[Line], band: Band | None = None, y_format: str = ".0%", hover_format: str = ".1%",
               y_ticks: tuple[list, list[str]] | None = None, y_range: list | None = None) -> go.Figure:
    """Lines (drawn in the given order, after the band) labelled at their right ends, de-overlapped.

    Above DIRECT_LABEL_MAX lines there are no end labels; the hover names each line. `y_ticks` = (tickvals,
    ticktext) replaces `y_format`; `y_range` fixes the y-axis (and the span used to space the labels).
    """
    fig = go.Figure()
    labels = []  # (x, y, text, colour)
    if band is not None:
        fig.add_scatter(x=list(band.x), y=list(band.upper), name=band.upper_name, line=dict(width=0),
                        hoverinfo="skip")
        fig.add_scatter(x=list(band.x), y=list(band.lower), name=band.name, fill="tonexty",
                        fillcolor=hex_to_rgba(band.color, BAND_ALPHA), line=dict(width=0), hoverinfo="skip")
        labels.append((band.x[-1], float(band.upper[-1]), band.label or band.name, band.color))
    for ln in lines:
        style = dict(color=ln.color, width=ln.width)
        if ln.dash:
            style["dash"] = ln.dash
        if ln.shape:
            style["shape"] = ln.shape
        fig.add_scatter(x=list(ln.x), y=list(ln.y), name=ln.name, line=style,
                        customdata=None if ln.customdata is None else list(ln.customdata),
                        hovertemplate=ln.hovertemplate or f"{ln.name} %{{y:{hover_format}}}<extra></extra>")
        labels.append((ln.x[-1], float(ln.y[-1]), ln.label or ln.name, ln.color))

    direct = len(lines) <= DIRECT_LABEL_MAX
    if direct:
        if y_range is not None:
            span = y_range[1] - y_range[0]
        else:
            ys = [float(v) for ln in lines for v in ln.y if pd.notna(v)]
            if band is not None:
                ys += [float(v) for v in (*band.lower, *band.upper) if pd.notna(v)]
            span = max(ys) - min(ys) if ys else 0.0
        shifts = label_yshifts([ly for _, ly, _, _ in labels], span, LINE_PLOT_PX, LINE_LABEL_GAP)
        for (lx, ly, text, c), dy in zip(labels, shifts):
            fig.add_annotation(x=lx, y=ly, text=text, showarrow=False, xanchor="left", xshift=6, yshift=dy,
                               font=dict(color=c, size=12))

    # Fixed x range: autorange would stretch the axis to fit the annotations, leaving empty years on the right.
    xs = pd.to_datetime([v for ln in lines for v in ln.x] + ([*band.x] if band is not None else []))
    x_range = [f"{xs.min():%Y-%m-%d}", f"{xs.max() + pd.Timedelta(days=LINE_X_PAD_DAYS):%Y-%m-%d}"]
    yaxis = dict(automargin=True)
    if y_ticks is not None:
        yaxis.update(tickvals=list(y_ticks[0]), ticktext=list(y_ticks[1]))
    else:
        yaxis["tickformat"] = y_format
    if y_range is not None:
        yaxis["range"] = list(y_range)
    fig.update_layout(template=TEMPLATE_NAME, showlegend=False,
                      margin=dict(r=LINE_LABEL_MARGIN if direct else NO_LABEL_MARGIN, t=CHART_TOP_PX),
                      xaxis=dict(automargin=True, range=x_range), yaxis=yaxis)
    return fig


def highlight_colors(categories, selected) -> list[str]:
    """One colour per category: CAT_COLORS for `selected`, the same hue faded (HIGHLIGHT_MUTED_ALPHA) for the
    rest. With nothing selected (None, or a category not in the list) every category keeps its own colour."""
    categories = list(categories)
    if selected not in categories:
        return [CAT_COLORS[c] for c in categories]
    return [CAT_COLORS[c] if c == selected else hex_to_rgba(CAT_COLORS[c], HIGHLIGHT_MUTED_ALPHA)
            for c in categories]


def _short(name: str, max_chars: int) -> str:
    """`name` without any "(...)" aside (former names), cut at a word boundary with "…" to `max_chars`."""
    base = name.split("(")[0].strip() or name
    if len(base) <= max_chars:
        return base
    cut = base[:max_chars - 1]
    if base[max_chars - 1] != " " and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip() + "…"


def fund_names(funds: pd.DataFrame, max_chars: int = LABEL_MAX_CHARS) -> pd.DataFrame:
    """`funds` with display_name (the table cell: a name repeated in the category gets " (code)"; a flagged fund
    starts with plan_type.MARKER), hover_name (the same without the marker but with the full plan-type text, for
    hover, the detail header and the journey title) and label (the chart end label: the short name, keeping the
    code of a repeated name, one line, with the marker at the start for a flagged fund; at most max_chars)."""
    dup = funds.scheme_name.duplicated(keep=False)
    code = " (" + funds.scheme_code.astype(str) + ")"
    display = funds.scheme_name.where(~dup, funds.scheme_name + code)
    flagged = funds.scheme_code.map(lambda c: plan_type.is_unverified(c))
    label = [(plan_type.MARKER if f else "") + _short(n, max_chars - len(c) * d - len(plan_type.MARKER) * f) + (c if d else "")
             for n, c, d, f in zip(funds.scheme_name, code, dup, flagged)]
    hover = display.where(~flagged, display + plan_type.SUFFIX)
    display = display.where(~flagged, plan_type.MARKER + display)
    return funds.assign(display_name=display, hover_name=hover, label=label)
