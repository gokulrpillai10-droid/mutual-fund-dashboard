"""T010 ticket 9: benchmark comparisons are hidden (E-069, E-070). Real dash.db, which has no bench_meta table."""
import pytest

from .helpers import App

PAGES_WITH_LINE = ["Overview", "Rolling returns", "Drawdown", "SIP returns"]
NO_BENCHMARK = ("No benchmark comparison is shown: the only benchmark in this data is the NIFTY 50 index funds, "
                "not a total-return index.")
HIDDEN = ("beat", "Beat index", "dashed", "Wilson")


@pytest.mark.assertion("E-069")
def test_on_the_real_db_the_benchmark_reads_as_hidden():
    import benchmark_view   # the accessor itself is the unit under test; the real db has no benchmark configured
    assert benchmark_view.comparisons_shown() is False


@pytest.mark.assertion("E-070")
@pytest.mark.parametrize("cat", ["Mid Cap", "Index Fund"])
def test_no_page_shows_a_benchmark_comparison(cat):
    for page in ["Overview", "Rolling returns", "Drawdown", "Scheme explorer", "SIP returns"]:
        a = App().shared(cat).run().go(page)
        text = " ".join(a.texts() + a.captions() + a.infos())
        for hidden in HIDDEN:
            assert hidden not in text, (page, cat, hidden)
        assert not any((t["raw"].get("line") or {}).get("dash") == "dash" for k in a.chart_keys() for t in a.traces(k)), (page, cat)
        if cat != "Index Fund":
            assert "Index Fund median" not in text, (page, cat)
        assert text.count(NO_BENCHMARK) == (1 if page in PAGES_WITH_LINE else 0), (page, cat)
        if page == "Overview":
            assert not any("Beat" in c for c in a.df().columns)
