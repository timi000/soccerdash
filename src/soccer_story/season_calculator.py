"""This-season league table calculator: current standings + unplayed fixtures simulation."""
from __future__ import annotations

import pandas as pd

LEAGUE_ZONES: dict[str, dict[str, tuple[int, int]]] = {
    "Premier League": {"UCL": (1, 4), "UEL": (5, 5), "Relegation": (18, 20)},
    "La Liga": {"UCL": (1, 4), "UEL": (5, 6), "Relegation": (18, 20)},
    "Serie A": {"UCL": (1, 4), "UEL": (5, 6), "Relegation": (18, 20)},
    "Bundesliga": {"UCL": (1, 4), "UEL": (5, 6), "Relegation": (16, 18)},
    "Ligue 1": {"UCL": (1, 4), "UEL": (5, 6), "Relegation": (16, 18)},
    "Primeira Liga": {"UCL": (1, 2), "UEL": (3, 3), "Relegation": (16, 18)},
    "Eredivisie": {"UCL": (1, 3), "UEL": (4, 4), "Relegation": (16, 18)},
    "Süper Lig": {"UCL": (1, 2), "UEL": (3, 3), "Relegation": (16, 18)},
    "Brasileirão Série A": {"Libertadores": (1, 6), "Relegation": (17, 20)},
}


def latest_season_for_league(matches: pd.DataFrame, league: str) -> str:
    seasons = sorted(matches.loc[matches["league"] == league, "season"].dropna().unique())
    if not seasons:
        raise ValueError(f"No matches found for league {league!r}")
    return seasons[-1]


H2H_LEAGUES = {"La Liga", "Serie A", "Primeira Liga", "Süper Lig"}
WINS_FIRST_LEAGUES = {"Brasileirão Série A"}


def tiebreak_rule(league: str | None) -> str:
    if league in H2H_LEAGUES:
        return "Head-to-head (H2H pts → H2H GD → H2H goals → overall GD → overall goals → name)"
    if league in WINS_FIRST_LEAGUES:
        return "Wins (W → GD → goals scored → name)"
    return "Overall goal difference (GD → goals scored → name)"


def _mini_stats(matches_subset: pd.DataFrame, group: list[str]) -> dict[str, list[int]]:
    g = set(group)
    st_ = {t: [0, 0, 0] for t in group}  # pts, gd, gf
    for r in matches_subset.itertuples(index=False):
        if r.home in g and r.away in g:
            hg, ag = int(r.home_goals), int(r.away_goals)
            st_[r.home][1] += hg - ag
            st_[r.home][2] += hg
            st_[r.away][1] += ag - hg
            st_[r.away][2] += ag
            if hg > ag:
                st_[r.home][0] += 3
            elif ag > hg:
                st_[r.away][0] += 3
            else:
                st_[r.home][0] += 1
                st_[r.away][0] += 1
    return st_


def rank_table(df: pd.DataFrame, matches_subset: pd.DataFrame, league: str | None) -> pd.DataFrame:
    """Sort a table by points with league-specific tie-breakers and reset positions.

    La Liga / Serie A: teams level on points are separated by a head-to-head mini-table
    (works for 2-way and 3+-way ties) built from all matches in `matches_subset`
    (played + projected). Other leagues: overall GD, then goals scored.
    """
    df = df.drop(columns=["position"], errors="ignore")
    df = df.sort_values(["pts", "gd", "gf", "team"], ascending=[False, False, False, True]).reset_index(drop=True)
    if league in WINS_FIRST_LEAGUES and not df.empty:
        df = df.sort_values(["pts", "w", "gd", "gf", "team"], ascending=[False, False, False, False, True]).reset_index(drop=True)
    if league in H2H_LEAGUES and not df.empty:
        order: list[str] = []
        for _, grp in df.groupby("pts", sort=False):
            teams = grp["team"].tolist()
            if len(teams) > 1:
                ms = _mini_stats(matches_subset, teams)
                info = grp.set_index("team")
                teams = sorted(teams, key=lambda t: (-ms[t][0], -ms[t][1], -ms[t][2],
                                                     -int(info.at[t, "gd"]), -int(info.at[t, "gf"]), t))
            order.extend(teams)
        df = df.set_index("team").loc[order].reset_index()
    df.insert(0, "position", range(1, len(df) + 1))
    return df


