"""Rolling returns band (middle 50% of funds) is shaded in the selected category's colour."""
import json
import sys
from pathlib import Path

import pytest

MF = Path(__file__).parent.parent
APP = str(MF / "app.py")
sys.path.insert(0, str(MF))

from formatting import hex_to_rgba  # noqa: E402

BAND_TRACE = "Middle 50% of funds"
# Expected values written out by hand from CAT_COLORS (app.py cannot be imported without running Streamlit).
EXPECTED = {
    "Flexi Cap": "rgba(46,134,193,0.18)",   # #2E86C1
    "Small Cap": "rgba(192,57,43,0.18)",    # #C0392B
}


@pytest.mark.parametrize("hex_color,alpha,expected", [
    ("#2E86C1", 0.18, "rgba(46,134,193,0.18)"),   # Flexi Cap blue
    ("#C0392B", 0.18, "rgba(192,57,43,0.18)"),
    ("#000000", 0.5, "rgba(0,0,0,0.5)"),
    ("#ffffff", 1, "rgba(255,255,255,1)"),
    ("16A085", 0.18, "rgba(22,160,133,0.18)"),    # leading '#' optional
])
def test_hex_to_rgba(hex_color, alpha, expected):
    assert hex_to_rgba(hex_color, alpha) == expected


@pytest.mark.parametrize("bad", ["#FFF", "#GGGGGG", "", "#1234567"])
def test_hex_to_rgba_rejects_malformed(bad):
    with pytest.raises(ValueError):
        hex_to_rgba(bad, 0.18)


def _band_fillcolor(at) -> str:
    for chart in at.get("plotly_chart"):
        for trace in json.loads(chart.proto.spec)["data"]:
            if trace.get("name") == BAND_TRACE:
                return trace["fillcolor"]
    raise AssertionError("band trace not found on Rolling returns")


def test_band_fill_follows_selected_category():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    from state import CATEGORY_KEY
    at.sidebar.radio[0].set_value("Rolling returns").run()
    assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
    for cat, rgba in EXPECTED.items():
        at.button_group(key=CATEGORY_KEY).set_value(cat).run()
        assert len(at.exception) == 0, f"App raised an exception: {list(at.exception)}"
        assert _band_fillcolor(at) == rgba, cat
