"""UEFA Champions League prize money.

Two parts:
1. Historical club earnings 2003/04-2019/20 parsed from moneycoefficient.com season pages (the
   source used in the original "Champs Money table" notebook). The live site no longer answers,
   so pages are read from the Internet Archive (web.archive.org) when the live site fails.
2. A calculator for the current format (2024-27 cycle) using UEFA's published fixed amounts.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .http import get, read_html

SEASONS = [f"{y}-{str(y + 1)[-2:]}" for y in range(2003, 2020)]  # 2003-04 .. 2019-20
LIVE_URL = "https://www.moneycoefficient.com/champions-league-{season}-season/"
ARCHIVE_URL = "https://web.archive.org/web/2022id_/" + LIVE_URL

STAGE_ORDER = ["Qualifying", "Group stage", "Knockout play-off", "Round of 16", "Quarter-finals", "Semi-finals", "Runner-up", "Champions"]

# Spellings from moneycoefficient -> names used across the project (from the original notebook)
CLUB_NAMES = {
    "Barcelona": "FC Barcelona", "Valencia": "Valencia CF", "Villarreal": "Villarreal CF",
    "Sevilla": "Sevilla FC", "Real Betis": "Real Betis", "Málaga": "Málaga CF", "Deportivo": "Deportivo La Coruña",
    "Celta Vigo": "Celta Vigo", "Atlético": "Atlético Madrid", "Atletico Madrid": "Atlético Madrid",
    "Bayern München": "Bayern Munich", "Internazionale": "Inter", "Milan": "AC Milan", "Porto": "FC Porto",
    "Benfica": "SL Benfica", "Ajax": "Ajax", "Lyon": "Olympique Lyon", "Monaco": "AS Monaco",
    "Marseille": "Olympique Marseille", "Dortmund": "Borussia Dortmund", "Schalke 04": "FC Schalke 04",
    "Leipzig": "RB Leipzig", "Roma": "AS Roma", "Lazio": "SS Lazio", "Napoli": "SSC Napoli",
}
SPANISH = {"Real Madrid", "FC Barcelona", "Atlético Madrid", "Valencia CF", "Villarreal CF", "Sevilla FC",
           "Real Betis", "Málaga CF", "Deportivo La Coruña", "Celta Vigo", "Real Sociedad", "Athletic Bilbao"}


def fetch_season_html(season: str, cache_dir: Path) -> str:
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / f"ucl_{season}.html"
    if f.exists() and f.stat().st_size > 5000:
        return f.read_text(encoding="utf-8", errors="ignore")
    last = None
    for url in (LIVE_URL.format(season=season), ARCHIVE_URL.format(season=season)):
        try:
            html = get(url, retries=3, sleep=10).text
            if "<table" in html:
                f.write_text(html, encoding="utf-8")
                time.sleep(5)
                return html
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"No data for {season}: {last}")


def _num(s) -> int:
    s = str(s).replace("\u00a0", " ").replace(" ", "").replace("–", "0").replace("-", "-")
    s = re.sub(r"[^0-9\-]", "", s)
    return int(s) if s not in ("", "-") else 0


def parse_season(html: str, season: str) -> pd.DataFrame:
    """One row per club: money components in EUR and the stage reached."""
    t = read_html(html, header=0)[0]
    t = t.rename(columns={t.columns[0]: "club_raw"})
    t = t[~t["club_raw"].astype(str).str.contains("Total", case=False)]
    cols = {c: c for c in t.columns}
    for c in t.columns[1:]:
        t[c] = t[c].map(_num) * 1000  # site lists EUR thousands
    final_col = "Finals" if "Finals" in t.columns else "Final"
    r16_col = "Round of 16" if "Round of 16" in t.columns else "Second Round"

    def stage(row):
        if row.get(final_col, 0) > 0:
            return "Final"
        if row.get("Semi-finals", 0) > 0:
            return "Semi-finals"
        if row.get("Quarter-finals", 0) > 0:
            return "Quarter-finals"
        if row.get(r16_col, 0) > 0:
            return "Round of 16"
        return "Group stage"

    t["stage"] = t.apply(stage, axis=1)
    finalists = t[t["stage"] == "Final"]
    if len(finalists) == 2:
        # the winner earns more in the final column (winner's prize); tie-break on total
        w = finalists.sort_values([final_col, "Total"], ascending=False).index[0]
        t.loc[finalists.index, "stage"] = "Runner-up"
        t.loc[w, "stage"] = "Champions"
    ko_cols = [c for c in (r16_col, "Quarter-finals", "Semi-finals", final_col) if c in t.columns]
    out = pd.DataFrame({
        "season": season,
        "club": t["club_raw"].astype(str).str.strip().replace(CLUB_NAMES),
        "starting_fee": t.get("Starting fee", 0) + t.get("Play-offs", 0),
        "match_bonus": t.get("Bonus", 0) + t.get("4th ranked", 0),
        "knockout_bonus": t[ko_cols].sum(axis=1),
        "coefficient": t.get("Coefficient", 0),
        "market_pool": t.get("Market pool", 0),
        "other": t.get("Final account", 0) + t.get("COVID-19", 0),
        "total": t["Total"],
        "stage": t["stage"],
    })
    out["stage_rank"] = out["stage"].map({s: i for i, s in enumerate(STAGE_ORDER)})
    out["is_spanish"] = out["club"].isin(SPANISH)
    out["source"] = "moneycoefficient.com (Internet Archive)"
    return out.reset_index(drop=True)


def build_history(cache_dir: Path) -> pd.DataFrame:
    frames = []
    for s in SEASONS:
        try:
            frames.append(parse_season(fetch_season_html(s, cache_dir), s))
        except Exception as e:  # noqa: BLE001
            print(f"[ucl] skipped {s}: {e}")
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------- current format calculator
@dataclass(frozen=True)
class UCLRates:
    """UEFA Champions League fixed distribution, 2024/25 (UEFA circular 13/2024).

    Excludes the 'value pillar' (coefficient + market pool), which depends on each club's
    10-year UEFA ranking and TV market, so real totals are higher than this estimate.
    """
    starting_fee: float = 18.62e6
    win: float = 2.1e6
    draw: float = 0.7e6
    ranking_share: float = 275_000  # 36 shares for 1st ... 1 share for 36th (666 in total)
    top8_bonus: float = 2.0e6       # direct to round of 16
    pos9_16_bonus: float = 1.0e6    # seeded in knockout play-off
    playoff: float = 1.0e6
    r16: float = 11.0e6
    qf: float = 12.5e6
    sf: float = 15.0e6
    final: float = 18.5e6
    winner: float = 6.5e6


KO_STAGES = ["League phase", "Knockout play-off", "Round of 16", "Quarter-finals", "Semi-finals", "Final (runner-up)", "Winner"]


def estimate_current_format(wins: int, draws: int, league_position: int, stage: str,
                            rates: UCLRates = UCLRates()) -> dict[str, float]:
    """Estimate fixed UEFA prize money for one club in the 36-team league format."""
    if not 1 <= league_position <= 36:
        raise ValueError("league_position must be 1..36")
    parts = {
        "Starting fee": rates.starting_fee,
        "Wins & draws": wins * rates.win + draws * rates.draw,
        "League ranking": (37 - league_position) * rates.ranking_share,
        "Top-16 bonus": rates.top8_bonus if league_position <= 8 else (rates.pos9_16_bonus if league_position <= 16 else 0.0),
    }
    reached = KO_STAGES.index(stage)
    if league_position > 24 and reached > 0:
        raise ValueError("Clubs ranked 25-36 are eliminated after the league phase")
    if league_position <= 8 and stage == "Knockout play-off":
        raise ValueError("Top-8 clubs skip the play-off")
    ko = 0.0
    if 9 <= league_position <= 24 and reached >= 1:
        ko += rates.playoff
    if reached >= 2:
        ko += rates.r16
    if reached >= 3:
        ko += rates.qf
    if reached >= 4:
        ko += rates.sf
    if reached >= 5:
        ko += rates.final
    if reached >= 6:
        ko += rates.winner
    parts["Knockout rounds"] = ko
    parts["Total (excl. value pillar)"] = sum(parts.values())
    return parts


def stage_summary(history: pd.DataFrame) -> pd.DataFrame:
    """Median / min / max total earned by stage reached, per season (historical 'potential')."""
    g = history.groupby(["season", "stage"])["total"].agg(["median", "min", "max", "count"]).reset_index()
    g["stage_rank"] = g["stage"].map({s: i for i, s in enumerate(STAGE_ORDER)})
    return g.sort_values(["season", "stage_rank"])


# ---------------------------------------------------------------- 2020-21 onwards (UEFA reports)
# Per-club UCL totals for 2020-21 .. 2024-25 come from UEFA's yearly distribution reports, as collected by
# the user's own "footballdb" pipeline (table club_uefa_money, metric ucl_total, source uefa_report; the
# 25 Oct 2026 backup in the original project folder). For 2003-04 .. 2018-19 those report totals equal the
# moneycoefficient totals exactly, which is why they can be appended. Only the total is available, not
# the split by component. The stage each club reached comes from UEFA's public match feed.
REPORTS_FILE = "ucl_totals_uefa_reports.csv"
UEFA_MATCHES_URL = "https://match.uefa.com/v5/matches?competitionId=1&seasonYear={y}&limit=500&offset=0&order=ASC"
FEED_ORDER = {"Group stage": 1, "League Phase": 1, "Knockout Phase Play-Offs": 2, "Round of 16": 3,
              "Quarter-finals": 4, "Semi-finals": 5, "Final": 6}
FEED_STAGE = {0: "Qualifying", 1: "Group stage", 2: "Knockout play-off", 3: "Round of 16", 4: "Quarter-finals",
              5: "Semi-finals", 6: "Runner-up", 7: "Champions"}
COUNTRY_CODES = {"England": "ENG", "Spain": "ESP", "Italy": "ITA", "Germany": "GER", "France": "FRA",
                 "Netherlands": "NED", "Portugal": "POR", "Turkey": "TUR", "Greece": "GRE", "Russia": "RUS",
                 "Belgium": "BEL", "Bulgaria": "BUL", "Scotland": "SCO", "Israel": "ISR", "Denmark": "DEN",
                 "Ukraine": "UKR", "Cyprus": "CYP", "Austria": "AUT", "Switzerland": "SUI", "Azerbaijan": "AZE",
                 "Serbia": "SRB", "Czech Republic": "CZE", "Poland": "POL", "Sweden": "SWE", "Slovakia": "SVK",
                 "Norway": "NOR", "Hungary": "HUN", "Croatia": "CRO", "Moldova": "MDA"}
REPORT_NAMES = {  # footballdb spellings -> names used in ucl_prize_money.csv
    "Bayern Munchen": "Bayern Munich", "Atletico Madrid": "Atlético Madrid", "Borussia Dortmund": "Borussia Dortmund",
    "RasenBallsport Leipzig": "RB Leipzig", "Paris Saint-Germain": "Paris Saint-Germain", "Porto": "FC Porto",
    "Benfica": "SL Benfica", "AFC Ajax": "Ajax", "Lazio Roma": "SS Lazio", "Olympique Marseille": "Olympique Marseille",
    "Sp Lisbon": "Sporting CP", "Sp Braga": "SC Braga", "Lille OSC": "Lille", "Celtic FC": "Celtic",
    "Bor. Monchengladbach": "Borussia Mönchengladbach", "Molde Fotballklubb": "Molde FK", "Club Brugge KV": "Club Brugge", "PSV Eindhoven": "PSV Eindhoven",
}


def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(fc|cf|sc|fk|ac|as|sk|kaa|krc|afc|ssc|cd|rc|bsc|gnk|if|sp|ff|tc|kv|osc|ss|vfl|vfb|club|de|cp)\b", " ", s)
    return re.sub(r"[^a-z]", "", s)


def feed_stages(season_year: int, cache_dir: Path) -> pd.DataFrame:
    """Furthest round per club from UEFA's match feed (seasonYear 2021 = 2020-21), qualifying included."""
    import json
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / f"ucl_feed_{season_year}.json"
    if not f.exists():
        f.write_text(get(UEFA_MATCHES_URL.format(y=season_year), retries=3, sleep=2, timeout=60).text, encoding="utf-8")
    matches = json.loads(f.read_text(encoding="utf-8"))
    best, champ = {}, None
    for m in matches:
        rn = m["round"]["metaData"]["name"]
        for side in ("homeTeam", "awayTeam"):
            t = m[side]
            names = t.get("translations", {})
            k = (t["internationalName"], t.get("countryCode", ""), names.get("displayOfficialName", {}).get("EN", ""))
            best[k] = max(best.get(k, 0), FEED_ORDER.get(rn, 0))
        if rn == "Final" and m.get("winner"):
            champ = m["winner"]["match"]["team"]["internationalName"]
    return pd.DataFrame([{"uefa_name": n, "country_code": cc, "official": off,
                          "stage": FEED_STAGE[o + (1 if n == champ else 0)]} for (n, cc, off), o in best.items()])


