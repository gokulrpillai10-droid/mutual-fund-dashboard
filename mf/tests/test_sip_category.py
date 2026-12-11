"""Category SIP view: per-category median XIRR and fund count; bar-click selection."""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

from sip_view import category_sip_stats  # noqa: E402
from state import CATEGORY_KEY  # noqa: E402  (the shared category key; was "sip_cat" before T004)
from theme import CAT_COLORS as COLORS  # noqa: E402  (palette values pinned in test_theme_ui.py)

APP = str(MF / "app.py")
DB = MF / "data" / "dash.db"
BAR_TRACE = "Median SIP XIRR"


def _frame(rows):
    return pd.DataFrame(rows, columns=["category", "xirr"])


def _by_cat(stats):
    return stats.set_index("category")


def test_median_and_count_per_category():
    df = _frame([
        ("Index Fund", 0.10), ("Index Fund", 0.12), ("Index Fund", 0.14),
        ("Small Cap", 0.20), ("Small Cap", 0.11), ("Small Cap", 0.15), ("Small Cap", 0.05),
        ("Large Cap", 0.13), ("Large Cap", 0.09),
    ])
    s = _by_cat(category_sip_stats(df))
    assert s.loc["Small Cap", "median"] == pytest.approx(0.13)   # (0.11 + 0.15) / 2
    assert s.loc["Small Cap", "n"] == 4
    assert s.loc["Large Cap", "median"] == pytest.approx(0.11)
    assert s.loc["Large Cap", "n"] == 2
    assert s.loc["Index Fund", "median"] == pytest.approx(0.12)
    assert s.loc["Index Fund", "n"] == 3


def test_missing_xirr_is_not_counted():
    df = _frame([("Index Fund", 0.10), ("Mid Cap", 0.2), ("Mid Cap", float("nan"))])
    s = _by_cat(category_sip_stats(df))
    assert s.loc["Mid Cap", "n"] == 1


# --- page: category bar chart on the real dashboard DB ---


def _db_medians(day, horizon):
    with sqlite3.connect(DB) as con:
        df = pd.read_sql("""SELECT d.category, s.xirr FROM sip_trailing s JOIN dim_scheme d USING (scheme_code)
                            WHERE s.sip_day = ? AND s.horizon_y = ?""", con, params=(day, horizon))
    return df.groupby("category").xirr.median()


def _sip_page():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("SIP returns").run()
    assert len(at.exception) == 0, list(at.exception)
    return at


def _bar_chart(at):
    for chart in at.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        for trace in spec["data"]:
            if trace.get("name") == BAR_TRACE:
                return chart, spec, trace
    raise AssertionError("category bar chart not found on SIP returns")


def _bar(at):
    _, spec, trace = _bar_chart(at)
    return spec, trace


def test_bar_chart_has_one_bar_per_category_with_its_colour_and_the_mf_template():
    at = _sip_page()
    spec, trace = _bar(at)
    med = _db_medians(1, 5)
    assert trace["type"] == "bar" and trace["orientation"] == "h"
    assert sorted(trace["y"]) == sorted(med.index)
    assert dict(zip(trace["y"], trace["x"])) == pytest.approx(med.to_dict())
    selected = at.button_group(key=CATEGORY_KEY).value
    for cat, color in zip(trace["y"], trace["marker"]["color"]):
        # Selected category in full colour; others muted (same hue, lower alpha).
        if cat == selected:
            assert color.upper() == COLORS[cat]
        else:
            assert color.startswith("rgba(") and color.endswith(",0.35)"), (cat, color)
    lay = spec["layout"]["template"]["layout"]
    assert lay["font"]["family"].startswith("Inter") and lay["paper_bgcolor"] == "#FAF9F6"
    labels = " ".join(_tick_labels(spec).values())
    assert "n=" in labels and "beats index" not in labels and "benchmark" not in labels
    # Outside the bar only the median: long labels there were clipped at phone width (browser QA).
    assert trace["text"] == [f"{x:.1%}" for x in trace["x"]]


def test_changing_horizon_changes_the_medians():
    at = _sip_page()
    _, five = _bar(at)
    at.button_group(key="sip_h").set_value("3Y").run()
    assert len(at.exception) == 0
    _, three = _bar(at)
    assert dict(zip(three["y"], three["x"])) == pytest.approx(_db_medians(1, 3).to_dict())
    assert dict(zip(three["y"], three["x"])) != dict(zip(five["y"], five["x"]))


def test_selecting_a_category_moves_the_emphasis():
    at = _sip_page()
    other = next(o for o in at.button_group(key=CATEGORY_KEY).options if o != at.button_group(key=CATEGORY_KEY).value)
    at.button_group(key=CATEGORY_KEY).set_value(other).run()
    _, trace = _bar(at)
    colors = dict(zip(trace["y"], trace["marker"]["color"]))
    assert colors[other].upper() == COLORS[other]


def test_axis_labels_get_room_for_any_length():
    # Category names on the y-axis were clipped by the template's 8px left margin.
    spec, _ = _bar(_sip_page())
    assert spec["layout"]["yaxis"]["automargin"] is True
    assert spec["layout"]["xaxis"]["automargin"] is True


def test_bar_chart_is_wired_for_click_selection_and_keeps_the_mf_template():
    chart, _, _ = _bar_chart(_sip_page())
    assert list(chart.proto.selection_mode)  # empty unless on_select is passed
    assert chart.proto.theme in ("", None)    # theme=None; "streamlit" would override template "mf"


def test_bar_label_shows_n_only_from_the_data():
    with sqlite3.connect(DB) as con:
        n, = con.execute("""SELECT COUNT(*) FROM sip_trailing s JOIN dim_scheme d USING (scheme_code)
                            WHERE d.category = 'Mid Cap' AND sip_day = 1 AND horizon_y = 5""").fetchone()
    spec, _ = _bar(_sip_page())
    label = _tick_labels(spec)["Mid Cap"]
    assert label.startswith("Mid Cap<br>")
    assert f"n={n}" in label and "beat" not in label


def _tick_labels(spec):
    """{category: y-axis tick label}; the second line carries the fund count n."""
    y = spec["layout"]["yaxis"]
    return dict(zip(y["tickvals"], y["ticktext"]))


MIN_PLOT_PX = 180   # plot-area width left at a ~420px window once the two-line tick labels take their margin
PX_PER_CHAR = 7.5   # generous width of a 13px Inter character


def test_outside_bar_labels_fit_a_narrow_plot():
    _, trace = _bar(_sip_page())
    spec, _ = _bar(_sip_page())
    lo, hi = spec["layout"]["xaxis"]["range"]
    for x, text in zip(trace["x"], trace["text"]):
        room_px = (hi - max(x, 0)) / (hi - lo) * MIN_PLOT_PX
        assert len(text) * PX_PER_CHAR <= room_px, (text, room_px)
