"""Club profile analytics: form, rivals, titles, crests, revenue, transfers, UCL, recent games."""
from __future__ import annotations

import pandas as pd

from soccer_story.club_names import TRANSFER_COMPETITION_TO_LEAGUE, build_team_matcher


def club_matches(matches: pd.DataFrame, league: str, club: str) -> pd.DataFrame:
    """Return all league matches for club sorted newest-first with normalized columns."""
    sub = matches[
        (matches["league"] == league) & ((matches["home"] == club) | (matches["away"] == club))
    ].copy()
    if sub.empty:
        return pd.DataFrame(
            columns=["date", "season", "opponent", "venue", "gf", "ga", "score", "result", "pts"]
        )
    sub["date"] = pd.to_datetime(sub["date"])
    is_home = sub["home"] == club
    gf = sub["home_goals"].where(is_home, sub["away_goals"]).astype(int)
    ga = sub["away_goals"].where(is_home, sub["home_goals"]).astype(int)
    opponent = sub["away"].where(is_home, sub["home"])
    venue = is_home.map({True: "H", False: "A"})
    result = pd.Series("D", index=sub.index)
    result = result.mask(gf > ga, "W").mask(gf < ga, "L")
    pts = result.map({"W": 3, "D": 1, "L": 0}).astype(int)
    out = pd.DataFrame({
        "date": sub["date"],
        "season": sub["season"],
        "opponent": opponent,
        "venue": venue,
        "gf": gf,
        "ga": ga,
        "score": gf.astype(str) + "–" + ga.astype(str),
        "result": result,
        "pts": pts,
    })
    return out.sort_values("date", ascending=False).reset_index(drop=True)


def summarize_games(games: pd.DataFrame) -> dict[str, object]:
    if games.empty:
        return {"played": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "gd": 0, "pts": 0, "ppg": 0.0, "form": ""}
    w = int((games["result"] == "W").sum())
    d = int((games["result"] == "D").sum())
    l = int((games["result"] == "L").sum())
    gf = int(games["gf"].sum())
    ga = int(games["ga"].sum())
    pts = int(games["pts"].sum())
    n = len(games)
    # Form string oldest -> newest so rightmost is the latest match
    form = " ".join(games["result"].iloc[::-1].tolist())
    return {
        "played": n,
        "w": w,
        "d": d,
        "l": l,
        "gf": gf,
        "ga": ga,
        "gd": gf - ga,
        "pts": pts,
        "ppg": round(pts / n, 2),
        "form": form,
    }


def recent_slices(matches: pd.DataFrame, league: str, club: str) -> dict[str, pd.DataFrame]:
    """Return last 10 overall, last 6 home, and last 6 away games."""
    all_g = club_matches(matches, league, club)
    return {
        "last_10": all_g.head(10).reset_index(drop=True),
        "last_6_home": all_g[all_g["venue"] == "H"].head(6).reset_index(drop=True),
        "last_6_away": all_g[all_g["venue"] == "A"].head(6).reset_index(drop=True),
    }


def historical_win_points(league: str, season: str) -> int:
    """Return the actual historical points-for-a-win rule used in that league and season."""
    start_year = int(str(season).split("-")[0])
    if league == "Premier League":
        return 3 if start_year >= 1981 else 2
    if league == "Serie A":
        return 3 if start_year >= 1994 else 2
    if league == "Ligue 1":
        # France trialed 3 pts/win in 1988-89 only, then adopted it permanently in 1994-95
        return 3 if (start_year >= 1994 or start_year == 1988) else 2
    if league in ("La Liga", "Bundesliga", "Eredivisie", "Primeira Liga"):
        return 3 if start_year >= 1995 else 2
    return 3


# Seasons abandoned without an official champion.
NO_CHAMPION_SEASONS = {("Eredivisie", "2019-20")}


