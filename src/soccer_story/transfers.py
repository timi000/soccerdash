"""Transfer spending per club (refactor of 'Transfer_Scraping.ipynb').

Scrapes transfermarkt.com 'einnahmenausgaben' (income/expenditure) pages per league and season.
NOTE (Dec 2026): transfermarkt returns an empty 202 response to scripted requests from this
environment, so Transfers.csv could not be regenerated here. Run locally if it works for you.
"""
from __future__ import annotations

import re
import time

import numpy as np
import pandas as pd

from .http import read_html

LEAGUES = {"ES1": "laliga", "ES2": "laliga2", "GB1": "premier-league", "GB2": "championship",
           "IT1": "serie-a", "L1": "bundesliga", "FR1": "ligue-1", "NL1": "eredivisie", "PO1": "liga-nos"}
URL = ("https://www.transfermarkt.com/{slug}/einnahmenausgaben/wettbewerb/{code}/plus/0?ids=a&sa="
       "&saison_id={y}&saison_id_bis={y}&nat=&pos=&altersklasse=&w_s=&leihe=&intern=0")


def money_to_eur(s) -> float:
    """'€16.80m' -> 16_800_000, '€500k' -> 500_000, '-' -> 0."""
    s = str(s).replace(",", ".")
    m = re.search(r"([\d.]+)\s*(bn|m|k|Th\.)?", s)
    if not m:
        return 0.0
    mult = {"bn": 1e9, "m": 1e6, "k": 1e3, "Th.": 1e3, None: 1}[m.group(2)]
    return float(m.group(1)) * mult


def scrape(code: str, year: int) -> pd.DataFrame:
    t = read_html(URL.format(slug=LEAGUES[code], code=code, y=year))[1]
    # the table's header is offset by one column: Club.1 = club, Club.2 = expenditure, Arrivals = income
    t = t.rename(columns={"Club.1": "club", "Club.2": "expenditure", "Arrivals": "income"})
    out = pd.DataFrame({"club": t["club"], "season_start": year, "league_code": code,
                        "expenditure_eur": t["expenditure"].map(money_to_eur),
                        "income_eur": t["income"].map(money_to_eur)})
    out["net_eur"] = out.income_eur - out.expenditure_eur
    out["club"] = out["club"].str.replace(r"\s*\((liq\.|diss\.)\)", "", regex=True)
    return out


def scrape_all(first: int = 1995, last: int = 2025, codes=LEAGUES, sleep: float = 2.0) -> pd.DataFrame:
    frames = []
    for code in codes:
        for y in range(first, last + 1):
            try:
                frames.append(scrape(code, y))
            except Exception as e:  # noqa: BLE001
                print(f"[transfers] {code} {y}: {e}")
            time.sleep(sleep)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
