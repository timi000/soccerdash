"""Build data/processed/tv_rights.csv from the raw TV-money files (run: python scripts/build_tv_rights.py).

Inputs (data/raw/tv_rights/):
  club_tv_money.csv                columns club_id, club_country, club, country, season, value_eur, source
                                   season = START year of the season (2024 -> 2024-25).
  laliga_2025_26_distribution.csv  LaLiga's 2025-26 audiovisual distribution, transcribed from the two LaLiga
                                   tables (Primera and Segunda / Hypermotion), values in EUR millions.

Output: one row per country, club and season with value_eur (blank never becomes 0; a missing season is no row).
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "tv_rights"
OUT = ROOT / "data" / "processed" / "tv_rights.csv"

# Which 2025-26 column is used as the club's TV income. Default: the income ("Ingresos") from the
# distribution AFTER the Plan Impulso assembly adjustments, without relegation compensation and without
# deducting obligaciones. Change to "ingresos_sin_ajustes_eur_m" to use the left-hand table instead.
COL_2025 = "ingresos_tras_ajustes_eur_m"
COLS_2025 = ["club", "division", "ingresos_sin_ajustes_eur_m", "obligaciones_sin_ajustes_eur_m",
             "ingresos_tras_ajustes_eur_m", "compensacion_descenso_eur_m", "ingresos_con_compensacion_eur_m",
             "obligaciones_tras_ajustes_eur_m"]

# 2025-26 LaLiga tables use legal club names; map them onto the club names of the historical series so a
# continuing club is one series. Only the same club is merged (Real Sociedad B stays separate from Real Sociedad).
# The workbook's club_aliases sheet confirms e.g. "Real Betis Balompié" -> Real Betis and "UNION FUTBOLISTICA
# CORDOBESA, S.A.D" -> Cordoba CF.
NAME_MAP_2025 = {
    "Real Sporting de Gijón": "Sporting Gijon", "Real Club Deportivo de La Coruña": "Deportivo La Coruna",
    "Real Sociedad de Fútbol B": "Real Sociedad B", "Cádiz Club de Fútbol": "Cadiz CF",
    "Real Racing Club de Santander": "Racing Santander", "Club Deportivo Castellón": "CD Castellon",
    "Cultural y Deportiva Leonesa": "Cultural Leonesa", "Club Deportivo Mirandés": "CD Mirandés",
    "Real Valladolid Club de Fútbol": "Real Valladolid", "Club Deportivo Leganés": "CD Leganes",
    "Granada Club de Fútbol": "Granada CF", "Real Zaragoza": "Real Zaragoza", "Albacete Balompié": "Albacete",
    "Sociedad Deportiva Eibar": "SD Eibar", "Fútbol Club Andorra": "FC Andorra", "Unión Deportiva Las Palmas": "UD Las Palmas",
    "Unión Futbolística Cordobesa": "Cordoba CF", "Sociedad Deportiva Huesca": "SD Huesca", "Burgos Club de Fútbol": "Burgos CF",
    "Unión Deportiva Almería": "UD Almeria", "Málaga Club de Fútbol": "Malaga CF",
    "Agrupación Deportiva Ceuta Fútbol Club": "AD Ceuta FC",  # first season in the series
    "Sevilla Fútbol Club": "Sevilla FC", "Athletic Club": "Athletic Bilbao", "Fútbol Club Barcelona": "FC Barcelona",
    "R.C.D. Espanyol de Barcelona": "Espanyol Barcelona", "Real Madrid Club de Fútbol": "Real Madrid",
    "Club Atlético de Madrid": "Atletico Madrid", "Real Betis Balompié": "Real Betis", "Levante Unión Deportiva": "Levante UD",
    "Real Sociedad de Fútbol": "Real Sociedad", "Real Club Deportivo Mallorca": "RCD Mallorca", "Valencia Club de Fútbol": "Valencia CF",
    "Club Atlético Osasuna": "CA Osasuna", "Deportivo Alavés": "CD Alaves", "Elche Club de Fútbol": "Elche CF",
    "Villarreal Club de Fútbol": "Villarreal CF", "Real Club Celta de Vigo": "Celta Vigo", "Rayo Vallecano de Madrid": "Rayo Vallecano",
    "Real Oviedo": "Real Oviedo", "Girona Fútbol Club": "Girona", "Getafe Club de Fútbol": "Getafe CF",
}

LEAGUE = {"Spain": "La Liga", "England": "Premier League", "Italy": "Serie A", "Germany": "Bundesliga",
          "France": "Ligue 1", "Netherlands": "Eredivisie"}


def season_label(start: int) -> str:
    return f"{start}-{str(start + 1)[2:]}"


def build() -> pd.DataFrame:
    tv = pd.read_csv(RAW / "club_tv_money.csv")
    tv = tv.dropna(subset=["value_eur"])
    tv = tv[["country", "club", "season", "value_eur", "source"]].rename(columns={"season": "season_start"})
    tv["division"] = pd.NA
    tv["club_legal_name"] = pd.NA
    for c in ["ingresos_sin_ajustes_eur", "obligaciones_sin_ajustes_eur", "compensacion_descenso_eur",
              "ingresos_con_compensacion_eur", "obligaciones_tras_ajustes_eur"]:
        tv[c] = pd.NA
    parts = [tv]
    f25 = RAW / "laliga_2025_26_distribution.csv"
    if f25.exists():
        d = pd.read_csv(f25)
        missing = set(COLS_2025) - set(d.columns)
        assert not missing, f"missing columns in {f25.name}: {missing}"
        unmapped = set(d.club) - set(NAME_MAP_2025)
        assert not unmapped, f"2025-26 club names without a mapping: {sorted(unmapped)}"
        d = d.dropna(subset=[COL_2025])
        if len(d):
            new = pd.DataFrame({
                "country": "Spain", "club": d.club.map(NAME_MAP_2025), "club_legal_name": d.club, "season_start": 2025, "value_eur": d[COL_2025] * 1e6,
                "source": "laliga_2025_26_image", "division": d.division,
                "ingresos_sin_ajustes_eur": d.ingresos_sin_ajustes_eur_m * 1e6,
                "obligaciones_sin_ajustes_eur": d.obligaciones_sin_ajustes_eur_m * 1e6,
                "compensacion_descenso_eur": d.compensacion_descenso_eur_m * 1e6,
                "ingresos_con_compensacion_eur": d.ingresos_con_compensacion_eur_m * 1e6,
                "obligaciones_tras_ajustes_eur": d.obligaciones_tras_ajustes_eur_m * 1e6,
            })
            parts.append(new)
    out = pd.concat(parts, ignore_index=True)
    out["season_start"] = out.season_start.astype(int)
    out["season"] = out.season_start.map(season_label)
    out["league"] = out.country.map(LEAGUE).fillna(out.country)
    assert not out.duplicated(["country", "club", "season"]).any(), "duplicate club-season"
    return out.sort_values(["country", "season_start", "value_eur"], ascending=[True, True, False])


if __name__ == "__main__":
    df = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"wrote {len(df)} rows to {OUT.relative_to(ROOT)}")
    print(df.groupby(["country", "season"]).agg(clubs=("club", "size"), total_eur_m=("value_eur", lambda s: round(s.sum() / 1e6, 2))))
