"""Single owner of the dashboard palette and the shared Plotly template (no Streamlit import)."""
from __future__ import annotations

CAT_COLORS = {
    "Small Cap": "#C0392B", "Mid Cap": "#E67E22", "Flexi Cap": "#2E86C1", "ELSS": "#8E44AD",
    "Large Cap": "#1F618D", "Aggressive Hybrid": "#16A085", "Index Fund": "#7F8C8D", "Corporate Bond": "#2C3E50",
}

# Individual fund lines drawn over a category band (Rolling returns, Drawdown): one per drawn fund, in
# table order. Dark enough for WCAG AA end labels on BACKGROUND and far from every CAT_COLORS hue, so no fund
# line reads as a category median (both tested).
FUND_LINE_COLORS = ["#AD1457", "#2F7D32", "#5B2C83", "#9E5400", "#6B6B00"]  # raspberry, green, purple, umber, olive

# Base UI palette (mirrored by .streamlit/config.toml, which cannot import Python).
BACKGROUND = "#FAF9F6"   # warm off-white
SURFACE = "#FFFFFF"
SECONDARY_BACKGROUND = "#F1EFEA"  # widgets, tables
SIDEBAR_BACKGROUND = "#F1EFEA"
TEXT = "#1A1A1A"         # near-black
MUTED = "#6B6B6B"
GRID = "#E6E4DF"
BORDER = GRID
ACCENT = "#1F4E79"       # deep ink blue; replaces Streamlit's default red
LINK = ACCENT
SIDEBAR_ACCENT = "#1E6FD9"  # vivid blue for sidebar widgets (selected nav radio); contrast pinned by a test
FONT = "Inter, -apple-system, 'Segoe UI', Roboto, sans-serif"

TEMPLATE_NAME = "mf"
BAND_ALPHA = 0.18        # fill opacity of "middle 50% of funds" bands (Rolling returns, SIP returns)
HIGHLIGHT_MUTED_ALPHA = 0.35  # non-selected categories in a highlighted bar/scatter: same hue, faded


def _build_template():
    import plotly.graph_objects as go

    axis = dict(showline=False, zeroline=False, ticks="", tickfont=dict(color=MUTED, size=12),
                title=dict(font=dict(color=MUTED, size=12)))
    return go.layout.Template(layout=go.Layout(
        font=dict(family=FONT, color=TEXT, size=13),
        title=dict(font=dict(size=16, color=TEXT), x=0, xanchor="left"),
        paper_bgcolor=BACKGROUND, plot_bgcolor=BACKGROUND,
        colorway=list(CAT_COLORS.values()),
        showlegend=False,
        margin=dict(l=8, r=16, t=40, b=8),
        hovermode="x unified",
        hoverlabel=dict(bgcolor=SURFACE, bordercolor=GRID, font=dict(family=FONT, color=TEXT, size=12)),
        xaxis=dict(showgrid=False, **axis),
        yaxis=dict(showgrid=True, gridcolor=GRID, gridwidth=1, **axis),
    ))


def register_template() -> str:
    """Register the 'mf' template (idempotent). Never sets it as plotly's global default."""
    import plotly.io as pio
    if TEMPLATE_NAME not in pio.templates:
        pio.templates[TEMPLATE_NAME] = _build_template()
    return TEMPLATE_NAME


register_template()
