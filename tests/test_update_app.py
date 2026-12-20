"""Tests for update_app.py: helpers + AppTest smoke (no network, no writes to data/processed)."""
import sys
from pathlib import Path
from unittest import mock

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import update_app as ua  # noqa: E402


def _matches():
    rows = [("A", "B", "2026-12-13", "Premier League"), ("C", "D", "2026-12-14", "La Liga"),
            ("D", "C", "2026-12-07", "La Liga"), ("A", "B", "2026-12-01", "Serie A")]
    df = pd.DataFrame(rows, columns=["home", "away", "date", "league"])
    df["season"] = "2026-27"
    old = pd.DataFrame([("A", "B", "2020-01-01", "La Liga", "2019-20")], columns=df.columns)
    return pd.concat([df, old], ignore_index=True)


def test_season_status_la_liga_first():
    s = ua.season_status(_matches())
    assert list(s.league) == ["La Liga", "Premier League", "Serie A"]
    la = s.iloc[0]
    assert la["matches"] == 2 and la["latest date"] == "2026-12-14" and la["matchdays played"] == 2


def test_real_season_status_la_liga_first():
    s = ua.load_season_status()
    if len(s):
        assert s.league.iloc[0] == "La Liga"


def test_league_sort_key_unknown_last():
    assert sorted(["Zeta", "Ligue 1", "La Liga"], key=ua.league_sort_key) == ["La Liga", "Ligue 1", "Zeta"]


def test_diff_season():
    before = ua.season_status(_matches().iloc[[0, 2]])
    d = ua.diff_season(before, ua.season_status(_matches())).set_index("league")
    assert d.loc["La Liga", "new matches"] == 1 and d.loc["La Liga", "latest date after"] == "2026-12-14"
    assert d.loc["Serie A", "latest date before"] == ""


def test_dataset_status(tmp_path):
    _matches().to_csv(tmp_path / "matches.csv", index=False)
    pd.DataFrame({"season_start": [2024, 2025]}).to_csv(tmp_path / "tv.csv", index=False)
    s = ua.dataset_status(tmp_path).set_index("dataset")
    assert s.loc["matches.csv", "rows"] == 5 and s.loc["matches.csv", "latest match date"] == "2026-12-14"
    assert s.loc["tv.csv", "latest season"] == "2025-26"


def test_step_commands_single_source():
    assert ua.step_command("matchday")[1:] == ["scripts/build_data.py", "--only", "matchday"]
    assert ua.ONLINE_STEPS == ["matchday", "ucl_predictions"]


def test_sync_to_skips_secrets(tmp_path):
    src, dest = tmp_path / "src", tmp_path / "dest"
    (src / "data" / "processed").mkdir(parents=True)
    (src / "data" / "processed" / "x.csv").write_text("a\n1\n")
    (src / "data" / "processed" / ".env").write_text("SECRET")
    dest.mkdir()
    assert ua.sync_to(dest, ["data/processed", "missing"], src_root=src) == ["data/processed"]
    assert (dest / "data/processed/x.csv").exists() and not (dest / "data/processed/.env").exists()


def test_apptest_smoke_no_subprocess():
    from streamlit.testing.v1 import AppTest
    with mock.patch("subprocess.Popen") as popen:
        at = AppTest.from_file(str(ROOT / "update_app.py"), default_timeout=90).run()
        assert not at.exception
        assert any("Update all online data" in b.label for b in at.button)
        assert len(at.dataframe) >= 2
        popen.assert_not_called()


def test_not_in_public_navigation():
    assert "update_app" not in (ROOT / "app" / "streamlit_app.py").read_text()
