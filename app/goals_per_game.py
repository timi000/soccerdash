import pandas as pd
import plotly.express as px
import streamlit as st
from utils import calendar_season_note, data_gap, load, page_header, sort_leagues, table_height

from soccer_story import home_advantage as ha

page_header("⚽ Goals per game",
            "Goals per game over time, season by season, by league")

matches = load("matches.csv")
counts = ha.season_counts(matches)
leagues_all = sort_leagues(counts.league.unique())

c1, c2 = st.columns([2, 2])
leagues = c1.multiselect("Leagues (pick one, or several to compare)", leagues_all, default=leagues_all, key="gpg_leagues")
if not leagues:
    st.info("Pick at least one league.")
    st.stop()
years = sorted(counts[counts.league.isin(leagues)].season.unique(), key=lambda s: int(s[:4]))
rng = c2.select_slider("Seasons", options=years, value=(years[0], years[-1]), key="gpg_seasons")
c3, c4 = st.columns([1, 2])
window = c3.slider("Smoothing (seasons)", 1, 10, 1, key="gpg_window",
                   help="1 = each season on its own. Higher = pooled matches of the last N seasons of the league "
                        "(each point covers N seasons, ending in the season shown).")
hide_partial = c4.toggle("Hide possibly incomplete seasons", value=False, key="gpg_hide_partial",
                         help="Off: every season is plotted and flagged in the notes below.")

calendar_season_note(leagues)
lo, hi = int(rng[0][:4]), int(rng[1][:4])
sel = counts[counts.league.isin(leagues) & counts.start_year.between(lo, hi)]
partial = sel[sel.partial]
if hide_partial:
    sel = sel[~sel.partial]
if sel.empty:
    st.info("No seasons left with these filters.")
    st.stop()

series = ha.rates(ha.rolling(sel, window), 3)

tot = ha.pooled(sel, by=None, win_points=3).iloc[0]
m1, m2, m3 = st.columns(3)
m1.metric("Matches", f"{int(tot.matches):,}")
m2.metric("Goals", f"{int(tot.goals):,}" if "goals" in tot.index else f"{tot.goals_pg * tot.matches:,.0f}")
m3.metric("Goals per game", f"{tot.goals_pg:.2f}")
st.caption(f"{', '.join(leagues)} · {rng[0]} to {rng[1]} · {int(sel.shape[0])} league-seasons"
           + (f" · smoothed over {window} seasons" if window > 1 else ""))

if len(partial):
    labels = ", ".join(f"{r.league} {r.season} ({int(r.matches)} of {int(r.expected)} expected" + (", in progress" if r.in_progress else "") + ")"
                       for r in partial.itertuples())
    data_gap(("Hidden from the charts: " if hide_partial else "Plotted, but possibly incomplete: ") + labels +
             ". Expected = a full home-and-away schedule for the clubs in the data; a season is flagged below 90% of that, "
             "or if it is the league's current season and still running. Small samples move the rates more.")


def gapfill(df, key, cols):
    """Add a row (NaN values) for every missing start year of each `key`, so wars leave gaps in the lines, not joins."""
    out = []
    for k, g in df.groupby(key):
        full = pd.RangeIndex(df.start_year.min(), df.start_year.max() + 1, name="start_year")
        g = g.set_index("start_year")[cols].reindex(full)
        g[key] = k
        out.append(g.reset_index())
    return pd.concat(out, ignore_index=True)


d = gapfill(series, "league", ["goals_pg", "season"])
fig = px.line(d, x="start_year", y="goals_pg", color="league", custom_data=["season", "league"], category_orders={"league": leagues_all},
              title="Goals per game",
              labels={"start_year": "Season (start year)", "goals_pg": "Goals per game", "league": "League"})
fig.update_traces(hovertemplate="%{customdata[1]} %{customdata[0]}<br>Goals per game: %{y:.2f}<extra></extra>")
fig.update_layout(margin=dict(t=50, b=20), legend_title_text="")
st.plotly_chart(fig, use_container_width=True)
st.caption("Home goals plus away goals, divided by matches.")

st.subheader("By league")
by_league = ha.pooled(sel, by="league", win_points=3)[["league", "matches", "goals_pg"]]
lg_rank = {lg: i for i, lg in enumerate(leagues_all)}
by_league = by_league.sort_values("league", key=lambda s: s.map(lg_rank))
st.dataframe(by_league, hide_index=True, use_container_width=True, height=table_height(len(by_league)), column_config={
    "league": "League",
    "matches": st.column_config.NumberColumn("Matches", format="%d"),
    "goals_pg": st.column_config.NumberColumn("Goals/game", format="%.2f"),
})

st.subheader("By season" + (f" (smoothed over {window} seasons)" if window > 1 else ""))
t = series.assign(_lr=series["league"].map(lg_rank)).sort_values(["start_year", "_lr"], ascending=[False, True]).drop(columns="_lr")
t["note"] = ""
t.loc[t.partial & ~t.in_progress, "note"] = "possibly incomplete" if window == 1 else "window includes a partial season"
t.loc[t.in_progress, "note"] = "season in progress"
cols = ["season", "league", "matches", "goals_pg", "note"]
st.dataframe(t[cols], hide_index=True, use_container_width=True, column_config={
    "season": "Season",
    "league": "League",
    "matches": st.column_config.NumberColumn("Matches", format="%d"),
    "goals_pg": st.column_config.NumberColumn("Goals/game", format="%.2f"),
    "note": "Note",
})
st.download_button("Download this table (CSV)", t[cols].to_csv(index=False), "goals_per_game.csv", "text/csv")

with st.expander("How the numbers are defined"):
    st.markdown("""
- **Goals per game:** home goals plus away goals, divided by matches.
- **Smoothing:** pools the matches of the last N available seasons of each league (so large seasons weigh more).
- Seasons missing from the data (for example the war years) appear as gaps, not as zeros. Source: top-flight match results in `matches.csv`.
""")
