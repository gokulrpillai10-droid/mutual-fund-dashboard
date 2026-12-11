"""state.py: the shared category key, its fallback, chart-click selection and category-keyed widget keys."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import state  # noqa: E402
from state import CATEGORY_KEY, DEFAULT_CATEGORY, category_from_click, current_category, table_key  # noqa: E402

VALID = ["Aggressive Hybrid", "ELSS", "Flexi Cap", "Index Fund", "Mid Cap"]


def test_default_category_is_flexi_cap_and_the_key_is_shared():
    assert DEFAULT_CATEGORY == "Flexi Cap"
    assert isinstance(CATEGORY_KEY, str) and CATEGORY_KEY


@pytest.mark.parametrize("stored", [None, "Not a category", ""])
def test_missing_or_invalid_stored_category_falls_back_to_flexi_cap(stored):
    assert current_category(stored, VALID) == "Flexi Cap"


def test_valid_stored_category_is_kept():
    assert current_category("Mid Cap", VALID) == "Mid Cap"


def test_falls_back_to_the_first_valid_category_when_flexi_cap_is_not_offered():
    assert current_category(None, ["ELSS", "Mid Cap"]) == "ELSS"
    assert current_category("Flexi Cap", ["ELSS", "Mid Cap"]) == "ELSS"


def _payload(*points):
    """The shape Streamlit stores under a plotly_chart key after a click."""
    return {"selection": {"points": list(points), "point_indices": [0] * len(points), "box": [], "lasso": []}}


def test_click_on_a_horizontal_bar_reads_the_category_from_customdata():
    p = _payload({"curve_number": 0, "point_number": 2, "point_index": 2, "x": 0.15, "y": "Mid Cap",
                  "customdata": ["Mid Cap"]})
    assert category_from_click(p, "ELSS") == "Mid Cap"


def test_click_on_a_bar_without_customdata_reads_the_label_axis():
    assert category_from_click(_payload({"x": 0.12, "y": "Index Fund"}), "ELSS") == "Index Fund"   # horizontal
    assert category_from_click(_payload({"x": "Mid Cap", "y": 0.12}), "ELSS") == "Mid Cap"         # vertical


def test_click_on_a_scatter_bubble_reads_the_legendgroup():
    # px.scatter(color="category") puts each category in its own trace; points carry numbers in x/y.
    p = _payload({"curve_number": 3, "point_number": 0, "point_index": 0, "x": -0.21, "y": 0.18,
                  "legendgroup": "Mid Cap", "marker.size": 19})
    assert category_from_click(p, "ELSS") == "Mid Cap"


def test_click_on_a_scatter_with_customdata_prefers_customdata():
    p = _payload({"x": -0.21, "y": 0.18, "customdata": ["Small Cap", 25], "legendgroup": "Mid Cap"})
    assert category_from_click(p, "ELSS") == "Small Cap"


@pytest.mark.parametrize("payload", [None, {}, {"selection": None}, _payload(), _payload({"x": 0.1, "y": 0.2})])
def test_empty_click_keeps_the_current_category(payload):
    assert category_from_click(payload, "ELSS") == "ELSS"


def test_click_on_an_unknown_category_keeps_the_current_one_when_valid_is_given():
    assert category_from_click(_payload({"y": "Not a category"}), "ELSS", valid=VALID) == "ELSS"
    assert category_from_click(_payload({"y": "Mid Cap"}), "ELSS", valid=VALID) == "Mid Cap"


def test_table_key_changes_with_the_category_and_extra_parts():
    base = table_key("roll", "Mid Cap")
    assert table_key("roll", "Mid Cap") == base
    keys = {base, table_key("roll", "Small Cap"), table_key("dd", "Mid Cap"), table_key("roll", "Mid Cap", 1, 5)}
    assert len(keys) == 4


def test_table_key_keeps_the_sip_fund_table_key_format():
    # The SIP page's key format before T004; a change here would silently reset live selections.
    assert table_key("sip_funds", "Mid Cap", 1, 5) == "sip_funds_Mid Cap_1_5"


def test_pure_parts_do_not_need_streamlit_at_import():
    assert "streamlit" not in state.__dict__


# --- select_from_chart: the on_select callback body, run against a fake session-state dict ---

BAR_CLICK = _payload({"curve_number": 0, "point_index": 3, "x": 0.15, "y": "Mid Cap", "customdata": ["Mid Cap"]})
SCATTER_CLICK = _payload({"curve_number": 2, "point_index": 0, "x": -0.21, "y": 0.18, "customdata": ["ELSS"],
                          "legendgroup": "ELSS"})


@pytest.mark.parametrize("payload, expected", [(BAR_CLICK, "Mid Cap"), (SCATTER_CLICK, "ELSS")])
def test_select_from_chart_sets_the_shared_category_from_the_payload_under_the_chart_key(payload, expected):
    session = {CATEGORY_KEY: "Flexi Cap", "ov_chart": payload}
    state.select_from_chart("ov_chart", VALID, session=session)
    assert session[CATEGORY_KEY] == expected


@pytest.mark.parametrize("payload", [None, {}, _payload(), _payload({"y": "Not a category"})])
def test_select_from_chart_with_an_empty_or_unknown_payload_leaves_the_category(payload):
    session = {CATEGORY_KEY: "Flexi Cap", "ov_chart": payload}
    state.select_from_chart("ov_chart", VALID, session=session)
    assert session[CATEGORY_KEY] == "Flexi Cap"


def test_index_category_lives_in_state():
    assert state.INDEX_CATEGORY == "Index Fund"


def test_preselected_rows_are_the_table_positions_of_the_preselected_codes():
    import pandas as pd
    from state import preselected_rows
    funds = pd.DataFrame({"scheme_code": [10, 20, 30, 40]})
    assert preselected_rows(funds, lambda f: [30, 10]) == [2, 0]
    assert preselected_rows(funds.iloc[:0], lambda f: []) == []
