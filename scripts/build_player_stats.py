"""Build data/processed/player_stats.csv from ESPN's public soccer APIs.

Fetches verified 2026-27 and 2025-26 player statistics across nine leagues
(La Liga, Premier League, Serie A, Bundesliga, Ligue 1, Primeira Liga, Eredivisie,
Süper Lig, Brasileirão Série A). Brazil's calendar-year 2026 season is stored as 2026-27:
  - Roster & active players per club via site.api.espn.com
  - Full season player statistics (minutes, appearances, starts, goals, assists,
    non-penalty goals, shots, shots on target, key passes / shot assists, cards)
    via sports.core.api.espn.com

Note: Understat.com was unavailable (maintenance page) when checked; ESPN's public
soccer API does not publish xG/xA/npxG, so those columns are left as NaN rather
than estimated or fabricated.

Club names are 100% canonicalized to match data/processed/league_tables.csv via
soccer_story.club_names.

Usage:
    python scripts/build_player_stats.py
"""
from __future__ import annotations

import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soccer_story.club_names import build_team_matcher  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
OUT_PATH = PROCESSED / "player_stats.csv"

# La Liga always first
LEAGUES: list[tuple[str, str]] = [
    ("esp.1", "La Liga"),
    ("eng.1", "Premier League"),
    ("ita.1", "Serie A"),
    ("ger.1", "Bundesliga"),
    ("fra.1", "Ligue 1"),
    ("por.1", "Primeira Liga"),
    ("ned.1", "Eredivisie"),
    ("tur.1", "Süper Lig"),
    ("bra.1", "Brasileirão Série A"),
]

# Season start years to pull (2026 -> 2026-27, 2025 -> 2025-26)
SEASON_YEARS: list[tuple[int, str]] = [
    (2026, "2026-27"),
    (2025, "2025-26"),
]

POS_MAP: dict[str, str] = {
    "G": "GK",
    "GK": "GK",
    "Goalkeeper": "GK",
    "D": "DF",
    "DF": "DF",
    "Defender": "DF",
    "M": "MF",
    "MF": "MF",
    "Midfielder": "MF",
    "F": "FW",
    "FW": "FW",
    "Forward": "FW",
}

# Explicit ESPN displayName -> canonical league_tables.csv team name overrides
EXPLICIT_OVERRIDES: dict[str, str] = {
    "AFC Bournemouth": "Bournemouth",
    "Brighton & Hove Albion": "Brighton",
    "Nottingham Forest": "Nott'm Forest",
    "Wolverhampton Wanderers": "Wolves",
    "Tottenham Hotspur": "Tottenham",
    "Manchester United": "Man United",
    "Manchester City": "Man City",
    "Newcastle United": "Newcastle",
    "West Ham United": "West Ham",
    "Leeds United": "Leeds",
    "Leicester City": "Leicester",
    "Ipswich Town": "Ipswich",
    "Alavés": "Alaves",
    "Atlético Madrid": "Atletico Madrid",
    "Leganés": "Leganes",
    "Deportivo Alavés": "Alaves",
    "Internazionale": "Inter",
    "AC Milan": "Milan",
    "AS Roma": "Roma",
    "Hellas Verona": "Verona",
    "Bayern Munich": "Bayern Munich",
    "Borussia Mönchengladbach": "M'gladbach",
    "1. FC Heidenheim 1846": "Heidenheim",
    "1. FC Union Berlin": "Union Berlin",
    "1. FC Köln": "FC Koln",
    "FC Cologne": "FC Koln",
    "FC St. Pauli": "St Pauli",
    "VfL Wolfsburg": "Wolfsburg",
    "VfL Bochum": "Bochum",
    "VfB Stuttgart": "Stuttgart",
    "SC Freiburg": "Freiburg",
    "FSV Mainz 05": "Mainz",
    "1. FSV Mainz 05": "Mainz",
    "TSG Hoffenheim": "Hoffenheim",
    "RB Leipzig": "RB Leipzig",
    "Bayer Leverkusen": "Leverkusen",
    "Eintracht Frankfurt": "Ein Frankfurt",
    "Borussia Dortmund": "Dortmund",
    "FC Augsburg": "Augsburg",
    "SV Werder Bremen": "Werder Bremen",
    "Holstein Kiel": "Holstein Kiel",
    "Hamburger SV": "Hamburg",
    "Paris Saint-Germain": "Paris SG",
    "Stade Rennais": "Rennes",
    "Stade Brestois 29": "Brest",
    "Stade de Reims": "Reims",
    "AS Monaco": "Monaco",
    "Olympique Lyonnais": "Lyon",
    "Olympique de Marseille": "Marseille",
    "OGC Nice": "Nice",
    "RC Lens": "Lens",
    "RC Strasbourg Alsace": "Strasbourg",
    "AS Saint-Étienne": "St Etienne",
    "AJ Auxerre": "Auxerre",
    "Angers SCO": "Angers",
    "Le Havre AC": "Le Havre",
    "FC Nantes": "Nantes",
    "Toulouse FC": "Toulouse",
    "Montpellier HSC": "Montpellier",
    "LOSC Lille": "Lille",
    "Paris FC": "Paris FC",
    "FC Lorient": "Lorient",
    "FC Metz": "Metz",
    "Real Oviedo": "Oviedo",
    "Elche CF": "Elche",
    "Levante UD": "Levante",
    "Pisa SC": "Pisa",
    "US Cremonese": "Cremonese",
    "US Sassuolo": "Sassuolo",
    "Sunderland": "Sunderland",
    "Burnley": "Burnley",
}

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SoccerStory/1.0)"}


