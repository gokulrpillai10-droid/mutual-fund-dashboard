"""Single owner of the dashboard's shared category (one session-state key, default Flexi Cap).

The pure functions take plain values and need no Streamlit; the small wrappers at the bottom import it
lazily and are the only code that touches st.session_state for the category.
"""
from __future__ import annotations

CATEGORY_KEY = "category"        # session-state key of the shared category; also the key of its pills widget
DEFAULT_CATEGORY = "Flexi Cap"
INDEX_CATEGORY = "Index Fund"     # plain NIFTY 50 index funds: an ordinary category on every page
CATEGORY_MIN_YEARS = 5           # category summaries and medians use funds with this much history (single owner)
MAX_FUNDS = 5                     # most fund lines drawn on one chart (Rolling returns, Drawdown)


def current_category(stored, valid) -> str:
    """`stored` if it is one of `valid`; else DEFAULT_CATEGORY if valid; else the first valid category."""
    valid = list(valid)
    if stored in valid:
        return stored
    return DEFAULT_CATEGORY if DEFAULT_CATEGORY in valid else valid[0]


def _point_category(point: dict):
    """The category a clicked Plotly point stands for. Rule, first match wins:
    1. customdata: its first element (list) or itself (string). Bars and scatters built here put the category there.
    2. legendgroup: px charts coloured by category give each category its own trace and legend group.
    3. y, then x, if it is a string: the label axis of a horizontal or vertical bar (the value axis is numeric).
    """
    cd = point.get("customdata")
    if isinstance(cd, (list, tuple)) and cd and isinstance(cd[0], str):
        return cd[0]
    if isinstance(cd, str):
        return cd
    if isinstance(point.get("legendgroup"), str) and point["legendgroup"]:
        return point["legendgroup"]
    for axis in ("y", "x"):
        if isinstance(point.get(axis), str):
            return point[axis]
    return None


def category_from_click(selection_payload, current, valid=None):
    """Category clicked in a Plotly chart (`selection_payload`: the dict Streamlit stores under the chart's key),
    or `current` when the payload is empty or None, has no category, or (when `valid` is given) an unknown one."""
    sel = (selection_payload or {}).get("selection") or {}
    for point in sel.get("points") or []:
        cat = _point_category(point)
        if cat is not None and (valid is None or cat in valid):
            return cat
    return current


def table_key(prefix: str, category: str, *parts) -> str:
    """Widget key that changes with the category (and any other parts), so a table's row selection resets
    when its contents change instead of pointing at a different fund."""
    return "_".join(str(p) for p in (prefix, category, *parts))


def selected_codes(rows, codes) -> list:
    """Scheme codes of the selected table rows (positions in `codes`), in table order; unknown rows ignored."""
    return [codes[r] for r in sorted(set(rows)) if 0 <= r < len(codes)]


def preselected_rows(funds, preselect_fn) -> list[int]:
    """Table positions (in `funds`' order, as shown) of the codes `preselect_fn(funds)` picks: the rows ticked
    on first load (Rolling: top 3 by 3Y CAGR; Drawdown: deepest 3)."""
    codes = funds.scheme_code.tolist()
    return [codes.index(c) for c in preselect_fn(funds)]


def cap_funds(codes, max_n: int = MAX_FUNDS) -> tuple[list, bool]:
    """(the first `max_n` codes, whether any were left out)."""
    codes = list(codes)
    return codes[:max_n], len(codes) > max_n


# --- Streamlit wrappers -------------------------------------------------------------------------------------


def keep(key: str, valid, default) -> None:
    """Pills can be deselected (value None) or left on an option that no longer exists: reset before render."""
    import streamlit as st
    if st.session_state.get(key) not in valid:
        st.session_state[key] = default


def ensure_category(valid) -> str:
    """Make the shared key hold a valid category (before its pills render) and return it."""
    import streamlit as st
    cat = current_category(st.session_state.get(CATEGORY_KEY), valid)
    st.session_state[CATEGORY_KEY] = cat
    return cat


def persist_category() -> None:
    """Called by the router on every run: Streamlit drops a widget's state on a run where that widget is not
    drawn (another page), so re-assigning the value keeps the shared category across page switches."""
    import streamlit as st
    if CATEGORY_KEY in st.session_state:
        st.session_state[CATEGORY_KEY] = st.session_state[CATEGORY_KEY]


def select_from_chart(chart_key: str, valid, session=None) -> None:
    """on_select callback body for a chart that sets the shared category (bar or scatter click).

    `session` defaults to st.session_state (any mutable mapping works; tests pass a dict). Empty, missing or
    unknown selections leave the category unchanged."""
    if session is None:
        import streamlit as st
        session = st.session_state
    session[CATEGORY_KEY] = category_from_click(session.get(chart_key), session.get(CATEGORY_KEY), valid)
