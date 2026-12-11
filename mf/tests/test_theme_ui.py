"""Shared design layer: palette, Plotly template, rupee/KPI/insight helpers (no Streamlit needed)."""
import math
import sys
from pathlib import Path

import pytest

MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))


def test_category_palette_values_unchanged():
    from theme import CAT_COLORS
    # Hand-copied from app.py before the move; existing band-colour tests depend on these exact hexes.
    assert CAT_COLORS == {
        "Small Cap": "#C0392B", "Mid Cap": "#E67E22", "Flexi Cap": "#2E86C1", "ELSS": "#8E44AD",
        "Large Cap": "#1F618D", "Aggressive Hybrid": "#16A085", "Index Fund": "#7F8C8D",
        "Corporate Bond": "#2C3E50",
    }


def test_mf_template_registered_but_not_default():
    import plotly.io as pio
    import theme
    assert "mf" in pio.templates
    assert pio.templates.default != "mf"
    assert theme.TEMPLATE_NAME == "mf"


def test_mf_template_layout():
    import plotly.io as pio
    import theme  # registers the template
    lay = pio.templates["mf"].layout
    assert lay.font.family.startswith("Inter")
    assert lay.showlegend is False                      # direct labels over legends
    assert lay.xaxis.showgrid is False
    assert lay.yaxis.gridcolor == theme.GRID            # quiet horizontal grid
    assert (lay.margin.l, lay.margin.r, lay.margin.t, lay.margin.b) == (8, 16, 40, 8)
    assert lay.hovermode == "x unified"
    assert lay.hoverlabel.bgcolor == theme.SURFACE
    assert lay.plot_bgcolor == lay.paper_bgcolor == theme.BACKGROUND


@pytest.mark.parametrize("x,decimals,expected", [
    (0, 0, "₹0"),
    (999, 0, "₹999"),
    (1000, 0, "₹1,000"),
    (100000, 0, "₹1,00,000"),
    (12345678, 0, "₹1,23,45,678"),
    (-1234, 0, "-₹1,234"),
    (1234.5, 2, "₹1,234.50"),
    (1234.6, 0, "₹1,235"),
    (999.6, 0, "₹1,000"),                 # rounding carries into a new group
    (1e9, 0, "₹1,00,00,00,000"),
    (None, 0, "—"),
    (float("nan"), 0, "—"),
])
def test_inr(x, decimals, expected):
    from ui import inr
    assert inr(x, decimals) == expected


@pytest.mark.parametrize("value,kind,expected", [
    (0.1834, "pct", "18.3%"),
    (-0.052, "pct", "-5.2%"),
    (1234567, "inr", "₹12,34,567"),
    (12, "int", "12"),
    (1.2345, "ratio", "1.23"),
    (float("nan"), "ratio", "—"),
    (float("nan"), "pct", "—"),
    (None, "inr", "—"),
])
def test_fmt_value(value, kind, expected):
    from ui import fmt_value
    assert fmt_value(value, kind) == expected


def test_insight_formats_numbers_into_sentence():
    from ui import insight
    s = insight("{cat} led with a median XIRR of {x:pct}; {n:int} of {total:int} funds beat the index.",
                cat="Small Cap", x=0.1834, n=12, total=30)
    assert s == "Small Cap led with a median XIRR of 18.3%; 12 of 30 funds beat the index."


def test_insight_rupee_amount():
    from ui import insight
    assert insight("₹ invested: {amt:inr}.", amt=1234567).endswith("₹12,34,567.")


@pytest.mark.parametrize("bad", [None, float("nan")])
def test_insight_returns_none_when_a_number_is_missing(bad):
    from ui import insight
    assert insight("{cat} returned {x:pct}.", cat="ELSS", x=bad) is None


def _kpi_page(mf_dir):
    import sys
    sys.path.insert(0, mf_dir)
    from ui import kpi
    kpi("Invested", 120000)
    kpi("XIRR", 0.1427, kind="pct", help="Annualised SIP return")
    kpi("Missing", None)


def test_kpi_tiles_render_formatted_values():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(_kpi_page, args=(str(MF),), default_timeout=30).run()
    assert len(at.exception) == 0, list(at.exception)
    shown = {m.label: m.value for m in at.metric}
    assert shown == {"Invested": "₹1,20,000", "XIRR": "14.3%", "Missing": "—"}


