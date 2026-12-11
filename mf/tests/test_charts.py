"""charts.py: the direct-label line chart and the category highlight, checked through the figure dict."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from charts import DIRECT_LABEL_MAX, Band, Line, highlight_colors, label_yshifts, line_chart  # noqa: E402
from theme import CAT_COLORS, HIGHLIGHT_MUTED_ALPHA  # noqa: E402

X = ["2024-01-31", "2024-02-29", "2024-03-31"]


def _line(name, end, color="#2E86C1", **kw):
    return Line(x=X, y=[0.10, 0.11, end], name=name, color=color, **kw)


def _fig(*args, **kw):
    return line_chart(*args, **kw).to_dict()


def _labels(fig):
    return fig["layout"].get("annotations", [])


def test_uses_the_mf_template_with_no_legend_and_automargin():
    fig = _fig([_line("A", 0.12)])
    assert fig["layout"]["template"]["layout"]["paper_bgcolor"] == "#FAF9F6"   # the "mf" template, not plotly's
    assert fig["layout"]["showlegend"] is False
    assert fig["layout"]["xaxis"]["automargin"] is True and fig["layout"]["yaxis"]["automargin"] is True
    assert not fig["layout"].get("title", {}).get("text")


def test_each_line_is_labelled_at_its_right_end_in_its_colour():
    fig = _fig([_line("Fund A", 0.12, "#C0392B"), _line("Fund B", 0.30, "#16A085", label="B")])
    labels = {a["text"]: a for a in _labels(fig)}
    assert set(labels) == {"Fund A", "B"}                 # label defaults to the name, can be overridden
    a = labels["Fund A"]
    assert (a["x"], a["y"], a["xanchor"], a["showarrow"]) == ("2024-03-31", 0.12, "left", False)
    assert a["font"]["color"] == "#C0392B"
    assert fig["layout"]["margin"]["r"] >= 100           # room for the labels to the right of the plot


def test_close_line_ends_are_pushed_apart_and_distant_ones_stay():
    fig = _fig([_line("A", 0.100), _line("B", 0.101), _line("C", 0.30)])
    by = {a["text"]: a for a in _labels(fig)}
    assert by["A"].get("yshift", 0) == 0 and by["C"].get("yshift", 0) == 0
    assert by["B"]["yshift"] > 10


def test_band_is_a_filled_p25_p75_area_in_the_given_colour_and_labelled():
    band = Band(x=X, lower=[0.05, 0.06, 0.07], upper=[0.15, 0.16, 0.17], color="#2E86C1")
    fig = _fig([_line("Median", 0.12)], band=band)
    upper, lower, median = fig["data"]
    assert upper["y"] == [0.15, 0.16, 0.17] and upper["line"]["width"] == 0
    assert lower["fill"] == "tonexty" and lower["fillcolor"] == "rgba(46,134,193,0.18)"
    assert lower["name"] == "Middle 50% of funds" and median["name"] == "Median"
    band_label = next(a for a in _labels(fig) if a["text"] == "Middle 50% of funds")
    assert band_label["y"] == 0.17


def test_above_six_lines_there_are_no_end_labels_and_hover_names_the_line():
    assert DIRECT_LABEL_MAX == 6
    six = _fig([_line(f"Fund {i}", 0.1 + i / 10) for i in range(6)])
    assert len(_labels(six)) == 6
    seven = _fig([_line(f"Fund {i}", 0.1 + i / 10) for i in range(7)])
    assert _labels(seven) == []
    for i, trace in enumerate(seven["data"]):
        assert f"Fund {i}" in trace["hovertemplate"]


def test_line_styles_and_custom_hover_are_kept():
    fig = _fig([_line("Invested", 0.12, shape="hv", customdata=["₹1", "₹2", "₹3"],
                      hovertemplate="Invested %{customdata}<extra></extra>"),
                _line("Index", 0.2, dash="dash", width=3)])
    inv, ix = fig["data"]
    assert inv["line"]["shape"] == "hv" and inv["customdata"] == ["₹1", "₹2", "₹3"]
    assert inv["hovertemplate"] == "Invested %{customdata}<extra></extra>"
    assert ix["line"]["dash"] == "dash" and ix["line"]["width"] == 3


def test_x_axis_ends_just_past_the_last_point_and_y_uses_the_given_format_or_ticks():
    fig = _fig([_line("A", 0.12)])
    lo, hi = fig["layout"]["xaxis"]["range"]
    assert lo == "2024-01-31" and "2024-03-31" < hi <= "2024-05-31"
    assert fig["layout"]["yaxis"]["tickformat"] == ".0%"
    fig = _fig([_line("A", 0.12)], y_ticks=([0, 1], ["₹0", "₹1"]), y_range=[0, 1])
    assert fig["layout"]["yaxis"]["tickvals"] == [0, 1] and fig["layout"]["yaxis"]["ticktext"] == ["₹0", "₹1"]
    assert fig["layout"]["yaxis"]["range"] == [0, 1]


def test_label_yshifts_spread_close_labels_apart():
    assert label_yshifts([0.10, 0.30], y_span=0.38, plot_px=380, min_gap=16) == [0, 0]
    shifts = label_yshifts([0.100, 0.105, 0.300], y_span=0.38, plot_px=380, min_gap=16)
    pos = [y * 1000 + d for y, d in zip([0.100, 0.105, 0.300], shifts)]
    assert pos[1] - pos[0] == pytest.approx(16) and shifts[2] == 0


# --- category highlight ---

def test_selected_category_keeps_its_colour_and_the_rest_are_muted():
    cats = ["Mid Cap", "Small Cap", "ELSS"]
    colors = highlight_colors(cats, "Small Cap")
    assert colors[1] == CAT_COLORS["Small Cap"]
    assert colors[0] == f"rgba(230,126,34,{HIGHLIGHT_MUTED_ALPHA:g})"     # #E67E22 faded
    assert colors[2] == f"rgba(142,68,173,{HIGHLIGHT_MUTED_ALPHA:g})"     # #8E44AD faded
    assert 0 < HIGHLIGHT_MUTED_ALPHA < 1


@pytest.mark.parametrize("selected", [None, "", "Not a category"])
def test_with_nothing_selected_every_category_keeps_its_colour(selected):
    cats = ["Mid Cap", "ELSS"]
    assert highlight_colors(cats, selected) == [CAT_COLORS["Mid Cap"], CAT_COLORS["ELSS"]]