def build_table(matches_subset: pd.DataFrame, teams: list[str] | None = None, league: str | None = None) -> pd.DataFrame:
    """Compute 3-1-0 league table; ties broken per league (H2H for La Liga/Serie A, else GD)."""
    if teams is None:
        teams = sorted(set(matches_subset["home"]).union(matches_subset["away"]))
    stats = {
        t: {"team": t, "played": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "pts": 0}
        for t in teams
    }
    for r in matches_subset.itertuples(index=False):
        h, a = r.home, r.away
        if h not in stats or a not in stats:
            continue
        hg, ag = int(r.home_goals), int(r.away_goals)
        sh, sa = stats[h], stats[a]
        sh["played"] += 1
        sa["played"] += 1
        sh["gf"] += hg
        sh["ga"] += ag
        sa["gf"] += ag
        sa["ga"] += hg
        if hg > ag:
            sh["w"] += 1
            sh["pts"] += 3
            sa["l"] += 1
        elif hg < ag:
            sa["w"] += 1
            sa["pts"] += 3
            sh["l"] += 1
        else:
            sh["d"] += 1
            sa["d"] += 1
            sh["pts"] += 1
            sa["pts"] += 1
    df = pd.DataFrame(stats.values())
    if df.empty:
        return pd.DataFrame(columns=["position", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts", "ppg"])
    df["gd"] = df["gf"] - df["ga"]
    df["ppg"] = (df["pts"] / df["played"].where(df["played"] > 0)).fillna(0.0).round(2)
    return rank_table(df, matches_subset, league)


def unplayed_fixtures(matches: pd.DataFrame, league: str, season: str) -> pd.DataFrame:
    """Return all double-round-robin (home, away) pairings not yet played in this league-season."""
    sub = matches[(matches["league"] == league) & (matches["season"] == season)]
    teams = sorted(set(sub["home"]).union(sub["away"]))
    played_pairs = set(zip(sub["home"], sub["away"]))
    rows = [
        {"home": h, "away": a}
        for h in teams
        for a in teams
        if h != a and (h, a) not in played_pairs
    ]
    return pd.DataFrame(rows, columns=["home", "away"])


def assign_matchdays(unplayed: pd.DataFrame, played: pd.DataFrame) -> pd.DataFrame:
    """Give every unplayed fixture a generated matchday number.

    matches.csv has no future fixture dates, so this is a GENERATED round-robin style
    schedule, not the official calendar: rounds are filled greedily (clubs with the most
    remaining games first) so each club plays at most once per matchday and every
    remaining fixture lands in exactly one matchday. Numbering continues after the
    most-advanced club's current matchday.
    """
    out = unplayed[["home", "away"]].copy().reset_index(drop=True)
    out["matchday"] = 0
    if out.empty:
        return out
    counts = pd.concat([played["home"], played["away"]]).value_counts()
    md = int(counts.max()) + 1 if not counts.empty else 1
    remaining = set(out.index)
    while remaining:
        rem_df = out.loc[sorted(remaining)]
        load = pd.concat([rem_df["home"], rem_df["away"]]).value_counts()
        cand = sorted(remaining, key=lambda i: (-(load[out.at[i, "home"]] + load[out.at[i, "away"]]),
                                                out.at[i, "home"], out.at[i, "away"]))
        used: set[str] = set()
        for i in cand:
            h, a = out.at[i, "home"], out.at[i, "away"]
            if h in used or a in used:
                continue
            used.update((h, a))
            out.at[i, "matchday"] = md
            remaining.discard(i)
        md += 1
    return out.sort_values(["matchday", "home"]).reset_index(drop=True)


def remaining_fixtures(
    matches: pd.DataFrame,
    league: str,
    season: str,
    official_fixtures: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, bool, str]:
    """Return (remaining_df, is_official, source_label) with columns ['matchday', 'date', 'home', 'away'].

    When `official_fixtures` contains rows for (league, season), uses the exact official
    matchday and date for every fixture whose (home, away) pairing has not yet been
    played in `matches`. Otherwise falls back to the generated round-robin schedule.
    """
    sub = matches[(matches["league"] == league) & (matches["season"] == season)]
    played_pairs = set(zip(sub["home"], sub["away"]))

    if official_fixtures is not None and not official_fixtures.empty:
        fx = official_fixtures[
            (official_fixtures["league"] == league) & (official_fixtures["season"] == season)
        ].copy()
        if not fx.empty:
            keep = [
                (h, a) not in played_pairs
                for h, a in zip(fx["home_team"], fx["away_team"])
            ]
            rem = fx.loc[keep, ["matchday", "date", "home_team", "away_team"]].rename(
                columns={"home_team": "home", "away_team": "away"}
            )
            rem["matchday"] = rem["matchday"].astype(int)
            rem["date"] = rem["date"].fillna("").astype(str)
            rem = rem.sort_values(["matchday", "date", "home"]).reset_index(drop=True)
            src = str(fx["source"].iloc[0]) if "source" in fx.columns and not fx["source"].isna().all() else "official"
            return rem, True, src

    unp = unplayed_fixtures(matches, league, season)
    sched = assign_matchdays(unp, sub)
    sched.insert(1, "date", "")
    return sched[["matchday", "date", "home", "away"]], False, "generated"


def zone_label(league: str, position: int, n_teams: int) -> str:
    zones = LEAGUE_ZONES.get(league)
    if zones and league in ("Primeira Liga", "Eredivisie", "Süper Lig", "Brasileirão Série A"):
        lo, hi = zones["Relegation"]
        if n_teams != hi:  # older seasons had a different number of clubs
            zones = {**zones, "Relegation": (max(1, n_teams - (hi - lo)), n_teams)}
    if zones:
        for label, (lo, hi) in zones.items():
            if lo <= position <= hi:
                return label
        return ""
    if position <= 4:
        return "UCL"
    if position >= max(1, n_teams - 2):
        return "Relegation"
    return ""


def simulate_season_table(
    played_matches: pd.DataFrame,
    predicted_fixtures: pd.DataFrame,
    league: str,
    project_remaining_by_ppg: bool = False,
) -> pd.DataFrame:
    """Combine actual played matches with user-entered fixture predictions.

    predicted_fixtures has columns ['home', 'away', 'home_goals', 'away_goals'];
    rows with NaN goals are ignored unless project_remaining_by_ppg=True, in which
    case untouched remaining fixtures are projected using each team's current PPG
    (clearly marked as an estimate in the UI).
    """
    teams = sorted(set(played_matches["home"]).union(played_matches["away"]))
    actual = build_table(played_matches, teams, league)
    actual_pos = actual.set_index("team")["position"].to_dict()
    actual_pts = actual.set_index("team")["pts"].to_dict()

    valid_preds = pd.DataFrame(columns=["home", "away", "home_goals", "away_goals"])
    if predicted_fixtures is not None and not predicted_fixtures.empty:
        mask = predicted_fixtures["home_goals"].notna() & predicted_fixtures["away_goals"].notna()
        valid_preds = predicted_fixtures.loc[mask, ["home", "away", "home_goals", "away_goals"]].copy()
        valid_preds["home_goals"] = valid_preds["home_goals"].astype(int)
        valid_preds["away_goals"] = valid_preds["away_goals"].astype(int)

    combined = pd.concat(
        [played_matches[["home", "away", "home_goals", "away_goals"]], valid_preds],
        ignore_index=True,
    )
    projected = build_table(combined, teams, league)

    if project_remaining_by_ppg and predicted_fixtures is not None and not predicted_fixtures.empty:
        untouched = predicted_fixtures[
            predicted_fixtures["home_goals"].isna() | predicted_fixtures["away_goals"].isna()
        ]
        if not untouched.empty:
            ppg_map = actual.set_index("team")["ppg"].to_dict()
            rem_counts = untouched["home"].value_counts().add(untouched["away"].value_counts(), fill_value=0)
            extra_pts = {t: round(float(rem_counts.get(t, 0)) * float(ppg_map.get(t, 0.0))) for t in teams}
            projected["played"] = projected["played"] + projected["team"].map(lambda t: int(rem_counts.get(t, 0)))
            projected["pts"] = projected["pts"] + projected["team"].map(extra_pts)
            projected["ppg"] = (projected["pts"] / projected["played"].where(projected["played"] > 0)).fillna(0.0).round(2)
            projected = rank_table(projected, combined, league)

    n_teams = len(teams)
    projected["actual_pos"] = projected["team"].map(actual_pos)
    projected["pos_change"] = projected["actual_pos"] - projected["position"]
    projected["pts_gained"] = projected["pts"] - projected["team"].map(actual_pts)
    projected["zone"] = [zone_label(league, p, n_teams) for p in projected["position"]]
    return projected
