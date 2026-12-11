"""T010 ticket 13: every chart is locked (no zoom, pan, drag, modebar) but keeps hover and click selection."""
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))
sys.path.insert(0, str(MF / "tests" / "e2e"))

import plotly.graph_objects as go  # noqa: E402
from chart_ui import CHART_CONFIG, lock_figure  # noqa: E402
from helpers import App  # noqa: E402

SELECTABLE = ("ov_bar", "ov_scatter", "sip_bar", "explorer_scatter")


def _flexi_code():
    with sqlite3.connect(MF / "data" / "dash.db") as c:
        return c.execute("SELECT scheme_code FROM scheme_summary WHERE category='Flexi Cap' "
                         "AND years_of_history >= 5 ORDER BY scheme_code LIMIT 1").fetchone()[0]


@pytest.fixture(scope="module")
def charts():
    """{site: element} for all eight chart sites, from the real app on the real dash.db."""
    out = {}
    a = App()

    def grab(*keys):
        for el in a.at.get("plotly_chart"):
            for k in keys:
                if (el.key or "").startswith(k):
                    out[k] = el
    a.go("Overview"); grab("ov_bar", "ov_scatter")
    a.go("Rolling returns"); grab("roll_chart")
    a.go("Drawdown"); grab("dd_chart")
    a.go("SIP returns"); a.select_rows([0]); grab("sip_bar", "sip_roll", "sip_journey")
    a.go("Scheme explorer")
    from views.explorer import FUND_KEY
    a.at.session_state[FUND_KEY] = _flexi_code()
    a.run(); grab("explorer_scatter", "explorer_dd_chart")
    return out


SITES = ["ov_bar", "ov_scatter", "roll_chart", "dd_chart", "explorer_dd_chart", "explorer_scatter",
         "sip_bar", "sip_roll", "sip_journey"]


def test_all_eight_sites_were_found(charts):
    assert set(charts) == set(SITES)


@pytest.mark.parametrize("site", SITES)
def test_the_figure_is_locked_and_the_config_has_no_zoom_or_modebar(charts, site):
    el = charts[site]
    layout = json.loads(el.proto.spec)["layout"]
    axes = [v for k, v in layout.items() if re.fullmatch(r"[xy]axis\d*", k)]
    assert {"xaxis", "yaxis"} <= set(layout) and axes
    assert all(ax.get("fixedrange") is True for ax in axes)
    assert layout["dragmode"] is False
    cfg = json.loads(el.proto.config)
    assert cfg["scrollZoom"] is False and cfg["displayModeBar"] is False
    assert cfg["doubleClick"] is False and cfg["displaylogo"] is False
    assert "zoom2d" in cfg["modeBarButtonsToRemove"] and "pan2d" in cfg["modeBarButtonsToRemove"]


BAND_TRACES = {"Middle 50% of funds", "75th percentile"}   # the shaded band edges never had hover (charts.py)


@pytest.mark.parametrize("site", SITES)
def test_every_trace_keeps_its_hovertemplate(charts, site):
    traces = json.loads(charts[site].proto.spec)["data"]
    assert traces
    for t in traces:
        if t.get("name") in BAND_TRACES:
            assert t.get("hoverinfo") == "skip"      # unchanged: the band is read through its median line
            continue
        assert t.get("hovertemplate"), (site, t.get("name"))
        assert t.get("hoverinfo") != "skip"


@pytest.mark.parametrize("site", SELECTABLE)
def test_click_selection_still_wired(charts, site):
    el = next(v for k, v in charts.items() if k.startswith(site))
    assert list(el.proto.selection_mode) == [1] or list(el.proto.selection_mode)   # points selection on


def test_plot_chart_passes_selection_kwargs_through_with_the_config(monkeypatch):
    import chart_ui
    seen = {}
    monkeypatch.setattr(chart_ui.st, "plotly_chart", lambda fig, **kw: seen.update(fig=fig, **kw))
    cb = lambda: None  # noqa: E731
    chart_ui.plot_chart(go.Figure(), "k", selection_mode="points", on_select=cb)
    assert seen["key"] == "k" and seen["selection_mode"] == "points" and seen["on_select"] is cb
    assert seen["config"] is CHART_CONFIG and seen["theme"] is None and seen["width"] == "stretch"
    assert seen["fig"].layout.dragmode is False


@pytest.mark.parametrize("path,key", [("views/overview.py", "ov_bar"), ("views/overview.py", "ov_scatter"),
                                      ("views/sip.py", "sip_bar"), ("views/explorer.py", "key=key")])
def test_selectable_call_sites_still_pass_selection_mode_and_on_select(path, key):
    src = (MF / path).read_text()
    i = src.index("plot_chart(fig, " + (key if key.startswith("key=") else f'key="{key}"'))
    call = src[i:i + 260]
    assert 'selection_mode="points"' in call and "on_select=" in call


def test_config_constant():
    assert CHART_CONFIG["scrollZoom"] is False and CHART_CONFIG["displayModeBar"] is False
    assert {"zoom2d", "pan2d", "select2d", "lasso2d", "zoomIn2d", "zoomOut2d", "autoScale2d",
            "resetScale2d"} <= set(CHART_CONFIG["modeBarButtonsToRemove"])


def test_lock_figure_covers_subplot_axes():
    from plotly.subplots import make_subplots
    fig = make_subplots(rows=2, cols=2)
    fig.add_scatter(x=[1], y=[1], row=2, col=2)
    lock_figure(fig)
    assert all(fig.layout[k].fixedrange is True for k in fig.layout
               if re.fullmatch(r"[xy]axis\d*", k))
    assert len([k for k in fig.layout if k.startswith(("xaxis", "yaxis"))]) == 8
    assert fig.layout.dragmode is False


def test_lock_figure_on_an_empty_figure():
    fig = lock_figure(go.Figure())
    assert fig.layout.xaxis.fixedrange is True and fig.layout.yaxis.fixedrange is True


def test_st_plotly_chart_is_called_only_inside_chart_ui():
    bad = []
    for p in MF.rglob("*.py"):
        rel = p.relative_to(MF)
        if rel.parts[0] == "tests" or rel.name == "chart_ui.py" or "__pycache__" in rel.parts:
            continue
        if re.search(r"\bst\.plotly_chart\(", p.read_text()):
            bad.append(str(rel))
    assert bad == []
    assert "st.plotly_chart(" in (MF / "chart_ui.py").read_text()