FEED_NAMES = {  # footballdb spelling -> UEFA feed internationalName, where fuzzy matching is ambiguous
    "AC Milan": "Milan", "Inter": "Inter", "Sp Lisbon": "Sporting CP", "Atletico Madrid": "Atleti",
    "Paris Saint-Germain": "Paris", "RasenBallsport Leipzig": "Leipzig", "Bayern Munchen": "Bayern München",
    "Manchester City": "Man City", "Manchester United": "Man Utd", "Borussia Dortmund": "B. Dortmund",
    "Bor. Monchengladbach": "Mönchengladbach", "Tottenham Hotspur": "Tottenham", "Newcastle United": "Newcastle",
    "Sp Braga": "Braga", "Olympiacos Piraeus": "Olympiacos", "Zenit St. Petersburg": "Zenit",
}


def _match(club: str, cc: str, cand: pd.DataFrame) -> str | None:
    import difflib
    exact = cand[cand.uefa_name == FEED_NAMES.get(club, club)]
    if len(exact) == 1:
        return exact.stage.iloc[0]
    c = cand[cand.country_code == cc]
    if c.empty:
        return None
    target = _norm(club)
    scores = []
    for r in c.itertuples():
        s = max(difflib.SequenceMatcher(None, target, _norm(r.uefa_name)).ratio(),
                difflib.SequenceMatcher(None, target, _norm(r.official)).ratio(),
                1.0 if target and (target in _norm(r.official) or _norm(r.uefa_name) in target) else 0.0)
        scores.append((s, r.Index))
    s, i = max(scores)
    return c.loc[i, "stage"] if s >= 0.6 else None


