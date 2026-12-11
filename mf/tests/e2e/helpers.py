"""AppTest driver for the e2e tests: opens mf/app.py on the real dash.db and exposes what a viewer sees."""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import numpy as np
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[2] / "app.py")
PAGES = ["Overview", "Rolling returns", "Drawdown", "Scheme explorer", "SIP returns", "Data notes"]
CAT_KEY = "category"
EXPLORER_PILLS, EXPLORER_YEARS, EXPLORER_FUND = "explorer_categories", "explorer_min_years", "explorer_fund"
SIP_AMT, SIP_DAY, SIP_H = "sip_amt", "sip_day", "sip_h"
FOOTER = "Source: AMFI via mfapi.in. Not investment advice."
HINT_CLEARED = "Select rows in the table to draw funds on the chart."
CAP_NOTE = "Showing the first 5."


def rows_sel(rows) -> dict:
    return {"selection": {"rows": list(rows), "columns": [], "cells": []}}


def decode(v) -> list:
    """A Plotly array from the chart spec: plain list, or a base64 typed array {dtype, bdata}."""
    if isinstance(v, dict) and "bdata" in v:
        return np.frombuffer(base64.b64decode(v["bdata"]), dtype=np.dtype(v["dtype"])).tolist()
    return list(v) if v is not None else []


class App:
    def __init__(self):
        self.at = AppTest.from_file(APP, default_timeout=120).run()
        self.check()

    # --- driving -----------------------------------------------------------------------------------------
    def check(self):
        errs = [e.value for e in self.at.exception] + [e.value for e in self.at.error]
        assert not errs, f"exception or st.error on the page: {errs[:2]}"

    def run(self):
        self.at.run()
        self.check()
        return self

    def go(self, page: str):
        self.at.sidebar.radio[0].set_value(page)
        return self.run()

    def category(self, value):
        """Click the shared category pills (value None = deselect). The page must show them."""
        self.at.button_group(key=CAT_KEY).set_value(value)
        return self.run()

    def shared(self, value):
        """Write the shared category directly (before opening a page, or an invalid value)."""
        self.at.session_state[CAT_KEY] = value
        return self

    def select_rows(self, rows, index: int = 0):
        self.at.session_state[self.at.dataframe[index].key] = rows_sel(rows)
        return self.run()

    # --- reading -----------------------------------------------------------------------------------------
    @property
    def page(self) -> str:
        return self.at.sidebar.radio[0].value

    def pills(self, key=CAT_KEY):
        return self.at.button_group(key=key).value

    def df(self, index: int = 0):
        return self.at.dataframe[index].value

    def table_key(self, index: int = 0) -> str:
        return self.at.dataframe[index].key

    def texts(self) -> list[str]:
        return [m.value for m in self.at.markdown]

    def captions(self) -> list[str]:
        return [c.value for c in self.at.caption]

    def infos(self) -> list[str]:
        return [i.value for i in self.at.info]

    def metrics(self) -> dict:
        return {m.label: m.value for m in self.at.metric}

    def chart_keys(self) -> list[str]:
        return [p.key for p in self.at.get("plotly_chart")]

    def chart(self, key: str):
        """The figure spec of the chart with this widget key (None when it is not on the page)."""
        for p in self.at.get("plotly_chart"):
            if p.key == key or (p.key or "").startswith(key):
                return json.loads(p.proto.spec)
        return None

    def traces(self, key: str) -> list[dict]:
        spec = self.chart(key)
        if spec is None:
            return []
        return [{"name": t.get("name"), "x": decode(t.get("x")), "y": decode(t.get("y")), "raw": t}
                for t in spec["data"]]


def money(text: str) -> str:
    return text


def find(pattern: str, texts) -> re.Match | None:
    for t in texts:
        m = re.search(pattern, t)
        if m:
            return m
    return None
