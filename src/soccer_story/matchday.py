"""Match-level results -> cumulative points after each matchday.

Sources: football-data.co.uk season CSVs (free, no key) from 1993-94, plus jalapic/engsoccerdata
(GitHub, CC0-style open data) for older top-flight seasons: England from 1888-89, Spain from 1928-29,
Italy from 1929-30, France from 1932-33 and the Bundesliga from 1963-64. football-data wins wherever
both cover a season. A team's matchday N is its N-th league
match of the season in date order (postponed games therefore count when they are played).
Points are recomputed with 3 points per win for every season so eras are comparable
(La Liga used 2 points per win until 1994/95).

Primeira Liga (from 1994-95), Eredivisie (from 1993-94), Süper Lig (from 1994-95) and
Brasileirão Série A (from 2012) come only from football-data.co.uk. Brazil plays a
calendar-year season; it is stored under the YYYY-YY label that starts in that year
(2026 -> 2026-27) so every season selector and chart in the app stays consistent.
"""
from __future__ import annotations

import time
from io import StringIO
from pathlib import Path

import pandas as pd

from .http import get

LEAGUES = {"SP1": "La Liga", "E0": "Premier League", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1",
           "P1": "Primeira Liga", "N1": "Eredivisie", "T1": "Süper Lig"}
URL = "https://www.football-data.co.uk/mmz4281/{code}/{league}.csv"
# First season football-data.co.uk actually publishes for a division. P1/9394 is served with
# La Liga (SP1) rows and T1/9394 does not exist.
FIRST_SEASON = {"P1": 1994, "T1": 1994}
# Divisions whose rows must carry the matching Div code.
STRICT_DIV = {"P1", "N1", "T1"}

# Multi-season "extra league" files (calendar-year seasons).
EXTRA_LEAGUES = {"BRA": "Brasileirão Série A"}
EXTRA_URL = "https://www.football-data.co.uk/new/{league}.csv"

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


NEW_LEAGUE_TEAM_NAMES = {  # football-data short names -> readable names for the added leagues
    "P1": {
        "Academico Viseu": "Académico de Viseu", "Famalicao": "Famalicão", "Guimaraes": "Vitória de Guimarães",
        "Maritimo": "Marítimo", "Sp Braga": "Braga", "Sp Lisbon": "Sporting CP", "Campomaior": "Campomaiorense",
        "Desp. Chaves": "Chaves", "Madeira": "União da Madeira", "Uniao Madeira": "União da Madeira",
        "Pacos Ferreira": "Paços de Ferreira", "Setubal": "Vitória de Setúbal", "Leixoes": "Leixões",
        "Academica": "Académica",
    },
    "N1": {
        "Den Haag": "ADO Den Haag", "For Sittard": "Fortuna Sittard", "Nijmegen": "NEC Nijmegen",
        "Zwolle": "PEC Zwolle", "Roda": "Roda JC", "Sparta": "Sparta Rotterdam", "Graafschap": "De Graafschap",
        "Waalwijk": "RKC Waalwijk",
    },
    "T1": {
        "Besiktas": "Beşiktaş", "Buyuksehyr": "İstanbul Başakşehir", "Corum": "Çorum FK",
        "Erzurumspor": "Erzurumspor FK", "Erzurum BB": "Erzurumspor FK", "Eyupspor": "Eyüpspor",
        "Fenerbahce": "Fenerbahçe", "Gaziantep": "Gaziantep FK", "Genclerbirligi": "Gençlerbirliği",
        "Goztep": "Göztepe", "Kasimpasa": "Kasımpaşa", "Antalya": "Antalyaspor", "Karagumruk": "Fatih Karagümrük",
        "Ankaragucu": "Ankaragücü",
    },
    "BRA": {
        "Athletico-PR": "Athletico Paranaense", "Atletico-MG": "Atlético Mineiro", "Botafogo RJ": "Botafogo",
        "Bragantino": "Red Bull Bragantino", "Chapecoense-SC": "Chapecoense", "Flamengo RJ": "Flamengo",
        "Gremio": "Grêmio", "Sao Paulo": "São Paulo", "Vasco": "Vasco da Gama", "Vitoria": "Vitória",
        "America MG": "América Mineiro", "Atletico GO": "Atlético Goianiense", "Avai": "Avaí", "Ceara": "Ceará",
        "Criciuma": "Criciúma", "Cuiaba": "Cuiabá", "Goias": "Goiás", "Nautico": "Náutico", "Parana": "Paraná",
    },
}


