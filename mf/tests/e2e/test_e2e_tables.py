"""Row selections on the Rolling and Drawdown fund tables, and their charts (T010 Check 4)."""
import pytest

from . import oracle as o
from .helpers import CAP_NOTE, HINT_CLEARED, App

CATS = o.cats()
PAGES = {"Rolling returns": ("roll_chart", o.rolling_funds, o.fund_rolling, "ret_3y"),
         "Drawdown": ("dd_chart", o.drawdown_funds, o.fund_drawdown, "drawdown")}
CAT_FOR_CAP = "Flexi Cap"   # 30 funds


def fund_lines(a, key, funds):
    """Traces of the chart that are fund lines (named like a table row, in the full plan-type form), by that name."""
    names = set(funds.hover)
    return {t["name"]: t for t in a.traces(key) if t["name"] in names}


def expected_lines(funds, rows, series_fn, col, n=o.CAP):
    """Fund lines expected for the selected table rows: first n by table order, with data."""
    out = {}
    for pos in sorted(set(r for r in rows if 0 <= r < len(funds)))[:n]:
        f = funds.iloc[pos]
        s = series_fn(int(f.scheme_code))
        if not s.empty:
            out[f.hover] = s
    return out


def check_lines(a, key, funds, rows, series_fn, col):
    got = fund_lines(a, key, funds)
    exp = expected_lines(funds, rows, series_fn, col)
    assert sorted(got) == sorted(exp)
    for name, s in exp.items():
        assert got[name]["x"] == s.date.tolist() and o.same_seq(got[name]["y"], s[col]), name


def open_page(page, cat=CAT_FOR_CAP):
    a = App().go(page)
    if cat != "Flexi Cap":
        a.category(cat)
    return a


@pytest.mark.assertion("E-040", "E-044")
@pytest.mark.parametrize("cat", CATS)
@pytest.mark.parametrize("page", PAGES)
def test_default_selection_is_the_top_three_and_lines_match_the_data(page, cat):
    key, funds_fn, series_fn, col = PAGES[page]
    a = open_page(page, cat)
    funds = funds_fn(cat)
    assert a.at.session_state[a.table_key()]["selection"]["rows"] == list(range(min(3, len(funds))))
    check_lines(a, key, funds, range(3), series_fn, col)
    assert HINT_CLEARED not in " ".join(a.captions())
    if page == "Drawdown":   # E-044: each line's deepest point is the fund's full-history max drawdown
        for pos in range(min(3, len(funds))):
            f = funds.iloc[pos]
            line = fund_lines(a, key, funds)[f.hover]
            assert max(line["y"]) <= 0 and o.same(min(line["y"]), f.max_dd_full, 1e-6)


@pytest.mark.assertion("E-041", "E-045")
@pytest.mark.parametrize("page", PAGES)
def test_select_none_draws_no_fund_line_and_shows_the_hint(page):
    key, funds_fn, *_ = PAGES[page]
    a = open_page(page)
    a.select_rows([])
    assert fund_lines(a, key, funds_fn(CAT_FOR_CAP)) == {}
    assert HINT_CLEARED in " ".join(a.captions())
    assert a.df().shape[0] == len(o.summary(CAT_FOR_CAP))


@pytest.mark.assertion("E-042", "E-045")
@pytest.mark.parametrize("pos", [0, 1, 7, 29])
@pytest.mark.parametrize("page", PAGES)
def test_select_one(page, pos):
    key, funds_fn, series_fn, col = PAGES[page]
    a = open_page(page)
    a.select_rows([pos])
    check_lines(a, key, funds_fn(CAT_FOR_CAP), [pos], series_fn, col)
    assert CAP_NOTE not in a.captions() and HINT_CLEARED not in " ".join(a.captions())


@pytest.mark.assertion("E-043", "E-045")
@pytest.mark.parametrize("rows,note", [([1, 3, 5, 7, 9], False), ([1, 3, 5, 7, 9, 11], True),
                                       (list(range(30)), True), ([0, 1, 2, 3, 4, 5], True)])
@pytest.mark.parametrize("page", PAGES)
def test_the_cap_and_beyond(page, rows, note):
    key, funds_fn, series_fn, col = PAGES[page]
    a = open_page(page)
    a.select_rows(rows)
    funds = funds_fn(CAT_FOR_CAP)
    check_lines(a, key, funds, rows, series_fn, col)
    assert (CAP_NOTE in a.captions()) is note
    assert len(fund_lines(a, key, funds)) <= o.CAP


@pytest.mark.assertion("E-046")
@pytest.mark.parametrize("page", PAGES)
def test_changing_category_applies_the_new_default_selection(page):
    key, funds_fn, series_fn, col = PAGES[page]
    a = open_page(page)
    a.select_rows([10, 11])
    a.category("Mid Cap")
    n = len(o.summary("Mid Cap"))
    assert a.at.session_state[a.table_key()]["selection"]["rows"] == list(range(min(3, n)))
    check_lines(a, key, funds_fn("Mid Cap"), range(3), series_fn, col)


@pytest.mark.assertion("E-047")
@pytest.mark.parametrize("page", PAGES)
def test_out_of_range_row_is_ignored(page):
    key, funds_fn, series_fn, col = PAGES[page]
    a = open_page(page)
    a.select_rows([2, 500])
    check_lines(a, key, funds_fn(CAT_FOR_CAP), [2], series_fn, col)
    a.select_rows([500])
    assert fund_lines(a, key, funds_fn(CAT_FOR_CAP)) == {}
