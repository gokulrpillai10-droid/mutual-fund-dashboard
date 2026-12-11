"""AppTest: Overview scatter labels may render outside the plot area so none (e.g. "Corporate Bond") is clipped."""
import json
from pathlib import Path

APP = str(Path(__file__).parent.parent / "app.py")


def _overview_scatter_spec() -> dict:
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    for chart in at.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        if spec["data"] and spec["data"][0].get("type") == "scatter":
            return spec
    raise AssertionError("Overview scatter chart not found")


def test_scatter_labels_not_clipped_to_axes():
    spec = _overview_scatter_spec()
    assert {t["name"] for t in spec["data"]} >= {"Corporate Bond"}
    for trace in spec["data"]:
        assert trace.get("cliponaxis") is False, trace["name"]


def test_scatter_has_right_margin_for_outside_labels():
    margin = _overview_scatter_spec()["layout"].get("margin", {})
    assert margin.get("r", 0) >= 60
