"""Match-level results -> cumulative points after each matchday.

Sources: football-data.co.uk season CSVs (free, no key) from 1993-94, plus jalapic/engsoccerdata
(GitHub, CC0-style open data) for older top-flight seasons: England from 1888-89, Spain from 1928-29,
Italy from 1929-30, France from 1932-33 and the Bundesliga from 1963-64. football-data wins wherever
both cover a season. A team's matchday N is its N-th league
match of the season in date order (postponed games therefore count when they are played).
Points are recomputed with 3 points per win for every season so eras are comparable
(La Liga used 2 points per win until 1994/95).
"""
from __future__ import annotations

import time
from io import StringIO
from pathlib import Path

import pandas as pd

from .http import get

LEAGUES = {"SP1": "La Liga", "E0": "Premier League", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1"}
URL = "https://www.football-data.co.uk/mmz4281/{code}/{league}.csv"

TEAM_NAMES = {  # football-data short names -> readable names (La Liga)
    "Ath Madrid": "Atlético Madrid", "Ath Bilbao": "Athletic Club", "Sociedad": "Real Sociedad",
    "Betis": "Real Betis", "Espanol": "Espanyol", "La Coruna": "Deportivo La Coruña",
    "Vallecano": "Rayo Vallecano", "Celta": "Celta Vigo", "Sp Gijon": "Sporting Gijón",
    "Santander": "Racing Santander", "Gimnastic": "Gimnàstic", "Hercules": "Hércules",
    "Alaves": "Alavés", "Cadiz": "Cádiz", "Almeria": "Almería", "Malaga": "Málaga",
    "Leganes": "Leganés", "Logrones": "Logroñés", "Merida": "Mérida", "Cordoba": "Córdoba",
    "Las Palmas": "Las Palmas", "Valladolid": "Real Valladolid", "Oviedo": "Real Oviedo",
    "Villareal": "Villarreal",  # football-data misspelling in 1998-99
}


def season_codes(first: int = 1993, last: int = 2026) -> list[tuple[str, str]]:
    return [(f"{y % 100:02d}{(y + 1) % 100:02d}", f"{y}-{str(y + 1)[-2:]}") for y in range(first, last + 1)]


def download(raw_dir: Path, leagues=LEAGUES, first: int = 1993, last: int = 2026) -> None:
    """Download missing season files. The current (last) season is always re-downloaded so new
    matchdays come in on every rebuild."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    current = season_codes(last, last)[0][0]
    for lg in leagues:
        for code, _ in season_codes(first, last):
            f = raw_dir / f"{lg}_{code}.csv"
            if f.exists() and f.stat().st_size > 0 and code != current:
                continue
            try:
                f.write_bytes(get(URL.format(code=code, league=lg), retries=2, sleep=1).content)
                time.sleep(0.5)
            except Exception as e:  # noqa: BLE001
                print(f"[matchday] {lg} {code}: {e}")


def load_matches(raw_dir: Path, leagues=LEAGUES) -> pd.DataFrame:
    frames = []
    for lg, name in leagues.items():
        for code, season in season_codes():
            f = raw_dir / f"{lg}_{code}.csv"
            if not f.exists() or f.stat().st_size == 0:
                continue
            text = f.read_bytes().decode("utf-8-sig", errors="ignore")
            df = pd.read_csv(StringIO(text), usecols=lambda c: c in {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"},
                             on_bad_lines="skip")
            df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
            df["date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce", format="mixed")
            df["league"], df["season"] = name, season
            frames.append(df.drop(columns=["Date"]))
    m = pd.concat(frames, ignore_index=True)
    m[["FTHG", "FTAG"]] = m[["FTHG", "FTAG"]].astype(int)
    for c in ("HomeTeam", "AwayTeam"):
        m[c] = m[c].str.strip().replace(TEAM_NAMES)
    return m.rename(columns={"HomeTeam": "home", "AwayTeam": "away", "FTHG": "home_goals", "FTAG": "away_goals"})


def cumulative_points(matches: pd.DataFrame) -> pd.DataFrame:
    home = pd.DataFrame({"league": matches.league, "season": matches.season, "date": matches.date,
                         "team": matches.home, "gf": matches.home_goals, "ga": matches.away_goals})
    away = pd.DataFrame({"league": matches.league, "season": matches.season, "date": matches.date,
                         "team": matches.away, "gf": matches.away_goals, "ga": matches.home_goals})
    t = pd.concat([home, away], ignore_index=True).sort_values(["league", "season", "team", "date"])
    t["w"] = (t.gf > t.ga).astype(int)
    t["d"] = (t.gf == t.ga).astype(int)
    t["l"] = (t.gf < t.ga).astype(int)
    t["pts"] = 3 * t.w + t.d
    g = t.groupby(["league", "season", "team"], sort=False)
    t["matchday"] = g.cumcount() + 1
    for c in ("pts", "w", "d", "l", "gf", "ga"):
        t[f"cum_{c}"] = g[c].cumsum()
    t["cum_gd"] = t.cum_gf - t.cum_ga
    out = t[["league", "season", "team", "matchday", "date", "cum_pts", "cum_w", "cum_d", "cum_l", "cum_gf", "cum_ga", "cum_gd"]]
    return out.rename(columns=lambda c: c.replace("cum_", "")).reset_index(drop=True)


def final_tables(points: pd.DataFrame) -> pd.DataFrame:
    """Final league table per season (replacement for the missing league.csv, 1993/94 onwards)."""
    last = points.sort_values("matchday").groupby(["league", "season", "team"]).tail(1)
    last = last.sort_values(["league", "season", "pts", "gd", "gf"], ascending=[True, True, False, False, False])
    last["position"] = last.groupby(["league", "season"]).cumcount() + 1
    return last.rename(columns={"matchday": "played"})[["league", "season", "position", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts"]]


# ---------------------------------------------------------------- pre-1993 history (engsoccerdata)
HISTORY_URL = "https://raw.githubusercontent.com/jalapic/engsoccerdata/master/data-raw/{name}.csv"
HISTORY_FILES = {"La Liga": "spain", "Premier League": "england", "Serie A": "italy",
                 "Bundesliga": "germany", "Ligue 1": "france"}


def download_history(raw_dir: Path, force: bool = False) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name in HISTORY_FILES.values():
        f = raw_dir / f"{name}.csv"
        if f.exists() and f.stat().st_size > 0 and not force:
            continue
        try:
            f.write_bytes(get(HISTORY_URL.format(name=name), retries=3, sleep=2, timeout=120).content)
        except Exception as e:  # noqa: BLE001
            print(f"[matchday] history {name}: {e}")


def load_history(raw_dir: Path) -> pd.DataFrame:
    """Top-flight league matches from engsoccerdata, in the same shape as load_matches()."""
    frames = []
    for league, name in HISTORY_FILES.items():
        f = raw_dir / f"{name}.csv"
        if not f.exists():
            continue
        d = pd.read_csv(f, low_memory=False)
        d = d[d["tier"] == 1]
        if "round" in d.columns:  # Spain: drop the 1986-87 second phase (play-off groups)
            d = d[d["round"] == "league"]
        d = d.dropna(subset=["home", "visitor", "hgoal", "vgoal"])
        frames.append(pd.DataFrame({
            "home": d["home"].str.strip(), "away": d["visitor"].str.strip(),
            "home_goals": d["hgoal"].astype(int), "away_goals": d["vgoal"].astype(int),
            "date": pd.to_datetime(d["Date"], errors="coerce"), "league": league,
            "season": d["Season"].astype(int).map(lambda y: f"{y}-{str(y + 1)[-2:]}"),
        }))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def name_map(hist: pd.DataFrame, recent: pd.DataFrame) -> dict[str, str]:
    """Map engsoccerdata club names to football-data names by matching the seasons both cover
    (same league, date and score). Names seen fewer than 5 times in the overlap are left alone."""
    keys = ["league", "date", "home_goals", "away_goals"]
    h, r = hist.copy(), recent.copy()
    h["date"], r["date"] = pd.to_datetime(h["date"]), pd.to_datetime(r["date"])
    j = h.merge(r, on=keys, suffixes=("_h", "_r"))
    pairs = pd.concat([j[["home_h", "home_r"]].set_axis(["h", "r"], axis=1),
                       j[["away_h", "away_r"]].set_axis(["h", "r"], axis=1)])
    counts = pairs.value_counts().reset_index(name="n")
    best = counts.sort_values("n", ascending=False).drop_duplicates("h")
    total = counts.groupby("h").n.sum()
    best = best[(best.n >= 5) & (best.n / best.h.map(total) > 0.6)]
    return dict(zip(best.h, best.r))


def merge_history(recent: pd.DataFrame, hist: pd.DataFrame) -> pd.DataFrame:
    """Add historical seasons that football-data does not cover (football-data wins on overlap)."""
    recent = recent.assign(source="football-data.co.uk")
    if hist.empty:
        return recent
    hist = hist.assign(home=hist.home.replace(name_map(hist, recent)), away=hist.away.replace(name_map(hist, recent)))
    have = set(zip(recent.league, recent.season))
    old = hist[[(lg, s) not in have for lg, s in zip(hist.league, hist.season)]].assign(source="engsoccerdata")
    out = pd.concat([old, recent], ignore_index=True)
    out["date"] = pd.to_datetime(out["date"])
    for c in ("home", "away"):
        out[c] = out[c].replace(TEAM_NAMES)
    return out.sort_values(["league", "season", "date"]).reset_index(drop=True)


def coverage(matches: pd.DataFrame) -> pd.DataFrame:
    g = matches.groupby(["league", "source"]).agg(first=("season", "min"), last=("season", "max"),
                                                  seasons=("season", "nunique"), matches=("home", "size"))
    return g.reset_index()