def report_name_map(rep: pd.DataFrame, history: pd.DataFrame) -> dict[str, str]:
    """footballdb club spelling -> moneycoefficient spelling, learned from 2003-04..2018-19 where the
    totals are identical (same season and same total to the euro)."""
    h = history.assign(y=history.season.str[:4].astype(int))
    j = rep.merge(h, left_on=["season", "value_eur"], right_on=["y", "total"], suffixes=("_r", "_h"))
    j = j[j.club_r != j.club_h]
    m = j.groupby("club_r").club_h.agg(lambda x: x.value_counts().index[0]).to_dict()
    return {**m, **{k: v for k, v in REPORT_NAMES.items() if k not in m}}


def build_recent(raw_dir: Path, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """UCL totals 2020-21 .. 2024-25 (UEFA reports) with the stage reached (UEFA match feed)."""
    rep_all = pd.read_csv(raw_dir / REPORTS_FILE)
    rep_all = rep_all[rep_all.metric == "ucl_total"]
    names = report_name_map(rep_all, history) if history is not None else REPORT_NAMES
    rep = rep_all[rep_all.season >= 2020]
    out = []
    for y, g in rep.groupby("season"):
        st = feed_stages(y + 1, raw_dir / "uefa_feed")
        for r in g.itertuples():
            stage = _match(r.club, COUNTRY_CODES.get(r.club_country, ""), st) or "Unknown"
            out.append({"season": f"{y}-{str(y + 1)[-2:]}", "club": names.get(r.club, r.club),
                        "starting_fee": np.nan, "match_bonus": np.nan, "knockout_bonus": np.nan, "coefficient": np.nan,
                        "market_pool": np.nan, "other": np.nan, "total": r.value_eur, "stage": stage})
    d = pd.DataFrame(out)
    d["stage_rank"] = d["stage"].map({s: i for i, s in enumerate(STAGE_ORDER)})
    d["is_spanish"] = d["club"].isin(SPANISH) | d["club"].isin({"Girona", "Real Sociedad", "Atlético Madrid"})
    d["source"] = "UEFA distribution reports (via footballdb backup) + UEFA match feed"
    return d



def fix_2019_20(history: pd.DataFrame, raw_dir: Path) -> pd.DataFrame:
    """moneycoefficient's archived 2019-20 page is short of UEFA's final report (about 30-55% lower per club,
    it predates the final payments). Use the report total and book the gap as 'other' (final account)."""
    rep = pd.read_csv(raw_dir / REPORTS_FILE)
    rep = rep[rep.metric == "ucl_total"]
    names = report_name_map(rep, history)
    r19 = rep[rep.season == 2019].assign(club=lambda d: d.club.map(lambda c: names.get(c, c)))
    final = dict(zip(r19.club, r19.value_eur))
    h = history.copy()
    sel = (h.season == "2019-20") & h.club.isin(final)
    gap = h.loc[sel, "club"].map(final) - h.loc[sel, "total"]
    h.loc[sel, "other"] = h.loc[sel, "other"] + gap
    h.loc[sel, "total"] = h.loc[sel, "club"].map(final)
    h.loc[sel, "source"] = "moneycoefficient.com + UEFA report final total"
    return h


# ---------------------------------------------------------------- 2026-27 season so far
def season_money_if_table_ended(standings: pd.DataFrame, rates: UCLRates = UCLRates()) -> pd.DataFrame:
    """Fixed UEFA money for the 2026-27 league phase from the real table so far.

    earned_so_far = participation fee + win/draw bonuses (secured already).
    If the table ended as it stands: + ranking shares for the current position
    + the top-16 bonus (1-8: EUR 2m, 9-16: EUR 1m) + play-off fee (9-24)
    + round-of-16 fee (1-8 directly; 9-24 only if they win the play-off).
    The value pillar (coefficient + market pool) is not included.
    """
    s = standings.sort_values("rank").reset_index(drop=True)
    pos = s["rank"].astype(int)
    out = pd.DataFrame({
        "position": pos, "team": s["team"], "played": s["played"], "won": s["won"], "drawn": s["drawn"],
        "lost": s["lost"], "points": s["points"],
    })
    out["participation_fee"] = rates.starting_fee
    out["match_bonuses"] = s["won"] * rates.win + s["drawn"] * rates.draw
    out["earned_so_far"] = out.participation_fee + out.match_bonuses
    out["ranking_money"] = (37 - pos) * rates.ranking_share
    out["top16_bonus"] = np.where(pos <= 8, rates.top8_bonus, np.where(pos <= 16, rates.pos9_16_bonus, 0.0))
    out["playoff_fee"] = np.where((pos >= 9) & (pos <= 24), rates.playoff, 0.0)
    out["r16_fee_if_reached"] = np.where(pos <= 24, rates.r16, 0.0)
    out["status_if_ended_now"] = np.where(pos <= 8, "Round of 16 (direct)",
                                          np.where(pos <= 24, "Knockout play-off", "Eliminated"))
    base = out.earned_so_far + out.ranking_money + out.top16_bonus + out.playoff_fee
    out["total_if_ended_now"] = base + np.where(pos <= 8, rates.r16, 0.0)
    out["total_if_reach_r16"] = np.where(pos <= 24, base + rates.r16, np.nan)
    out["still_to_earn_if_ended_now"] = out.total_if_ended_now - out.earned_so_far
    return out


# ---------------------------------------------------------------- 2026-27 value pillar (estimated)
VALUE_PILLAR_FILE = "ucl_2026_27_value_pillar_footballdb.csv"
VALUE_EU_SHARE = 935_000    # UEFA circular 32/2025: European part of the value pillar, one share
VALUE_NONEU_SHARE = 346_000  # non-European part, one share
VALUE_NAMES = {  # standings name -> footballdb name
    "Paris": "Paris Saint-Germain", "Barcelona": "FC Barcelona", "Como": "Como Calcio",
    "B. Dortmund": "Borussia Dortmund", "Sporting CP": "Sp Lisbon", "Man City": "Manchester City",
    "Villarreal": "Villarreal CF", "Club Brugge": "Club Brugge KV", "Fenerbahçe": "Fenerbahce",
    "Bayern München": "Bayern Munchen", "Atleti": "Atletico Madrid", "Man Utd": "Manchester United",
    "Shakhtar": "Shakhtar Donetsk", "Stuttgart": "VfB Stuttgart", "Napoli": "SSC Napoli",
    "Leipzig": "RasenBallsport Leipzig", "Lille": "Lille OSC", "Bodø/Glimt": "FK Bodø/Glimt",
    "Roma": "AS Roma", "Lens": "RC Lens", "PSV": "PSV Eindhoven", "Slavia Praha": "SK Slavia Prague",
    "Sabah": "Sabah FK", "S. Bratislava": "Slovan Bratislava",
}


def add_value_pillar(money: pd.DataFrame, raw_dir: Path) -> pd.DataFrame:
    """Add the 2026-27 value pillar per club (estimates of UEFA's season allocation).

    Source: the user's footballdb pipeline output ucl_money (backup of 25 Oct 2026), which ranks this
    season's 36 clubs for the value pillar. The amounts equal UEFA circular 32/2025 share values:
    European part = (37 - europe_rank) x EUR 935k (country TV-market ranking combined with the 5-year
    coefficient ranking; the successor of the old market pool), non-European part =
    (37 - coef10_rank) x EUR 346k (10-year coefficient ranking). Clubs not found are left unknown (NaN).
    """
    v = pd.read_csv(raw_dir / VALUE_PILLAR_FILE).set_index("club")
    key = money.team.map(lambda t: VALUE_NAMES.get(t, t))
    out = money.copy()
    out["value_europe_rank"] = key.map(v.europe_rank)
    out["coef10_rank"] = key.map(v.coef10_rank)
    out["value_europe_est"] = (37 - out.value_europe_rank) * VALUE_EU_SHARE
    out["value_non_europe_est"] = (37 - out.coef10_rank) * VALUE_NONEU_SHARE
    # sanity: the recomputed shares must equal the pipeline's stored amounts
    stored_eu, stored_ne = key.map(v.value_europe_eur), key.map(v.value_non_europe_eur)
    bad = ((out.value_europe_est - stored_eu).abs() > 1) | ((out.value_non_europe_est - stored_ne).abs() > 1)
    out.loc[bad, ["value_europe_est", "value_non_europe_est"]] = np.nan
    out["value_pillar_est"] = out.value_europe_est + out.value_non_europe_est
    out["earned_so_far_incl_value"] = out.earned_so_far + out.value_pillar_est
    out["total_if_ended_now_incl_value"] = out.total_if_ended_now + out.value_pillar_est
    out["total_if_reach_r16_incl_value"] = out.total_if_reach_r16 + out.value_pillar_est
    return out