def test_streamlit_theme_config_matches_palette():
    import tomllib
    import theme
    cfg = tomllib.loads((MF / ".streamlit" / "config.toml").read_text())["theme"]
    assert cfg["base"] == "light"
    colours = {k: v for k, v in cfg.items() if k.endswith("Color")}
    assert colours == {
        "primaryColor": theme.ACCENT,
        "backgroundColor": theme.BACKGROUND,
        "secondaryBackgroundColor": theme.SECONDARY_BACKGROUND,
        "textColor": theme.TEXT,
        "borderColor": theme.BORDER,
        "linkColor": theme.LINK,
    }
    assert cfg["sidebar"] == {"backgroundColor": theme.SIDEBAR_BACKGROUND,
                              "primaryColor": theme.SIDEBAR_ACCENT}
    assert cfg["font"].startswith("Inter")


def test_sidebar_accent_is_vivid_blue_distinct_from_main_accent():
    import theme
    assert theme.SIDEBAR_ACCENT == "#1E6FD9"   # chosen for T006
    assert theme.ACCENT == "#1F4E79"           # main-page accent unchanged


def _relative_luminance(hex_colour: str) -> float:
    """WCAG 2.x relative luminance of '#RRGGBB'."""
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_relative_luminance(a), _relative_luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_contrast_helper_matches_known_wcag_values():
    assert _contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert _contrast("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)


def test_sidebar_accent_meets_ui_component_contrast_on_sidebar():
    import theme
    assert _contrast(theme.SIDEBAR_ACCENT, theme.SIDEBAR_BACKGROUND) >= 3.0   # WCAG 1.4.11


def test_streamlit_reads_sidebar_primary_color():
    import subprocess
    out = subprocess.run(
        [sys.executable, "-c",
         "from streamlit import config as c; c.get_config_options(force_reparse=True);"
         "print(c.get_option('theme.sidebar.primaryColor'))"],
        cwd=MF, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    import theme
    assert out.stdout.split()[-1].upper() == theme.SIDEBAR_ACCENT


def test_streamlit_accepts_theme_config():
    import subprocess
    out = subprocess.run(
        [sys.executable, "-c",
         "from streamlit import config as c; c.get_config_options(force_reparse=True);"
         "print(c.get_option('theme.primaryColor'), c.get_option('theme.base'))"],
        cwd=MF, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    import theme
    assert out.stdout.split()[-2:] == [theme.ACCENT, "light"]


def test_theme_config_is_found_when_launched_from_the_repo_root(monkeypatch):
    # `streamlit run mf/app.py` from the repo root: Streamlit (1.68) also reads the script's own
    # .streamlit/config.toml, so the theme loads without `cd mf`. Mirrors what `streamlit run` sets up.
    from streamlit import config
    import theme
    monkeypatch.chdir(MF.parent)
    monkeypatch.setattr(config, "_main_script_path", str(MF / "app.py"))
    try:
        config.get_config_options(force_reparse=True)
        assert str(MF / ".streamlit" / "config.toml") in config.get_config_files("config.toml")
        assert config.get_option("theme.primaryColor").upper() == theme.ACCENT
        assert config.get_option("theme.backgroundColor").upper() == theme.BACKGROUND
    finally:
        monkeypatch.undo()
        config.get_config_options(force_reparse=True)


def test_sidebar_nav_css_bolds_page_labels_scoped_to_sidebar():
    import re
    from ui import sidebar_nav_css
    css = sidebar_nav_css()
    assert css.strip().startswith("<style>") and css.strip().endswith("</style>")
    body = css.strip()[len("<style>"):-len("</style>")]
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", body)
    assert rules
    for selectors, _ in rules:              # every selector scoped to the sidebar radio group
        for sel in selectors.split(","):
            assert sel.strip().startswith('[data-testid="stSidebar"] [data-testid="stRadioOption"]'), sel
    decls = " ".join(d for _, d in rules)
    assert "font-weight: 600" in decls      # all page labels semibold
    assert "font-weight: 700" in decls      # selected page bold
    # Streamlit 1.68 DOM (checked in browser): label[data-testid="stRadioOption"][data-selected="true"]
    assert '[data-testid="stSidebar"] [data-testid="stRadioOption"] p { font-weight: 600; }' in body
    assert '[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p { font-weight: 700; }' in body
    assert "color" not in decls             # colour comes from config, not CSS


def _app_with_db():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(str(MF / "app.py"), default_timeout=60).run()


def test_app_injects_sidebar_nav_css_once():
    from ui import sidebar_nav_css
    at = _app_with_db()
    assert len(at.exception) == 0, list(at.exception)
    styles = [m for m in at.sidebar.markdown if m.value == sidebar_nav_css()]
    assert len(styles) == 1