def historical_league_winners(
    matches: pd.DataFrame, league: str, completed_only: bool = True
) -> pd.DataFrame:
    """Compute historical league champions from match results using each era's real rules.

    Applies:
    - Historical 2-pts vs 3-pts per win rule per league/season.
    - Historical goal-average (GF/GA) tiebreakers where applicable:
      England <= 1975-76, Germany <= 1968-69, France <= 1965-66.
    - Head-to-head mini-table tiebreaker for La Liga (all seasons) and Serie A (>= 2005-06).
    """
    sub_lg = matches[matches["league"] == league]
    if sub_lg.empty:
        return pd.DataFrame(columns=["season", "champion", "pts", "win_pts"])

    rows = []
    for season, g in sub_lg.groupby("season", sort=True):
        teams = sorted(set(g["home"]) | set(g["away"]))
        n_teams = len(teams)
        if n_teams < 2:
            continue
        wp = historical_win_points(league, str(season))
        start_year = int(str(season).split("-")[0])
        if (league, str(season)) in NO_CHAMPION_SEASONS:
            continue
        stats = {t: [0, 0, 0, 0, 0] for t in teams}  # pts, gd, gf, ga, played
        wins = {t: 0 for t in teams}
        for r in g.itertuples(index=False):
            hg, ag = int(r.home_goals), int(r.away_goals)
            h, a = r.home, r.away
            stats[h][2] += hg
            stats[h][3] += ag
            stats[h][4] += 1
            stats[a][2] += ag
            stats[a][3] += hg
            stats[a][4] += 1
            if hg > ag:
                stats[h][0] += wp
                wins[h] += 1
            elif ag > hg:
                stats[a][0] += wp
                wins[a] += 1
            else:
                stats[h][0] += 1
                stats[a][0] += 1
        max_played = max(v[4] for v in stats.values())
        if completed_only and max_played < 0.6 * (2 * (n_teams - 1)):
            continue
        for t in stats:
            stats[t][1] = stats[t][2] - stats[t][3]

        def _tie_key(t: str):
            pts, gd, gf, ga, _ = stats[t]
            use_gavg = (
                (league == "Premier League" and start_year <= 1975)
                or (league == "Bundesliga" and start_year <= 1968)
                or (league == "Ligue 1" and start_year <= 1965)
            )
            if use_gavg:
                gavg = gf / ga if ga > 0 else float("inf")
                return (pts, gavg, gf)
            if league == "Brasileirão Série A":
                return (pts, wins[t], gd, gf)
            return (pts, gd, gf)

        ordered = sorted(teams, key=_tie_key, reverse=True)
        top_pts = stats[ordered[0]][0]
        tied = [t for t in ordered if stats[t][0] == top_pts]
        champion = ordered[0]
        if len(tied) > 1 and (league in ("La Liga", "Primeira Liga", "Süper Lig") or (league == "Serie A" and start_year >= 2005)):
            tset = set(tied)
            msub = g[g["home"].isin(tset) & g["away"].isin(tset)]
            mstats = {t: [0, 0, 0] for t in tied}  # h2h_pts, h2h_gd, h2h_gf
            for r in msub.itertuples(index=False):
                hg, ag = int(r.home_goals), int(r.away_goals)
                h, a = r.home, r.away
                mstats[h][2] += hg
                mstats[h][1] += hg - ag
                mstats[a][2] += ag
                mstats[a][1] += ag - hg
                if hg > ag:
                    mstats[h][0] += wp
                elif ag > hg:
                    mstats[a][0] += wp
                else:
                    mstats[h][0] += 1
                    mstats[a][0] += 1
            tied_sorted = sorted(
                tied,
                key=lambda t: (mstats[t][0], mstats[t][1], stats[t][1], stats[t][2]),
                reverse=True,
            )
            champion = tied_sorted[0]

        rows.append({
            "season": str(season),
            "champion": champion,
            "pts": int(stats[champion][0]),
            "win_pts": wp,
        })

    return pd.DataFrame(rows, columns=["season", "champion", "pts", "win_pts"])


def league_titles(
    league_tables: pd.DataFrame,
    league: str,
    club: str,
    completed_only: bool = True,
    matches: pd.DataFrame | None = None,
) -> list[str]:
    """Return seasons where club finished 1st in league.

    When `matches` is provided (preferred), uses real historical 2-pts/3-pts per win
    rules and historical tiebreakers (e.g. La Liga head-to-head). Otherwise falls back
    to `league_tables`.
    """
    if matches is not None:
        winners = historical_league_winners(matches, league, completed_only=completed_only)
        if winners.empty:
            return []
        return winners.loc[winners["champion"] == club, "season"].sort_values().tolist()

    sub = league_tables[league_tables["league"] == league]
    void = {s for lg, s in NO_CHAMPION_SEASONS if lg == league}
    if void:
        sub = sub[~sub["season"].isin(void)]
    if sub.empty:
        return []
    if completed_only:
        season_stats = sub.groupby("season").agg(
            n_teams=("team", "nunique"), max_played=("played", "max")
        )
        full_seasons = season_stats[
            season_stats["max_played"] >= 0.6 * (2 * (season_stats["n_teams"] - 1))
        ].index
        sub = sub[sub["season"].isin(full_seasons)]
    return sub[(sub["team"] == club) & (sub["position"] == 1)]["season"].sort_values().tolist()


def club_crest_url(crests: dict, league: str, club: str) -> str | None:
    """Return the verified crest PNG URL for a club, or None if not in the static mapping."""
    if not crests:
        return None
    lg_map = crests.get(league, {})
    if club in lg_map:
        return lg_map[club]
    for m in crests.values():
        if isinstance(m, dict) and club in m:
            return m[club]
    return None


