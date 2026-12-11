"""Text-label placement for a small bubble chart (no Streamlit).

Plotly puts each label at one of nine positions relative to its marker and does no collision handling, so two
bubbles close together print their names on top of each other. `label_positions` picks a position per label from
the data alone: it estimates the label boxes and marker discs in pixels on a plot of a few reference widths
(narrow phone to wide desktop, same axis ranges) and takes, label by label, the first position that overlaps
nothing at any of them. Nothing here knows a category name or a number.
"""
from __future__ import annotations

import math

BUBBLE_MAX_PX = 20                  # diameter of the largest bubble (the chart's sizeref is built from it)
LABEL_FONT_PX = 11                  # label font size; smaller than the 12px default so labels crowd less
CHAR_PX = 0.62 * LABEL_FONT_PX      # estimated advance of one character
LABEL_H_PX = 1.35 * LABEL_FONT_PX
GAP_PX = 3                          # clear space between a marker and its label
PLOT_H_PX = 340                     # approx. plot height of a default-height chart
REFERENCE_WIDTHS = (300, 460, 760, 1200)   # plot widths (px) checked: phone .. wide desktop
RIGHT_SPILL_PX = 60                 # a label may run this far past the right edge (the chart's right margin)
RANGE_PAD = 0.14                    # axis range = data range widened by this share on each side
# Preferred first; the order is the tie-break.
POSITIONS = ("top center", "bottom center", "middle right", "middle left",
             "top right", "bottom right", "top left", "bottom left")


def padded_range(values, pad: float = RANGE_PAD) -> list[float]:
    """[lo, hi] of `values` widened by `pad` of the span on each side (a constant gets +-1 unit of its own scale)."""
    lo, hi = min(values), max(values)
    span = hi - lo or (abs(lo) or 1.0) * 0.1
    return [lo - span * pad, hi + span * pad]


def bubble_px(n: float, n_max: float) -> float:
    """Diameter in px of a bubble whose area is proportional to `n` (the largest, `n_max`, is BUBBLE_MAX_PX)."""
    return BUBBLE_MAX_PX * math.sqrt(n / n_max) if n_max else BUBBLE_MAX_PX


def _px(values, rng, size_px, flip=False):
    lo, hi = rng
    out = [(v - lo) / (hi - lo) * size_px for v in values]
    return [size_px - o for o in out] if flip else out


def _box(position, cx, cy, r, w, h):
    """(left, top, right, bottom) of a label of size w x h at `position` around a marker of radius r at (cx, cy)."""
    d = r * 0.7071 + GAP_PX          # diagonal offset
    v, _, hz = position.partition(" ")
    if position == "top center":
        return cx - w / 2, cy - r - GAP_PX - h, cx + w / 2, cy - r - GAP_PX
    if position == "bottom center":
        return cx - w / 2, cy + r + GAP_PX, cx + w / 2, cy + r + GAP_PX + h
    if position == "middle right":
        return cx + r + GAP_PX, cy - h / 2, cx + r + GAP_PX + w, cy + h / 2
    if position == "middle left":
        return cx - r - GAP_PX - w, cy - h / 2, cx - r - GAP_PX, cy + h / 2
    top = v == "top"
    top_y = cy - d - h if top else cy + d
    left_x = cx + d if hz == "right" else cx - d - w
    return left_x, top_y, left_x + w, top_y + h


def _geometry(xs, ys, sizes, width, x_range, y_range):
    cx = _px(xs, x_range, width)
    cy = _px(ys, y_range, PLOT_H_PX, flip=True)
    return cx, cy, [s / 2 for s in sizes]


def label_boxes(xs, ys, texts, sizes, positions, width, x_range=None, y_range=None):
    """([label boxes], [marker squares]) in px for the given `positions` on a plot `width` px wide.
    Axis ranges default to padded_range of the data (the chart sets the same ranges)."""
    x_range = x_range or padded_range(list(xs))
    y_range = y_range or padded_range(list(ys))
    cx, cy, rad = _geometry(xs, ys, sizes, width, x_range, y_range)
    boxes = [_box(p, x, y, r, len(t) * CHAR_PX, LABEL_H_PX) for p, x, y, r, t in zip(positions, cx, cy, rad, texts)]
    markers = [(x - r, y - r, x + r, y + r) for x, y, r in zip(cx, cy, rad)]
    return boxes, markers


def _hit(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _outside(box, width) -> bool:
    return box[0] < 0 or box[2] > width + RIGHT_SPILL_PX or box[1] < 0 or box[3] > PLOT_H_PX


def label_positions(xs, ys, texts, sizes, x_range=None, y_range=None) -> list[str]:
    """One Plotly `textposition` per point so that no label overlaps another label, any marker, or the plot's
    edge at any REFERENCE_WIDTHS (best effort: when no position is clear, the one with the fewest overlaps).
    Crowded points (nearest neighbour first) choose first. `sizes`: marker diameters in px."""
    n = len(xs)
    if n == 0:
        return []
    x_range = x_range or padded_range(list(xs))
    y_range = y_range or padded_range(list(ys))
    geo = {w: _geometry(xs, ys, sizes, w, x_range, y_range) for w in REFERENCE_WIDTHS}
    ref = geo[REFERENCE_WIDTHS[0]]

    def nearest(i):
        return min((math.dist((ref[0][i], ref[1][i]), (ref[0][j], ref[1][j])) for j in range(n) if j != i),
                   default=math.inf)

    chosen: dict[int, str] = {}
    for i in sorted(range(n), key=lambda k: (nearest(k), k)):
        w_txt = len(texts[i]) * CHAR_PX
        best, best_cost = POSITIONS[0], math.inf
        for rank, pos in enumerate(POSITIONS):
            cost = rank * 0.01
            for w, (cx, cy, rad) in geo.items():
                box = _box(pos, cx[i], cy[i], rad[i], w_txt, LABEL_H_PX)
                cost += 5 * _outside(box, w)
                for j in range(n):
                    if j != i and _hit(box, (cx[j] - rad[j], cy[j] - rad[j], cx[j] + rad[j], cy[j] + rad[j])):
                        cost += 1
                for j, other in chosen.items():
                    if _hit(box, _box(other, cx[j], cy[j], rad[j], len(texts[j]) * CHAR_PX, LABEL_H_PX)):
                        cost += 1
            if cost < best_cost:
                best, best_cost = pos, cost
        chosen[i] = best
    return [chosen[i] for i in range(n)]
