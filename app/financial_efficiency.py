"""Cross-League Finances & Efficiency page: Points per €100M revenue & per €M transfer spend."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from utils import (
    PROCESSED,
    add_crest_and_link_columns,
    calendar_season_note,
    data_gap,
    load,
    load_json,
    page_header,
    sort_leagues,
    table_height,
)

from soccer_story import efficiency as eff

page_header(
    "⚡ Cross-League Efficiency",
    "Compare points per €100M of club revenue (top-5 leagues) and points per €M of transfer spend across all covered leagues.",
)

tables = load("league_tables.csv")
transfers = load("transfer_totals.csv")
laliga_fin = load("laliga_finances.csv")
europe_rev = load("club_revenues_europe.csv") if (PROCESSED / "club_revenues_europe.csv").exists() else pd.DataFrame()
crests = load_json("club_crests.json")

all_leagues = sort_leagues(tables["league"].dropna().unique().tolist())

view = st.radio(
    "Efficiency view",
    ["Revenue Efficiency (Points per €100M Revenue)", "Transfer Spend Efficiency (Points per €M Spend)"],
    horizontal=True,
    key="eff_view",
)

if view.startswith("Revenue"):
    @st.cache_data
    def _cached_rev_eff() -> pd.DataFrame:
        return eff.revenue_efficiency(tables, europe_rev, laliga_fin)

    rev_all = _cached_rev_eff()
    if rev_all.empty:
        data_gap("No cross-league club revenue data available.")
        st.stop()

    c1, c2 = st.columns([1.8, 1.0])
    rev_leagues = [lg for lg in all_leagues if lg in set(rev_all["league"])]
    sel_leagues = c1.multiselect("Leagues", rev_leagues, default=rev_leagues, key="eff_rev_leagues")
    rev_seasons = sorted(rev_all["season"].dropna().unique().tolist(), reverse=True)
    sel_season = c2.selectbox("Season", rev_seasons, index=0, key="eff_rev_season")

    no_rev = [lg for lg in all_leagues if lg not in rev_leagues]
    if no_rev:
        st.caption(f"No club revenue data is available yet for {', '.join(no_rev)}.")
    df = rev_all[(rev_all["season"] == sel_season) & (rev_all["league"].isin(sel_leagues or all_leagues))].copy()
    df = df.sort_values(["pts_per_100m_rev", "pts"], ascending=[False, False]).reset_index(drop=True)

    if df.empty:
        st.info(f"No club revenue records matched for {sel_season} in the selected leagues.")
    else:
        best = df.iloc[0]
        richest = df.sort_values("revenue_eur_m", ascending=False).iloc[0]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Most efficient club", best["club"], f"{best['pts_per_100m_rev']:.1f} pts / €100M ({best['league']})")
        k2.metric("Highest revenue", richest["club"], f"€{richest['revenue_eur_m']:,.1f}m ({int(richest['pts'])} pts)")
        k3.metric("Median efficiency", f"{df['pts_per_100m_rev'].median():.1f}", "pts per €100M revenue")
        k4.metric("Clubs covered", f"{len(df)}", f"{df['league'].nunique()} leagues · {sel_season}")

        fig = px.scatter(
            df,
            x="revenue_eur_m",
            y="pts",
            color="league",
            text="club",
            hover_data={
                "club": True,
                "league": True,
                "position": True,
                "revenue_eur_m": ":.1f",
                "pts": True,
                "pts_per_100m_rev": ":.1f",
                "source": True,
            },
            category_orders={"league": all_leagues},
            title=f"League Points vs Club Revenue (€M) — {sel_season}",
            labels={"revenue_eur_m": "Revenue (€M)", "pts": "League Points", "league": "League"},
        )
        fig.update_traces(textposition="top center", marker=dict(size=11, line=dict(width=1, color="#ffffff")))
        fig.update_layout(height=460, margin=dict(l=10, r=10, t=45, b=10), legend_title_text="")
        st.plotly_chart(fig, use_container_width=True)

        df["Source"] = df["source"].map(
            lambda s: "Deloitte Money League" if "Deloitte" in str(s) else "LaLiga filings"
        )
        disp = df[[
            "league", "club", "position", "pts", "ppg", "revenue_eur_m", "pts_per_100m_rev", "rev_m_per_pt", "Source"
        ]].rename(columns={
            "league": "League",
            "club": "Club",
            "position": "Pos",
            "pts": "Pts",
            "ppg": "PPG",
            "revenue_eur_m": "Revenue (€M)",
            "pts_per_100m_rev": "Pts / €100M",
            "rev_m_per_pt": "€M / Pt",
        })
        disp.insert(0, "#", range(1, len(disp) + 1))
        disp_view, crest_cfg = add_crest_and_link_columns(disp, "Club", "League", crests)
        st.dataframe(
            disp_view,
            hide_index=True,
            use_container_width=True,
            height=table_height(len(disp_view), max_rows=35),
            column_config={
                **crest_cfg,
                "PPG": st.column_config.NumberColumn(format="%.2f"),
                "Revenue (€M)": st.column_config.NumberColumn(format="€%.1fm"),
                "Pts / €100M": st.column_config.NumberColumn(format="%.1f"),
                "€M / Pt": st.column_config.NumberColumn(format="€%.2fm"),
            },
        )
        st.caption(
            "**Coverage note:** Primary cross-league revenue comes from the **Deloitte Football Money League** "
            "(Europe's top 20–30 highest-earning clubs each season), supplemented by published **La Liga annual accounts** "
            "for additional Primera clubs. Unranked clubs are left blank and never estimated."
        )

else:
    @st.cache_data
    def _cached_tr_eff() -> pd.DataFrame:
        return eff.transfer_efficiency(tables, transfers)

    tr_all = _cached_tr_eff()
    if tr_all.empty:
        data_gap("No transfer spend efficiency data available.")
        st.stop()

    c1, c2, c3 = st.columns([1.6, 0.9, 1.0])
    sel_leagues = c1.multiselect("Leagues", all_leagues, default=all_leagues, key="eff_tr_leagues")
    tr_seasons = sorted(tr_all["season"].dropna().unique().tolist(), reverse=True)
    sel_season = c2.selectbox("Season", tr_seasons, index=0, key="eff_tr_season")
    spend_mode = c3.radio("Spend basis", ["Gross spend", "Net spend"], horizontal=True, key="eff_tr_mode")

    calendar_season_note(sel_leagues or all_leagues)
    df = tr_all[(tr_all["season"] == sel_season) & (tr_all["league"].isin(sel_leagues or all_leagues))].copy()
    if spend_mode == "Gross spend":
        x_col, ratio_col, per_pt_col = "spend_eur_m", "pts_per_m_gross_spend", "gross_spend_m_per_pt"
        x_label, ratio_label = "Gross Spend (€M)", "Pts / €M Gross"
    else:
        x_col, ratio_col, per_pt_col = "net_spend_eur_m", "pts_per_m_net_spend", "net_spend_m_per_pt"
        x_label, ratio_label = "Net Spend (€M)", "Pts / €M Net"

    valid = df.dropna(subset=[ratio_col]).sort_values([ratio_col, "pts"], ascending=[False, False]).reset_index(drop=True)
    if df.empty:
        st.info(f"No transfer efficiency records found for {sel_season} in the selected leagues.")
    else:
        k1, k2, k3, k4 = st.columns(4)
        if not valid.empty:
            top_eff = valid.iloc[0]
            k1.metric("Most efficient spender", top_eff["club"], f"{top_eff[ratio_col]:.2f} pts / €M ({top_eff['league']})")
        else:
            k1.metric("Most efficient spender", "–")
        top_sp = df.sort_values(x_col, ascending=False).iloc[0]
        k2.metric(f"Highest {spend_mode.lower()}", top_sp["club"], f"€{top_sp[x_col]:,.1f}m ({int(top_sp['pts'])} pts)")
        k3.metric(f"Median {spend_mode.lower()}", f"€{df[x_col].median():,.1f}m", f"{sel_season}")
        k4.metric("Clubs covered", f"{len(df)}", f"{df['league'].nunique()} leagues")

        fig = px.scatter(
            df,
            x=x_col,
            y="pts",
            color="league",
            hover_name="club",
            hover_data={
                "league": True,
                "position": True,
                x_col: ":.1f",
                "pts": True,
                ratio_col: ":.2f",
            },
            category_orders={"league": all_leagues},
            title=f"League Points vs {x_label} — {sel_season}",
            labels={x_col: x_label, "pts": "League Points", "league": "League"},
        )
        if spend_mode == "Net spend":
            fig.add_vline(x=0, line_color="#475569", line_width=1, line_dash="dash")
        fig.update_traces(marker=dict(size=10, line=dict(width=1, color="#ffffff")))
        fig.update_layout(height=440, margin=dict(l=10, r=10, t=45, b=10), legend_title_text="")
        st.plotly_chart(fig, use_container_width=True)

        ranked = df.sort_values([ratio_col, "pts"], ascending=[False, False], na_position="last").reset_index(drop=True)
        disp = ranked[[
            "league", "club", "position", "pts", "ppg", "spend_eur_m", "net_spend_eur_m", ratio_col, per_pt_col
        ]].rename(columns={
            "league": "League",
            "club": "Club",
            "position": "Pos",
            "pts": "Pts",
            "ppg": "PPG",
            "spend_eur_m": "Gross Spend (€M)",
            "net_spend_eur_m": "Net Spend (€M)",
            ratio_col: ratio_label,
            per_pt_col: "€M / Pt",
        })
        disp.insert(0, "#", range(1, len(disp) + 1))
        disp_view, crest_cfg = add_crest_and_link_columns(disp, "Club", "League", crests)
        st.dataframe(
            disp_view,
            hide_index=True,
            use_container_width=True,
            height=table_height(len(disp_view), max_rows=35),
            column_config={
                **crest_cfg,
                "PPG": st.column_config.NumberColumn(format="%.2f"),
                "Gross Spend (€M)": st.column_config.NumberColumn(format="€%.1fm"),
                "Net Spend (€M)": st.column_config.NumberColumn(format="€%+.1fm"),
                ratio_label: st.column_config.NumberColumn(format="%.2f"),
                "€M / Pt": st.column_config.NumberColumn(format="€%.2fm"),
            },
        )
        st.caption(
            "Clubs with €0 gross spend or net-seller seasons (negative net spend) show blank for the corresponding Pts / €M ratio."
        )
