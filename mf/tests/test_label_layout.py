"""Label placement for the Overview bubble chart: pure geometry, no Streamlit."""
import sqlite3
from pathlib import Path

import pytest

import label_layout as ll

DB = Path(__file__).resolve().parents[1] / "data" / "dash.db"


def _overlap(a, b):
    """Rectangles (left, top, right, bottom) in px; True when they share area."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _layout(xs, ys, texts, sizes, positions, width):
    return ll.label_boxes(xs, ys, texts, sizes, positions, width)


def _collisions(xs, ys, texts, sizes, positions, width):
    """(label-label pairs, label-marker pairs) that overlap, measured independently of the placement cost."""
    boxes, markers = _layout(xs, ys, texts, sizes, positions, width)
    pairs = [(i, j) for i in range(len(boxes)) for j in range(i + 1, len(boxes)) if _overlap(boxes[i], boxes[j])]
    hits = [(i, j) for i in range(len(boxes)) for j in range(len(markers))
            if i != j and _overlap(boxes[i], markers[j])]
    return pairs, hits


def test_every_point_gets_exactly_one_known_position():
    pos = ll.label_positions([0, 1, 2], [0, 1, 0], ["A", "B", "C"], [10, 10, 10])
    assert len(pos) == 3 and set(pos) <= set(ll.POSITIONS)


def test_no_points_gives_no_positions():
    assert ll.label_positions([], [], [], []) == []


def test_two_near_identical_points_get_different_non_overlapping_labels():
    xs, ys, texts, sizes = [0.0, 0.01, 1.0], [0.0, 0.0, 1.0], ["Large Cap", "Aggressive Hybrid", "Far"], [20, 18, 10]
    pos = ll.label_positions(xs, ys, texts, sizes)
    assert pos[0] != pos[1]
    for w in ll.REFERENCE_WIDTHS:
        assert _collisions(xs, ys, texts, sizes, pos, w) == ([], [])


def test_is_deterministic_and_uses_only_the_data():
    args = ([0, 0.02, 0.5, 0.51], [0, 0.01, 0.4, 0.41], ["a", "bb", "ccc", "dddd"], [10, 20, 15, 5])
    assert ll.label_positions(*args) == ll.label_positions(*args)


def test_a_lone_point_keeps_the_preferred_position():
    assert ll.label_positions([1.0], [1.0], ["Only"], [10]) == [ll.POSITIONS[0]]


def test_a_single_value_axis_does_not_divide_by_zero():
    assert len(ll.label_positions([1.0, 1.0], [2.0, 2.0], ["A", "B"], [10, 10])) == 2


def test_padded_range_widens_both_ends_and_survives_a_constant():
    lo, hi = ll.padded_range([-0.4, -0.1])
    assert lo < -0.4 and hi > -0.1
    lo, hi = ll.padded_range([0.2])
    assert lo < 0.2 < hi


@pytest.mark.skipif(not DB.exists(), reason="dash.db not built")
def test_overview_category_labels_do_not_collide_at_any_reference_width():
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT category, median_max_dd_5y, median_5y, n_schemes FROM category_summary").fetchall()
    con.close()
    assert len(rows) >= 2
    texts = [r[0] for r in rows]
    xs, ys = [r[1] for r in rows], [r[2] for r in rows]
    top = max(r[3] for r in rows)
    sizes = [ll.bubble_px(r[3], top) for r in rows]
    pos = ll.label_positions(xs, ys, texts, sizes)
    assert len(pos) == len(rows)          # every category stays labelled
    for w in (300, 360, 600, 1000, 1400):
        assert _collisions(xs, ys, texts, sizes, pos, w) == ([], []), w


def test_bubble_px_scales_with_the_square_root_of_the_count():
    assert ll.bubble_px(20, 20) == pytest.approx(ll.BUBBLE_MAX_PX)
    assert ll.bubble_px(5, 20) == pytest.approx(ll.BUBBLE_MAX_PX / 2)
