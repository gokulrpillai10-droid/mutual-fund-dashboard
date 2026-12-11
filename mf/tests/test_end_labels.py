"""Chart end labels with the REAL fund names: one line, inside the right margin, never overlapping another label.

The two-line " (plan type unverified)" label of ticket 10 overlapped its neighbours ("Middle 50% of funds", "Median",
other fund names). The marker form is one line, so charts.LINE_LABEL_GAP (16px) clears the 12px text. Positions are
recomputed here from the figure's annotations (data y, yshift) with the chart's own plot height.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))

import charts  # noqa: E402
from charts import Band, Line, fund_names, line_chart  # noqa: E402

DB = MF / "data" / "dash.db"
FONT_PX = 12
LINE_HEIGHT = 1.2 * FONT_PX
CHAR_PX = 0.62 * FONT_PX
FLAGGED = {"Aggressive Hybrid": 133035, "Small Cap": 119589}


def _funds(cat):
    with sqlite3.connect(DB) as con:
        f = pd.read_sql_query("SELECT scheme_code, scheme_name FROM scheme_summary WHERE category = ? ORDER BY scheme_name",
                              con, params=(cat,))
        last = pd.read_sql_query("""SELECT scheme_code, ret_3y FROM rolling_returns WHERE ret_3y IS NOT NULL AND date =
                                    (SELECT MAX(date) FROM rolling_returns r2 WHERE r2.scheme_code = rolling_returns.scheme_code)
                                    AND scheme_code IN (SELECT scheme_code FROM scheme_summary WHERE category = ?)""",
                                 con, params=(cat,))
        band = pd.read_sql_query("SELECT median, p25, p75 FROM category_rolling_3y WHERE category = ? ORDER BY month DESC LIMIT 1",
                                 con, params=(cat,)).iloc[0]
    return fund_names(f).merge(last, on="scheme_code"), band


def _fig(funds, band, ys):
    x = ["2026-10-30", "2026-11-30"]
    lines = [Line(x=x, y=[band["median"]] * 2, name="median", label="Median", color="#123456", width=3)]
    for (_, f), y in zip(funds.iterrows(), ys):
        lines.append(Line(x=x, y=[y, y], name=f.hover_name, label=f.label, color="#abcdef", customdata=[f.scheme_code] * 2))
    return line_chart(lines, band=Band(x=x, lower=[band.p25] * 2, upper=[band.p75] * 2, color="#123456"))


def _positions(fig):
    ys = [v for t in fig.data for v in t.y]
    span = max(ys) - min(ys)
    return sorted((a.y / span * charts.LINE_PLOT_PX + (a.yshift or 0), a.text) for a in fig.layout.annotations)


def _assert_clear(fig):
    notes = [a.text for a in fig.layout.annotations]
    assert all("<br>" not in t for t in notes), notes
    assert all(len(t) <= charts.LABEL_MAX_CHARS for t in notes), notes   # the existing width rule (20 characters)
    pos = _positions(fig)
    assert charts.LINE_LABEL_GAP >= LINE_HEIGHT                       # a gap that clears one line of text
    for (a, ta), (b, tb) in zip(pos, pos[1:]):
        assert b - a >= LINE_HEIGHT - 1e-9, (ta, tb, b - a)


@pytest.mark.parametrize("cat", sorted(FLAGGED))
def test_real_end_values_of_the_flagged_funds_category_do_not_collide(cat):
    funds, band = _funds(cat)
    top = funds.sort_values("ret_3y", ascending=False)
    pick = pd.concat([top[top.scheme_code == FLAGGED[cat]], top[top.scheme_code != FLAGGED[cat]].head(charts.DIRECT_LABEL_MAX - 2)])
    fig = _fig(pick, band, pick.ret_3y.tolist())
    assert any(a.text.startswith("† ") for a in fig.layout.annotations)
    _assert_clear(fig)


@pytest.mark.parametrize("cat", sorted(FLAGGED))
def test_worst_case_every_label_at_nearly_the_same_height_still_clears(cat):
    funds, band = _funds(cat)
    pick = pd.concat([funds[funds.scheme_code == FLAGGED[cat]], funds[funds.scheme_code != FLAGGED[cat]].head(charts.DIRECT_LABEL_MAX - 2)])
    base = float(band["median"])
    ys = [base + 0.0005 * i for i in range(len(pick))]            # all within 0.25 percentage points
    fig = _fig(pick, band, ys)
    _assert_clear(fig)


@pytest.mark.parametrize("cat", sorted(FLAGGED))
def test_real_labels_are_one_line_and_within_the_label_width(cat):
    funds, _ = _funds(cat)
    assert funds.label.map(lambda t: "<br>" not in t and len(t) <= charts.LABEL_MAX_CHARS).all()
    assert funds[funds.scheme_code == FLAGGED[cat]].label.iloc[0].startswith("† ")
    assert not funds[funds.scheme_code != FLAGGED[cat]].label.str.contains("†").any()
    assert len(charts.BAND_NAME) * CHAR_PX <= charts.LINE_LABEL_MARGIN - 6
