"""Soccerdash local data updater (admin tool, NOT part of the public site).

Run from the project folder on your Mac:
    streamlit run update_app.py

It runs the scripts in scripts/ with your own Python, so it uses zero bot usage.
League matches come only from football-data.co.uk (scripts/build_data.py --only matchday).
It never runs git: after syncing, open GitHub Desktop to commit and push yourself.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
PROCESSED = ROOT / "data" / "processed"
LEAGUE_ORDER = ["La Liga", "Premier League", "Serie A", "Bundesliga", "Ligue 1",
                "Primeira Liga", "Eredivisie", "Süper Lig", "Brasileirão Série A"]
CURRENT_SEASON = "2026-27"

# key -> (label, argv after sys.executable, online?)
STEPS = {
    "matchday": ("League matches, tables & matchdays (football-data.co.uk)", ["scripts/build_data.py", "--only", "matchday"], True),
    "ucl_predictions": ("UCL 2026-27 matches, standings, predictions & sims (UEFA)", ["scripts/build_data.py", "--only", "ucl_predictions"], True),
    "ucl": ("UCL prize money history (local raw files)", ["scripts/build_data.py", "--only", "ucl"], False),
    "finances": ("La Liga club finances (from line_items.csv)", ["scripts/build_data.py", "--only", "finances"], False),
    "tv_rights": ("TV rights (local raw files)", ["scripts/build_tv_rights.py"], False),
}
ONLINE_STEPS = [k for k, v in STEPS.items() if v[2]]
SYNC_SKIP = {".env", "config.pyc", "__pycache__", ".DS_Store"}


def league_sort_key(name: str) -> tuple:
    return (LEAGUE_ORDER.index(name) if name in LEAGUE_ORDER else len(LEAGUE_ORDER), str(name))


def _latest_season(df: pd.DataFrame):
    if "season" in df.columns and len(df):
        return str(df["season"].astype(str).max())
    if "season_start" in df.columns and len(df):
        s = int(pd.to_numeric(df["season_start"], errors="coerce").max())
        return f"{s}-{str(s + 1)[-2:]}"
    return ""


def _latest_date(df: pd.DataFrame):
    for col in ("date", "kickoff_utc", "as_of_utc"):
        if col in df.columns and len(df):
            d = pd.to_datetime(df[col], errors="coerce", utc=True).max()
            return "" if pd.isna(d) else d.strftime("%Y-%m-%d")
    return ""


def dataset_status(processed: Path = PROCESSED) -> pd.DataFrame:
    rows = []
    for f in sorted(processed.glob("*.csv*")):
        try:
            df = pd.read_csv(f, low_memory=False)
            n, season, date = len(df), _latest_season(df), _latest_date(df)
        except Exception as e:  # unreadable file: show it, don't crash
            n, season, date = None, "", f"error: {e}"
        rows.append({"dataset": f.name, "rows": n, "latest season": season, "latest match date": date,
                     "modified": datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")})
    return pd.DataFrame(rows, columns=["dataset", "rows", "latest season", "latest match date", "modified"])


def season_status(matches: pd.DataFrame, season: str = CURRENT_SEASON) -> pd.DataFrame:
    cols = ["league", "matches", "latest date", "matchdays played"]
    m = matches[matches["season"].astype(str) == season]
    if m.empty:
        return pd.DataFrame(columns=cols)
    rows = []
    for lg, g in m.groupby("league"):
        games = pd.concat([g["home"], g["away"]]).value_counts()  # games per team
        rows.append({"league": lg, "matches": len(g),
                     "latest date": pd.to_datetime(g["date"], errors="coerce").max().strftime("%Y-%m-%d"),
                     "matchdays played": int(games.min()) if len(games) else 0})
    out = pd.DataFrame(rows, columns=cols)
    return out.sort_values("league", key=lambda s: s.map(league_sort_key)).reset_index(drop=True)


def load_season_status(processed: Path = PROCESSED) -> pd.DataFrame:
    f = processed / "matches.csv"
    if not f.exists():
        return season_status(pd.DataFrame(columns=["home", "away", "date", "league", "season"]))
    return season_status(pd.read_csv(f, usecols=["home", "away", "date", "league", "season"], low_memory=False))


def diff_season(before: pd.DataFrame, after: pd.DataFrame) -> pd.DataFrame:
    b = before.set_index("league") if len(before) else pd.DataFrame(columns=["matches", "latest date"])
    rows = []
    for _, r in after.iterrows():
        old = b.loc[r["league"]] if r["league"] in b.index else None
        rows.append({"league": r["league"],
                     "new matches": int(r["matches"]) - (int(old["matches"]) if old is not None else 0),
                     "latest date before": old["latest date"] if old is not None else "",
                     "latest date after": r["latest date"]})
    return pd.DataFrame(rows, columns=["league", "new matches", "latest date before", "latest date after"])


def step_command(key: str) -> list[str]:
    return [sys.executable, *STEPS[key][1]]


def run_command(cmd: list[str], on_line=None) -> tuple[int, str]:
    """Run cmd in ROOT, streaming output to on_line. Returns (exit code, full log)."""
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         env={**os.environ, "PYTHONUNBUFFERED": "1"})
    lines = []
    for line in p.stdout:
        lines.append(line)
        if on_line:
            on_line("".join(lines[-40:]))
    return p.wait(), "".join(lines)


def sync_to(dest: Path, parts: list[str], src_root: Path = ROOT) -> list[str]:
    """Copy chosen folders/files into the GitHub Desktop clone. Never runs git."""
    copied = []
    ignore = shutil.ignore_patterns(*SYNC_SKIP)
    for part in parts:
        src = src_root / part
        if not src.exists():
            continue
        if src.is_dir():
            shutil.copytree(src, dest / part, dirs_exist_ok=True, ignore=ignore)
        else:
            shutil.copy2(src, dest / part)
        copied.append(part)
    return copied


def default_sync_path() -> Path:
    return Path.home() / "Desktop" / "GitHub" / "soccerdash"


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="Soccerdash updater", page_icon="⚽", layout="wide")
    st.markdown("""<style>
    .stApp {background: linear-gradient(180deg, #f7f4ef 0%, #ffffff 220px);}
    h1 {letter-spacing:-0.02em; border-bottom:3px solid #c8102e; display:inline-block;}
    [data-testid="stMetric"] {background:#fff; border:1px solid #e6e0d6; border-radius:12px; padding:.75rem .9rem;}
    </style>""", unsafe_allow_html=True)

    st.title("⚽ Soccerdash data updater")
    st.info("**How to use:** in Terminal, from this folder run `streamlit run update_app.py`. "
            "Click **Update all online data**, check the results, then (optionally) sync to your GitHub Desktop "
            "folder and commit/push there. This page is local only and is not part of the public site.")

    def run_steps(keys: list[str]) -> None:
        before = load_season_status()
        for key in keys:
            label = STEPS[key][0]
            with st.status(f"Running: {label}", expanded=True) as box:
                live = st.empty()
                code, log = run_command(step_command(key), lambda t: live.code(t))
                live.empty()
                with st.expander("Log (stdout/stderr)"):
                    st.code(log or "(no output)")
                box.update(label=f"{'✅' if code == 0 else '❌'} {label}", state="complete" if code == 0 else "error")
            if code != 0:
                st.error(f"{label} failed (exit {code}). Later steps were skipped.")
                break
        if "matchday" in keys:
            st.subheader("Before vs after (2026-27)")
            st.dataframe(diff_season(before, load_season_status()), hide_index=True, use_container_width=True)

    st.header("Update")
    if st.button("🔄 Update all online data", type="primary"):
        run_steps(ONLINE_STEPS)
    st.caption("Runs: " + " → ".join(STEPS[k][0] for k in ONLINE_STEPS))

    with st.expander("Update one step only"):
        for key, (label, args, online) in STEPS.items():
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{label}** {'🌐' if online else '💾'}  \n`python {' '.join(args)}`")
            if c2.button("Run", key=f"run_{key}"):
                run_steps([key])

    with st.expander("La Liga club accounts PDF → draft row"):
        st.caption("Runs scripts/extract_accounts.py. Drafts go to line_items_auto_drafts.csv; check them, copy "
                   "verified rows into line_items.csv, then run the La Liga club finances step above.")
        pdf = st.text_input("PDF path")
        c1, c2, c3 = st.columns(3)
        club = c1.text_input("Club", placeholder="Real Betis")
        season = c2.text_input("Season", placeholder="2025-26")
        division = c3.selectbox("Division", ["Primera", "Segunda"])
        prior = st.checkbox("Also draft prior year (--prior)")
        dry = st.checkbox("Dry run (--dry-run)", value=True)
        if st.button("Extract accounts"):
            if not (pdf and club and season):
                st.warning("Fill in PDF path, club and season.")
            else:
                cmd = [sys.executable, "scripts/extract_accounts.py", os.path.expanduser(pdf), "--club", club,
                       "--season", season, "--division", division] + (["--prior"] if prior else []) + (["--dry-run"] if dry else [])
                code, log = run_command(cmd)
                (st.success if code == 0 else st.error)(f"Exit code {code}")
                st.code(log or "(no output)")

    st.header("Current data status")
    st.subheader(f"{CURRENT_SEASON} leagues")
    st.dataframe(load_season_status(), hide_index=True, use_container_width=True)
    st.subheader("All datasets")
    st.dataframe(dataset_status(), hide_index=True, use_container_width=True)

    st.header("Sync to GitHub Desktop folder")
    dest = Path(os.path.expanduser(st.text_input("GitHub Desktop clone", str(default_sync_path()))))
    if not dest.is_dir():
        st.caption(f"Folder not found: {dest}")
    elif dest.resolve() == ROOT.resolve():
        st.caption("That is this folder already; nothing to sync.")
    else:
        parts = ["data/processed"]
        if st.checkbox("Also copy app/, src/, scripts/ and update_app.py"):
            parts += ["app", "src", "scripts", "update_app.py"]
        if st.button("📁 Copy to GitHub Desktop folder"):
            done = sync_to(dest, parts)
            st.success(f"Copied {', '.join(done)}. Now open GitHub Desktop to review, commit and push.")


if __name__ == "__main__":
    main()
