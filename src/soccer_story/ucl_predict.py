"""UEFA Champions League 2026-27: live standings + Monte Carlo predictions.

Data: UEFA's public match and standings feeds (match.uefa.com / standings.uefa.com, the JSON behind
uefa.com). Only real results are used; nothing is simulated for matches that have been played.

Model (deliberately simple and transparent):
1. Each club starts with an Elo rating from its UEFA club coefficient: 1500 + 150 * z-score of
   log(coefficient + 5). Clubs without a coefficient (debutants such as Como) get the field's
   25th-percentile coefficient.
2. The ratings are updated with every league-phase result so far (Elo, K = 30, goal-difference multiplier).
3. A match is two Poisson goal counts: lambda = 1.35 * exp(+/-0.9 * (rating gap + 60 home) / 400).
4. The remaining league-phase games are played N times (default 10,000); the table is sorted by points,
   goal difference, goals scored, then at random. Then the knockouts follow the 2024+ format: 9-24 play a
   two-legged play-off (9/10 v 23/24, 11/12 v 21/22, 13/14 v 19/20, 15/16 v 17/18), winners meet the
   top 8 in the round of 16 on the fixed seeded bracket, two-legged ties up to the semi-finals and a
   one-off final on neutral ground. Level ties go to extra time/penalties as a 50/50 coin flip weighted
   slightly to the stronger side.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .http import get
from .ucl import estimate_current_format

SEASON_YEAR = 2027  # UEFA labels 2026-27 as seasonYear 2027
MATCHES_URL = "https://match.uefa.com/v5/matches?competitionId=1&seasonYear={y}&limit=500&offset=0&order=ASC"
STANDINGS_URL = "https://standings.uefa.com/v1/standings?competitionId=1&seasonYear={y}"
MU, BETA, HOME, K = 1.35, 0.9, 60.0, 30.0
STAGES = ["Eliminated (25-36)", "Knockout play-off", "Round of 16", "Quarter-finals", "Semi-finals", "Final (runner-up)", "Winner"]


def fetch(raw_dir: Path, season_year: int = SEASON_YEAR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Download (or read cached) UEFA JSON and return (league-phase matches, teams)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for key, url in (("matches", MATCHES_URL), ("standings", STANDINGS_URL)):
        f = raw_dir / f"{key}_{season_year}.json"
        try:
            text = get(url.format(y=season_year), retries=3, sleep=2).text
            json.loads(text)
            f.write_text(text, encoding="utf-8")
        except Exception as e:  # noqa: BLE001 - fall back to the cache
            if not f.exists():
                raise
            print(f"[ucl_predict] using cached {f.name}: {e}")
        out[key] = json.loads(f.read_text(encoding="utf-8"))
    return parse(out["matches"], out["standings"])


def _name(t: dict) -> str:
    return t.get("internationalName") or t.get("translations", {}).get("displayName", {}).get("EN", "?")


def parse(matches_json: list, standings_json: list) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    for m in matches_json:
        if m.get("round", {}).get("metaData", {}).get("name") != "League Phase":
            continue
        sc = (m.get("score") or {}).get("regular") or {}
        rows.append({
            "matchday": int(m["matchday"]["sequenceNumber"]),
            "kickoff_utc": m["kickOffTime"]["dateTime"],
            "home_id": m["homeTeam"]["id"], "home": _name(m["homeTeam"]),
            "away_id": m["awayTeam"]["id"], "away": _name(m["awayTeam"]),
            "status": m["status"],
            "home_goals": sc.get("home") if m["status"] == "FINISHED" else None,
            "away_goals": sc.get("away") if m["status"] == "FINISHED" else None,
        })
    matches = pd.DataFrame(rows).sort_values(["matchday", "kickoff_utc"]).reset_index(drop=True)
    items = standings_json[0]["items"]
    teams = pd.DataFrame([{
        "team_id": i["team"]["id"], "team": _name(i["team"]), "country": i["team"].get("countryCode", ""),
        "rank": i["rank"], "played": i["played"], "won": i["won"], "drawn": i["drawn"], "lost": i["lost"],
        "gf": i["goalsFor"], "ga": i["goalsAgainst"], "gd": i["goalDifference"], "points": i["points"],
        "uefa_coefficient": i.get("rankingCoefficient", 0.0),
    } for i in items]).sort_values("rank").reset_index(drop=True)
    return matches, teams


def ratings(matches: pd.DataFrame, teams: pd.DataFrame) -> pd.Series:
    coef = teams.uefa_coefficient.astype(float)
    coef = coef.where(coef > 0, coef[coef > 0].quantile(0.25))  # no coefficient yet -> 25th percentile
    lc = np.log(coef + 5)
    r = pd.Series((1500 + 150 * (lc - lc.mean()) / lc.std()).to_numpy(), index=teams.team_id.values)
    for m in matches[matches.status == "FINISHED"].itertuples():
        dr = r[m.home_id] + HOME - r[m.away_id]
        exp_h = 1 / (1 + 10 ** (-dr / 400))
        res = 1.0 if m.home_goals > m.away_goals else (0.5 if m.home_goals == m.away_goals else 0.0)
        mult = np.log(abs(m.home_goals - m.away_goals) + 1) + 1 if res != 0.5 else 1.0
        delta = K * mult * (res - exp_h)
        r[m.home_id] += delta
        r[m.away_id] -= delta
    return r


def _lams(rh, ra, home=HOME):
    x = BETA * (rh + home - ra) / 400
    return MU * np.exp(x), MU * np.exp(-x)


def _tie(rng, ra, rb, two_legs=True):
    """True if side a wins. Two legs: b at home first, a at home second (a is the seed)."""
    if two_legs:
        l1b, l1a = _lams(rb, ra)
        l2a, l2b = _lams(ra, rb)
        ga = rng.poisson(l1a) + rng.poisson(l2a)
        gb = rng.poisson(l1b) + rng.poisson(l2b)
    else:
        la, lb = _lams(ra, rb, home=0.0)
        ga, gb = rng.poisson(la), rng.poisson(lb)
    if ga != gb:
        return ga > gb
    p = 1 / (1 + 10 ** (-(ra - rb) / 400))
    return rng.random() < 0.5 + 0.5 * (p - 0.5)


def simulate(matches: pd.DataFrame, teams: pd.DataFrame, n: int = 10_000, seed: int = 2027,
             return_money: bool = False):
    rng = np.random.default_rng(seed)
    r = ratings(matches, teams)
    ids = teams.team_id.tolist()
    idx = {t: i for i, t in enumerate(ids)}
    T = len(ids)
    rv = r[ids].to_numpy()
    base_pts = teams.points.to_numpy().astype(float)
    base_gd = teams.gd.to_numpy().astype(float)
    base_gf = teams.gf.to_numpy().astype(float)
    base_w = teams.won.to_numpy().astype(float)
    base_d = teams.drawn.to_numpy().astype(float)

    rem = matches[matches.status != "FINISHED"]
    hi = rem.home_id.map(idx).to_numpy()
    ai = rem.away_id.map(idx).to_numpy()
    lh, la = _lams(rv[hi], rv[ai])
    gh = rng.poisson(lh, size=(n, len(rem)))
    ga = rng.poisson(la, size=(n, len(rem)))

    pts = np.tile(base_pts, (n, 1)); gd = np.tile(base_gd, (n, 1)); gf = np.tile(base_gf, (n, 1))
    w = np.tile(base_w, (n, 1)); d = np.tile(base_d, (n, 1))
    for j in range(len(rem)):
        h, a = hi[j], ai[j]
        hw, dr_, aw = gh[:, j] > ga[:, j], gh[:, j] == ga[:, j], gh[:, j] < ga[:, j]
        pts[:, h] += 3 * hw + dr_; pts[:, a] += 3 * aw + dr_
        w[:, h] += hw; w[:, a] += aw; d[:, h] += dr_; d[:, a] += dr_
        gd[:, h] += gh[:, j] - ga[:, j]; gd[:, a] += ga[:, j] - gh[:, j]
        gf[:, h] += gh[:, j]; gf[:, a] += ga[:, j]

    key = pts * 1e6 + gd * 1e3 + gf + rng.random((n, T))
    order = np.argsort(-key, axis=1)  # order[s, k] = team index at position k+1
    pos = np.empty_like(order)
    pos[np.arange(n)[:, None], order] = np.arange(1, T + 1)

    reached = np.zeros((n, T), dtype=int)  # index into STAGES
    reached[pos <= 24] = 1
    reached[pos <= 8] = 2
    # R16 bracket slots: seed pair (1/2, 3/4, 5/6, 7/8) meets winner of play-off pair
    po_pairs = {(15, 16): (17, 18), (13, 14): (19, 20), (11, 12): (21, 22), (9, 10): (23, 24)}
    r16_seed = {(1, 2): (15, 16), (3, 4): (13, 14), (5, 6): (11, 12), (7, 8): (9, 10)}
    for s in range(n):
        o = order[s]
        def team(p):
            return o[p - 1]
        po_winner = {}
        for seeded, unseeded in po_pairs.items():
            seeds = list(seeded); rng.shuffle(seeds)
            uns = list(unseeded); rng.shuffle(uns)
            winners = []
            for a_p, b_p in zip(seeds, uns):
                a, b = team(a_p), team(b_p)
                win = a if _tie(rng, rv[a], rv[b]) else b
                reached[s, win] = 2
                winners.append(win)
            po_winner[seeded] = winners
        # round of 16: two halves; 1/2 split across halves
        halves = [[], []]
        for (p1, p2), po in r16_seed.items():
            tops = [team(p1), team(p2)]
            rng.shuffle(tops)
            opp = list(po_winner[po]); rng.shuffle(opp)
            for h in (0, 1):
                halves[h].append((tops[h], opp[h]))
        for h in (0, 1):
            ties = halves[h]  # order: 1/2, 3/4, 5/6, 7/8 slots -> QF pairs (1/2 v 7/8), (3/4 v 5/6)
            r16w = [a if _tie(rng, rv[a], rv[b]) else b for a, b in ties]
            for t in r16w:
                reached[s, t] = 3
            qf = [(r16w[0], r16w[3]), (r16w[1], r16w[2])]
            qfw = [a if _tie(rng, rv[a], rv[b]) else b for a, b in qf]
            for t in qfw:
                reached[s, t] = 4
            sfw = qfw[0] if _tie(rng, rv[qfw[0]], rv[qfw[1]]) else qfw[1]
            reached[s, sfw] = 5
            halves[h] = sfw
        a, b = halves
        champ = a if _tie(rng, rv[a], rv[b], two_legs=False) else b
        reached[s, champ] = 6

    # expected prize money with the existing calculator (fixed UEFA amounts, no value pillar)
    stage_name = {0: "League phase", 1: "Knockout play-off", 2: "Round of 16", 3: "Quarter-finals",
                  4: "Semi-finals", 5: "Final (runner-up)", 6: "Winner"}
    money = np.zeros((n, T))
    cache = {}
    for s_ in range(n):
        for t in range(T):
            p, st = int(pos[s_, t]), int(reached[s_, t])
            if p > 24:
                stg = "League phase"
            elif p > 8 and st == 1:
                stg = "Knockout play-off"
            elif p <= 8 and st == 1:  # cannot happen (top 8 start in the round of 16)
                stg = "League phase"
            else:
                stg = stage_name[st]
            k = (int(w[s_, t]), int(d[s_, t]), p, stg)
            if k not in cache:
                cache[k] = estimate_current_format(*k)["Total (excl. value pillar)"]
            money[s_, t] = cache[k]

    out = teams[["rank", "team", "country", "played", "won", "drawn", "lost", "gd", "points", "uefa_coefficient"]].copy()
    out = out.rename(columns={"rank": "current_rank", "points": "current_points"})
    out["rating"] = rv.round(0)
    out["proj_points"] = pts.mean(axis=0)
    out["proj_rank"] = pos.mean(axis=0)
    out["p_top8"] = (pos <= 8).mean(axis=0)
    out["p_playoff"] = ((pos > 8) & (pos <= 24)).mean(axis=0)
    out["p_eliminated"] = (pos > 24).mean(axis=0)
    out["p_r16"] = (reached >= 2).mean(axis=0)
    out["p_qf"] = (reached >= 3).mean(axis=0)
    out["p_sf"] = (reached >= 4).mean(axis=0)
    out["p_final"] = (reached >= 5).mean(axis=0)
    out["p_win"] = (reached >= 6).mean(axis=0)
    out["exp_prize_eur"] = money.mean(axis=0)
    out["sims"] = n
    out = out.sort_values(["p_win", "proj_points"], ascending=False).reset_index(drop=True)
    if return_money:  # fixed prize money per simulation, columns in standings (teams) order
        return out, pd.DataFrame(money, columns=teams.team.tolist())
    return out