def current_table_rivals(
    league_tables: pd.DataFrame, league: str, season: str, club: str, window: int = 2
) -> pd.DataFrame:
    """Return clubs immediately around club in the chosen season's standings.

    `pts_diff` is `club_pts - rival_pts`, so a rival with MORE points shows a
    negative gap (a deficit for the club being analyzed), and a rival with FEWER
    points shows a positive gap (a lead for the club).
    """
    sub = league_tables[(league_tables["league"] == league) & (league_tables["season"] == season)].sort_values("position")
    row = sub[sub["team"] == club]
    if row.empty:
        return pd.DataFrame()
    pos = int(row.iloc[0]["position"])
    pts = int(row.iloc[0]["pts"])
    rivals = sub[(sub["position"] >= pos - window) & (sub["position"] <= pos + window)].copy()
    rivals["pts_diff"] = pts - rivals["pts"]
    return rivals[["position", "team", "played", "w", "d", "l", "gd", "pts", "pts_diff"]].reset_index(drop=True)


def historical_h2h_rivals(matches: pd.DataFrame, league: str, club: str, top_n: int = 6) -> pd.DataFrame:
    """Top historical rivals by total league meetings in matches.csv."""
    g = club_matches(matches, league, club)
    if g.empty:
        return pd.DataFrame(columns=["opponent", "played", "w", "d", "l", "gf", "ga", "gd", "win_pct"])
    agg = g.groupby("opponent", as_index=False).agg(
        played=("pts", "size"),
        w=("result", lambda s: int((s == "W").sum())),
        d=("result", lambda s: int((s == "D").sum())),
        l=("result", lambda s: int((s == "L").sum())),
        gf=("gf", "sum"),
        ga=("ga", "sum"),
    )
    agg["gd"] = agg["gf"] - agg["ga"]
    agg["win_pct"] = (agg["w"] / agg["played"] * 100).round(1)
    return agg.sort_values(["played", "opponent"], ascending=[False, True]).head(top_n).reset_index(drop=True)


def club_ucl_status(
    ucl_standings: pd.DataFrame, ucl_prize_money: pd.DataFrame, club: str, canonical_teams: list[str]
) -> dict[str, object]:
    """Check if club is in the 2026-27 UCL standings and summarize historical UCL appearances."""
    matcher = build_team_matcher(canonical_teams)
    current_row = None
    for r in ucl_standings.itertuples(index=False):
        if matcher(r.team) == club:
            current_row = r._asdict()
            break

    hist_seasons: list[str] = []
    if not ucl_prize_money.empty and "club" in ucl_prize_money.columns:
        matched_mask = ucl_prize_money["club"].map(lambda c: matcher(c) == club)
        hist_seasons = sorted(ucl_prize_money.loc[matched_mask, "season"].dropna().unique().tolist())

    return {
        "in_current_ucl": current_row is not None,
        "current_ucl": current_row,
        "historical_ucl_seasons": hist_seasons,
    }


def club_revenue_history(
    laliga_finances: pd.DataFrame, tv_rights: pd.DataFrame, league: str, club: str, league_teams: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (annual_accounts_df, tv_rights_df) for club."""
    matcher = build_team_matcher(league_teams)

    fin_df = pd.DataFrame()
    if league == "La Liga" and not laliga_finances.empty:
        mask = laliga_finances["club"].map(lambda c: matcher(c) == club)
        fin_df = laliga_finances.loc[mask].sort_values("season", ascending=False).reset_index(drop=True)

    tv_df = pd.DataFrame()
    # Eredivisie TV figures repeat the same league total every season and look like placeholders.
    if not tv_rights.empty and league != "Eredivisie":
        sub_tv = tv_rights[tv_rights["league"] == league]
        if not sub_tv.empty:
            mask_tv = sub_tv["club"].map(lambda c: matcher(c) == club)
            tv_df = sub_tv.loc[mask_tv].sort_values("season", ascending=False).reset_index(drop=True)

    return fin_df, tv_df


def club_transfer_history(
    transfer_totals: pd.DataFrame, league: str, club: str, league_teams: list[str]
) -> pd.DataFrame:
    """Return transfer spending/income history for club from transfer_totals.csv."""
    rev_comp = {v: k for k, v in TRANSFER_COMPETITION_TO_LEAGUE.items()}
    comp = rev_comp.get(league)
    if comp is None or transfer_totals.empty:
        return pd.DataFrame()
    sub = transfer_totals[transfer_totals["competition"] == comp].copy()
    if sub.empty:
        return pd.DataFrame()
    matcher = build_team_matcher(league_teams)
    mapped = sub["club"].map(matcher)
    if league == "Primeira Liga" and "Estrela" in set(league_teams):
        # Transfermarkt files CF Estrela da Amadora (2023-24 on) under the old Est Amadora name.
        mapped = mapped.mask((mapped == "Est Amadora") & (sub["season"] >= 2023), "Estrela")
    mask = mapped == club
    df = sub.loc[mask].copy()
    if df.empty:
        return pd.DataFrame()
    df["season_label"] = df["season"].apply(lambda y: f"{int(y)}-{str(int(y) + 1)[-2:]}")
    df["net_spend_eur"] = df["expenditure_eur"].fillna(0) - df["income_eur"].fillna(0)
    return df.sort_values("season", ascending=False).reset_index(drop=True)
