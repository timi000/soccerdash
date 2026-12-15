"""Final league tables scraper (refactor of 'League Table Scraping.ipynb').

Scrapes worldfootball.net season pages. NOTE (Dec 2026): worldfootball.net answers 403 to
scripted requests, so this may fail; the dashboard instead builds tables from
football-data.co.uk results (see matchday.final_tables). Kept for reference / reuse.
"""
from __future__ import annotations

import time

import pandas as pd

from .http import read_html

BASE = "https://www.worldfootball.net/schedule/{slug}-{a}-{b}/"


def scrape_season(slug: str, start_year: int, table_index: int = 3) -> pd.DataFrame:
    t = read_html(BASE.format(slug=slug, a=start_year, b=start_year + 1))[table_index]
    t = t.drop(columns=[c for c in t.columns if c == "Team"], errors="ignore")
    t = t[["#", "Team.1", "M.", "W", "D", "L", "goals", "Dif.", "Pt."]]
    t.columns = ["position", "team", "played", "w", "d", "l", "goals", "gd", "points_raw"]
    gs = t["goals"].astype(str).str.split(":", n=1, expand=True)
    t["gf"], t["ga"] = pd.to_numeric(gs[0], errors="coerce"), pd.to_numeric(gs[1], errors="coerce")
    for c in ("played", "w", "d", "l", "gd"):
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t["position"] = pd.to_numeric(t["position"], errors="coerce").ffill()  # ties are blank on the site
    t["pts_3"] = t.w * 3 + t.d
    t["season"] = f"{start_year}-{str(start_year + 1)[-2:]}"
    return t.drop(columns=["goals"])


def scrape_range(slug: str, first: int, last: int, sleep: float = 2.0) -> pd.DataFrame:
    frames = []
    for y in range(first, last + 1):
        try:
            frames.append(scrape_season(slug, y))
        except Exception as e:  # noqa: BLE001
            print(f"[league_tables] {slug} {y}: {e}")
        time.sleep(sleep)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