def _get_json(session: requests.Session, url: str, retries: int = 3) -> dict[str, Any] | None:
    for attempt in range(retries):
        try:
            r = session.get(url, timeout=20)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (404, 400):
                return None
        except requests.RequestException:
            pass
        time.sleep(0.35 * (attempt + 1))
    return None


def _build_league_matchers(tables_df: pd.DataFrame) -> dict[str, tuple[set[str], Any]]:
    matchers: dict[str, tuple[set[str], Any]] = {}
    for _, league_name in LEAGUES:
        canon = set(tables_df[tables_df["league"] == league_name]["team"].dropna().unique())
        matchers[league_name] = (canon, build_team_matcher(canon))
    return matchers


def _canonical_club(raw_name: str, league_name: str, matchers: dict[str, tuple[set[str], Any]]) -> str:
    canon_set, matcher = matchers[league_name]
    if raw_name in canon_set:
        return raw_name
    override = EXPLICIT_OVERRIDES.get(raw_name)
    if override and override in canon_set:
        return override
    matched = matcher(raw_name)
    if matched and matched in canon_set:
        return matched
    if override:
        matched2 = matcher(override)
        if matched2 and matched2 in canon_set:
            return matched2
    raise ValueError(f"Unmapped ESPN club {raw_name!r} in {league_name}")