def _rename_new_league(df: pd.DataFrame, lg: str) -> pd.DataFrame:
    names = NEW_LEAGUE_TEAM_NAMES.get(lg)
    if not names:
        return df
    for c in ("HomeTeam", "AwayTeam"):
        df[c] = df[c].str.strip()
        if lg == "T1":  # the pre-2002 Erzurumspor is a different club from today's Erzurumspor FK
            old = df[c].isin(["Erzurum", "Erzurumspor"]) & (df["season"] < "2010-11")
            df[c] = df[c].replace(names)
            df.loc[old, c] = "Erzurumspor"
        else:
            df[c] = df[c].replace(names)
    return df


def season_codes(first: int = 1993, last: int = 2026) -> list[tuple[str, str]]:
    return [(f"{y % 100:02d}{(y + 1) % 100:02d}", f"{y}-{str(y + 1)[-2:]}") for y in range(first, last + 1)]


def download(raw_dir: Path, leagues=LEAGUES, first: int = 1993, last: int = 2026) -> None:
    """Download missing season files. The current (last) season is always re-downloaded so new
    matchdays come in on every rebuild."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    current = season_codes(last, last)[0][0]
    for lg in leagues:
        for code, _ in season_codes(max(first, FIRST_SEASON.get(lg, first)), last):
            f = raw_dir / f"{lg}_{code}.csv"
            if f.exists() and f.stat().st_size > 0 and code != current:
                continue
            try:
                f.write_bytes(get(URL.format(code=code, league=lg), retries=2, sleep=1).content)
                time.sleep(0.5)
            except Exception as e:  # noqa: BLE001
                print(f"[matchday] {lg} {code}: {e}")
    if leagues is LEAGUES:
        for lg in EXTRA_LEAGUES:  # one file holds every season, so always refresh it
            f = raw_dir / f"{lg}.csv"
            try:
                f.write_bytes(get(EXTRA_URL.format(league=lg), retries=2, sleep=1, timeout=60).content)
            except Exception as e:  # noqa: BLE001
                print(f"[matchday] {lg}: {e}")


def load_matches(raw_dir: Path, leagues=LEAGUES) -> pd.DataFrame:
    frames = []
    for lg, name in leagues.items():
        for code, season in season_codes(FIRST_SEASON.get(lg, 1993)):
            f = raw_dir / f"{lg}_{code}.csv"
            if not f.exists() or f.stat().st_size == 0:
                continue
            text = f.read_bytes().decode("utf-8-sig", errors="ignore")
            cols = {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"} | ({"Div"} if lg in STRICT_DIV else set())
            df = pd.read_csv(StringIO(text), usecols=lambda c: c in cols, on_bad_lines="skip")
            if "Div" in df.columns:
                df = df[df["Div"].astype(str).str.strip() == lg].drop(columns=["Div"])
            df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
            df["date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce", format="mixed")
            df["league"], df["season"] = name, season
            frames.append(_rename_new_league(df.drop(columns=["Date"]), lg))
    if leagues is LEAGUES:
        frames.extend(load_extra_leagues(raw_dir))
    m = pd.concat(frames, ignore_index=True)
    m[["FTHG", "FTAG"]] = m[["FTHG", "FTAG"]].astype(int)
    for c in ("HomeTeam", "AwayTeam"):
        m[c] = m[c].str.strip().replace(TEAM_NAMES)
    return m.rename(columns={"HomeTeam": "home", "AwayTeam": "away", "FTHG": "home_goals", "FTAG": "away_goals"})


def load_extra_leagues(raw_dir: Path, first: int = 1993, last: int = 2026) -> list[pd.DataFrame]:
    """Calendar-year leagues from football-data.co.uk's /new/ files, labelled by start year."""
    frames = []
    for lg, name in EXTRA_LEAGUES.items():
        f = raw_dir / f"{lg}.csv"
        if not f.exists() or f.stat().st_size == 0:
            continue
        text = f.read_bytes().decode("utf-8-sig", errors="ignore")
        df = pd.read_csv(StringIO(text), usecols=lambda c: c in {"Season", "Date", "Home", "Away", "HG", "AG"},
                         on_bad_lines="skip")
        df = df.dropna(subset=["Season", "Home", "Away", "HG", "AG"])
        year = pd.to_numeric(df["Season"], errors="coerce")
        df = df[year.between(first, last)].copy()
        year = year.loc[df.index].astype(int)
        out = pd.DataFrame({
            "HomeTeam": df["Home"], "AwayTeam": df["Away"], "FTHG": df["HG"], "FTAG": df["AG"],
            "date": pd.to_datetime(df["Date"], dayfirst=True, errors="coerce", format="mixed"),
            "league": name,
            "season": year.map(lambda y: f"{y}-{str(y + 1)[-2:]}"),
        })
        frames.append(_rename_new_league(out, lg))
    return frames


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

