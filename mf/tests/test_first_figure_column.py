"""The first figure column beside the pinned name (all that shows at 400px) must differ between funds:
a column that is the same in every row (SIP "Invested") tells the reader nothing there. Reorder only, no column removed."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from state import CATEGORY_KEY

APP = str(Path(__file__).parent.parent / "app.py")
CATEGORIES = ["Large Cap", "Mid Cap", "Small Cap", "Flexi Cap", "ELSS", "Index Fund", "Aggressive Hybrid", "Corporate Bond"]
PAGES = ["Rolling returns", "Drawdown", "Scheme explorer", "SIP returns"]


def _first_figure_column(page, category):
    at = AppTest.from_file(APP, default_timeout=90)
    at.session_state[CATEGORY_KEY] = category
    at.run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception
    df = at.dataframe[0].value
    df = df.data if hasattr(df, "data") else df  # Styler
    return list(df.columns)[1], df.iloc[:, 1]


@pytest.mark.parametrize("category", CATEGORIES)
@pytest.mark.parametrize("page", PAGES)
def test_the_first_figure_column_beside_the_name_differs_between_funds(page, category):
    name, col = _first_figure_column(page, category)
    if len(col) > 1:
        assert col.nunique() > 1, (page, category, name)


def test_sip_table_order_is_name_xirr_gain_value_invested():
    at = AppTest.from_file(APP, default_timeout=90).run()
    at.sidebar.radio[0].set_value("SIP returns").run()
    df = at.dataframe[0].value
    df = df.data if hasattr(df, "data") else df
    assert list(df.columns) == ["Scheme", "XIRR", "Gain %", "Current value", "Invested"]
