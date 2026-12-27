"""Shared helpers for the Streamlit pages: paths, cached loaders, formatting."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
sys.path.insert(0, str(ROOT / "src"))  # make soccer_story importable on Streamlit Cloud

from soccer_story import club as club_mod  # noqa: E402
from soccer_story import club_names  # noqa: E402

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
    """Sort league names with La Liga always first, following club_names.LEAGUE_ORDER."""
    return club_names.sort_leagues(leagues)


def calendar_season_note(leagues) -> None:
    """Explain how calendar-year seasons are labelled when such a league is in view."""
    if isinstance(leagues, str):
        leagues = [leagues]
    hit = [lg for lg in sort_leagues(leagues or []) if lg in club_names.CALENDAR_YEAR_LEAGUES]
    if hit:
        st.caption(
            f"ℹ️ {', '.join(hit)} plays a calendar-year season. Its seasons are shown under the "
            "YYYY-YY label that starts in the same year (the 2026 season appears as 2026-27)."
        )


def table_height(n_rows: int, max_rows: int = 30) -> int:
    """Return a Streamlit dataframe height that avoids vertical scrolling for standard tables."""
    rows = min(max(int(n_rows), 1), max_rows)
    return 35 * rows + 38


def eur_m(x: float) -> str:
    return "–" if pd.isna(x) else f"€{x / 1e6:,.1f}m"


# ---------- URL query-parameter helpers ----------

def get_qp(key: str, default: str | None = None) -> str | None:
    """Read a query parameter from st.query_params, returning default if absent or blank."""
    try:
        val = st.query_params.get(key, None)
    except Exception:
        return default
    if isinstance(val, list):
        val = val[0] if val else None
    if val is None or str(val).strip() == "":
        return default
    return str(val)


def set_qp(**kwargs) -> None:
    """Sync query parameters without triggering unnecessary writes; omits None/empty values."""
    try:
        qp = st.query_params
    except Exception:
        return
    for key, val in kwargs.items():
        if val is None or (isinstance(val, str) and val.strip() == ""):
            if key in qp:
                del qp[key]
        else:
            sval = str(val)
            if qp.get(key) != sval:
                qp[key] = sval


def club_profile_url(league: str, club: str) -> str:
    """Return a relative URL targeting the Club Profile page with league & club preselected."""
    return f"club?{urlencode({'league': league, 'club': club})}"


# ---------- Inline club crests & jump-to-profile table helpers ----------

def _normalize_league(lg: str | None) -> str:
    if not isinstance(lg, str):
        return ""
    return club_names.TRANSFER_COMPETITION_TO_LEAGUE.get(lg, lg)


def add_crest_and_link_columns(
    df: pd.DataFrame,
    team_col: str,
    league_col_or_val: str,
    crests: dict,
    *,
    include_link: bool = True,
    crest_col: str = "Crest",
    link_col: str = "Profile",
) -> tuple[pd.DataFrame, dict]:
    """Return (augmented_df, column_config) with inline club crests and optional Club Profile links.

    - league_col_or_val may be either a column name present in df or a constant league string.
    - Supports both canonical league names (La Liga) and Transfermarkt labels (LaLiga).
    - Clubs from uncovered leagues receive None for crest/profile link rather than broken URLs.
    """
    out = df.copy()
    has_league_col = league_col_or_val in out.columns

    matchers: dict[str, object] = {}
    for lg_name, club_map in (crests or {}).items():
        if isinstance(club_map, dict) and club_map:
            matchers[lg_name] = club_names.build_team_matcher(club_map.keys())

    crest_urls: list[str | None] = []
    profile_urls: list[str | None] = []

    for _, row in out.iterrows():
        raw_lg = row[league_col_or_val] if has_league_col else league_col_or_val
        lg = _normalize_league(raw_lg)
        team = str(row[team_col]) if pd.notna(row[team_col]) else ""

        url = club_mod.club_crest_url(crests, lg, team) if lg and team else None
        resolved_team = team
        if url is None and lg in matchers and team:
            matched = matchers[lg](team)
            if matched:
                resolved_team = matched
                url = club_mod.club_crest_url(crests, lg, matched)

        crest_urls.append(url)
        if include_link:
            if lg in (crests or {}) and resolved_team:
                profile_urls.append(club_profile_url(lg, resolved_team))
            else:
                profile_urls.append(None)

    insert_at = list(out.columns).index(team_col) if team_col in out.columns else 0
    out.insert(insert_at, crest_col, crest_urls)
    if include_link:
        out[link_col] = profile_urls

    col_cfg: dict = {
        crest_col: st.column_config.ImageColumn("", width="small"),
    }
    if include_link:
        col_cfg[link_col] = st.column_config.LinkColumn(
            link_col, display_text="Open ↗", width="small"
        )
    return out, col_cfg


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