def _extract_stats_map(data: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    splits = data.get("splits") or {}
    for cat in splits.get("categories") or []:
        for st in cat.get("stats") or []:
            name = st.get("name")
            val = st.get("value")
            if name is not None and val is not None:
                try:
                    out[name] = float(val)
                except (TypeError, ValueError):
                    pass
    return out


def _fetch_season_league(
    slug: str,
    league_name: str,
    year: int,
    season_label: str,
    matchers: dict[str, tuple[set[str], Any]],
) -> list[dict[str, Any]]:
    session = requests.Session()
    session.headers.update(HEADERS)

    # 1. Get exact team IDs for this (league, season)
    teams_url = f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/{slug}/seasons/{year}/teams?limit=40"
    teams_data = _get_json(session, teams_url)
    if not teams_data:
        raise RuntimeError(f"Failed to fetch teams list for {league_name} {season_label}")

    team_ids: list[str] = []
    for item in teams_data.get("items") or []:
        ref = item.get("$ref", "")
        m = re.search(r"/teams/(\d+)", ref)
        if m:
            team_ids.append(m.group(1))

    # 2. Fetch all team rosters concurrently
    _tls = threading.local()

    def _thread_session() -> requests.Session:
        sess = getattr(_tls, "session", None)
        if sess is None:
            sess = requests.Session()
            sess.headers.update(HEADERS)
            _tls.session = sess
        return sess

    def fetch_roster(tid: str) -> tuple[str, dict[str, Any] | None]:
        s = _thread_session()
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/teams/{tid}/roster?season={year}"
        return tid, _get_json(s, url)

    active_players: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=10) as ex:
        for tid, rdata in ex.map(fetch_roster, team_ids):
            if not rdata:
                continue
            team_info = rdata.get("team") or {}
            raw_club = team_info.get("displayName") or team_info.get("name") or ""
            if not raw_club:
                continue
            club = _canonical_club(raw_club, league_name, matchers)

            for athlete in rdata.get("athletes") or []:
                aid = str(athlete.get("id", ""))
                pname = (athlete.get("displayName") or athlete.get("fullName") or "").strip()
                if not aid or not pname:
                    continue
                roster_stats = _extract_stats_map(athlete.get("statistics") or {})
                apps = roster_stats.get("appearances", 0.0)
                if apps <= 0:
                    continue
                pos_obj = athlete.get("position") or {}
                raw_pos = pos_obj.get("abbreviation") or pos_obj.get("name") or ""
                pos = POS_MAP.get(raw_pos, "MF")
                active_players.append({
                    "aid": aid,
                    "player": pname,
                    "club": club,
                    "position": pos,
                    "roster_stats": roster_stats,
                })

    # Deduplicate by athlete_id within (season, league) — keep last seen (most recent roster)
    dedup: dict[str, dict[str, Any]] = {}
    for p in active_players:
        dedup[p["aid"]] = p
    unique_players = list(dedup.values())

    # 3. Fetch full core statistics (including minutes, shotAssists/key_passes, penaltyKickGoals) concurrently
    def fetch_core(p: dict[str, Any]) -> dict[str, Any]:
        s = _thread_session()
        url = (
            f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/{slug}"
            f"/seasons/{year}/types/1/athletes/{p['aid']}/statistics/0"
        )
        cdata = _get_json(s, url)
        st = _extract_stats_map(cdata) if cdata else p["roster_stats"]
        if not st:
            st = p["roster_stats"]

        games = int(round(max(0.0, st.get("appearances", p["roster_stats"].get("appearances", 0.0)))))
        starts = int(round(max(0.0, st.get("starts", 0.0))))
        minutes = int(round(max(0.0, st.get("minutes", 0.0))))
        goals = int(round(max(0.0, st.get("totalGoals", p["roster_stats"].get("totalGoals", 0.0)))))
        assists = int(round(max(0.0, st.get("goalAssists", p["roster_stats"].get("goalAssists", 0.0)))))
        pk_goals = int(round(max(0.0, st.get("penaltyKickGoals", 0.0))))
        npg = max(0, goals - pk_goals)
        shots = int(round(max(0.0, st.get("totalShots", p["roster_stats"].get("totalShots", 0.0)))))
        shots_on_target = int(round(max(0.0, st.get("shotsOnTarget", p["roster_stats"].get("shotsOnTarget", 0.0)))))
        key_passes = int(round(max(0.0, st.get("shotAssists", 0.0))))
        yellow_cards = int(round(max(0.0, st.get("yellowCards", p["roster_stats"].get("yellowCards", 0.0)))))
        red_cards = int(round(max(0.0, st.get("redCards", p["roster_stats"].get("redCards", 0.0)))))

        return {
            "season": season_label,
            "league": league_name,
            "club": p["club"],
            "player": p["player"],
            "position": p["position"],
            "games": games,
            "starts": starts,
            "minutes": minutes,
            "goals": goals,
            "assists": assists,
            "goals_assists": goals + assists,
            "shots": shots,
            "shots_on_target": shots_on_target,
            "key_passes": key_passes,
            "xg": np.nan,
            "xa": np.nan,
            "npg": npg,
            "npxg": np.nan,
            "yellow_cards": yellow_cards,
            "red_cards": red_cards,
            "source": "espn",
        }

    rows: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=16) as ex:
        futures = [ex.submit(fetch_core, p) for p in unique_players]
        for fut in as_completed(futures):
            row = fut.result()
            if row["games"] > 0:
                rows.append(row)

    return rows


def blank_untracked_key_passes(df: pd.DataFrame) -> pd.DataFrame:
    """ESPN reports 0 shot assists for every player in some leagues (e.g. Süper Lig).
    Treat an all-zero league-season as unavailable rather than as real zeros."""
    totals = df.groupby(["season", "league"])["key_passes"].transform("sum")
    df["key_passes"] = df["key_passes"].astype("Int64").mask(totals == 0)
    return df


def main() -> None:
    tables_df = pd.read_csv(PROCESSED / "league_tables.csv")
    matchers = _build_league_matchers(tables_df)

    all_rows: list[dict[str, Any]] = []
    t0 = time.time()
    for year, season_label in SEASON_YEARS:
        for slug, league_name in LEAGUES:
            t_lg = time.time()
            rows = _fetch_season_league(slug, league_name, year, season_label, matchers)
            all_rows.extend(rows)
            print(
                f"  {season_label} | {league_name:15s}: {len(rows):4d} players "
                f"({len({r['club'] for r in rows})} clubs) in {time.time() - t_lg:.1f}s",
                flush=True,
            )

    df = blank_untracked_key_passes(pd.DataFrame(all_rows))
    league_rank = {name: i for i, (_, name) in enumerate(LEAGUES)}
    df["_lg_rank"] = df["league"].map(league_rank)
    df = (
        df.sort_values(
            ["season", "_lg_rank", "goals", "assists", "minutes", "player"],
            ascending=[False, True, False, False, False, True],
        )
        .drop(columns=["_lg_rank"])
        .reset_index(drop=True)
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_PATH, index=False)
    print(f"Wrote {len(df)} rows to {OUT_PATH} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
