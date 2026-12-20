"""Shared helpers for the Streamlit pages: paths, cached loaders, formatting."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
sys.path.insert(0, str(ROOT / "src"))  # make soccer_story importable on Streamlit Cloud


_SEASON_RE = re.compile(r"^\d{4}[-/]\d{2}$")


def fix_season_axes(fig):
    """Force 'YYYY-YY' season axes to categories.

    Plotly otherwise parses '2008-09' as Sep 2008 and silently drops '2012-13'+ (month 13+).
    """
    for axis in ("x", "y"):
        vals: set[str] = set()
        for tr in getattr(fig, "data", []):
            seq = getattr(tr, axis, None)
            if seq is None:
                continue
            for v in seq:
                if isinstance(v, str) and _SEASON_RE.match(v):
                    vals.add(v)
        if not vals:
            continue
        upd = fig.update_xaxes if axis == "x" else fig.update_yaxes
        layout_axes = [a for a in fig.layout if a.startswith(axis + "axis")] or [axis + "axis"]
        for name in layout_axes:
            ax = fig.layout[name]
            if ax.type in (None, "-", "date"):
                ax.type = "category"
                if ax.categoryarray is None:
                    ax.categoryorder = "array"
                    ax.categoryarray = sorted(vals)
        del upd
    return fig


def apply_editorial_style(fig):
    """Sports-editorial Plotly defaults, only where the figure hasn't set its own."""
    lay = fig.layout
    if lay.plot_bgcolor is None:
        lay.plot_bgcolor = "#ffffff"
    if lay.paper_bgcolor is None:
        lay.paper_bgcolor = "rgba(0,0,0,0)"
    if lay.font.family is None:
        lay.font.family = "Inter, system-ui, sans-serif"
    if lay.font.color is None:
        lay.font.color = "#0f172a"
    if lay.yaxis.gridcolor is None:
        fig.update_yaxes(gridcolor="#e2e8f0")
    if lay.xaxis.showgrid is None:
        fig.update_xaxes(showgrid=False)
    if lay.hoverlabel.bgcolor is None:
        lay.hoverlabel.bgcolor = "#00193f"
        lay.hoverlabel.font.color = "#ffffff"
    return fig


from streamlit.delta_generator import DeltaGenerator as _DG  # noqa: E402

if not getattr(_DG.plotly_chart, "_season_safe_plotly", False):
    _orig_dg_plotly_chart = _DG.plotly_chart

    def _season_safe_dg_plotly(self, figure_or_data, *args, **kwargs):
        try:
            fix_season_axes(figure_or_data)
        except Exception:
            pass
        try:
            apply_editorial_style(figure_or_data)
        except Exception:
            pass
        return _orig_dg_plotly_chart(self, figure_or_data, *args, **kwargs)

    _season_safe_dg_plotly._season_safe_plotly = True
    _DG.plotly_chart = _season_safe_dg_plotly

if not getattr(st.plotly_chart, "_season_safe_plotly", False):
    _orig_st_plotly_chart = st.plotly_chart

    def _season_safe_st_plotly(figure_or_data, *args, **kwargs):
        try:
            fix_season_axes(figure_or_data)
        except Exception:
            pass
        return _orig_st_plotly_chart(figure_or_data, *args, **kwargs)

    _season_safe_st_plotly._season_safe_plotly = True
    st.plotly_chart = _season_safe_st_plotly


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(PROCESSED / name)


@st.cache_data
def load_json(name: str) -> dict:
    path = PROCESSED / name
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def sort_leagues(leagues) -> list[str]:
    """Sort league names with La Liga always first."""
    return sorted(leagues, key=lambda x: (x != "La Liga", x))


def table_height(n_rows: int, max_rows: int = 30) -> int:
    """Return a Streamlit dataframe height that avoids vertical scrolling for standard tables."""
    rows = min(max(int(n_rows), 1), max_rows)
    return 35 * rows + 38


def eur_m(x: float) -> str:
    return "–" if pd.isna(x) else f"€{x / 1e6:,.1f}m"


_IN_TAB = {"on": False}


class _SubpageStop(Exception):
    pass


def page_header(title: str, subtitle: str) -> None:
    if _IN_TAB["on"]:
        st.caption(subtitle)  # the tab label already names the page
        return
    st.title(title)
    st.caption(subtitle)


def section_tabs(title: str, subpages: list[tuple[str, str]]) -> None:
    """Render a top-level section: one st.tabs entry per sub-page file, side by side.

    st.stop() inside a sub-page only ends that tab, not the whole section.
    """
    st.title(title)
    tabs = st.tabs([label for label, _ in subpages])
    app_dir = ROOT / "app"
    orig_stop = st.stop

    def _tab_stop():
        raise _SubpageStop()

    for tab, (_, fname) in zip(tabs, subpages):
        path = app_dir / fname
        code = compile(path.read_text(encoding="utf-8"), str(path), "exec")
        with tab:
            _IN_TAB["on"] = True
            st.stop = _tab_stop
            try:
                exec(code, {"__name__": "__main__", "__file__": str(path)})
            except _SubpageStop:
                pass
            finally:
                st.stop = orig_stop
                _IN_TAB["on"] = False


def data_gap(msg: str) -> None:
    st.warning(f"**Data gap:** {msg}", icon="⚠️")
