"""La Liga club finances: line items from annual accounts -> ratios.

Line items live in data/raw/club_financials/line_items.csv (EUR thousands), extracted from the
clubs' published annual accounts (PDFs, not committed). Text-layer PDFs were read with
pdftotext; scanned PDFs with the project's OCR cache. See column 'extraction' and 'notes'.

Definitions
- revenue           = Importe neto de la cifra de negocios (net turnover)
- matchday_rev      = ticketing + abonados y socios (+ stadium/VIP/events where reported).
- competitions_rev  = ingresos por competiciones: UEFA and other competition distributions,
                      domestic cups, friendlies. Taken out of matchday. Clubs rarely split UEFA
                      out on its own, so it is shown as "Competitions (incl. UEFA)".
                      FC Barcelona books ticketing and hospitality inside 'ingresos por
                      competiciones'; for Barca those lines stay in matchday and only
                      'amistosos y otros' is competitions.
- tv_rev            = ingresos por retransmisión
- commercial_rev    = comercialización + publicidad / marketing / patrocinio
- ebitda            = resultado de explotación + amortización del inmovilizado
- borrowings        = deudas a largo plazo + deudas a corto plazo (includes transfer debts and other
                      non-financial items for several clubs; kept for reference)
- financial_debt    = interest-bearing debt: bank loans, bonds, stadium financing/securitisation,
                      LaLiga/CVC participative loans, group loans; long + short term. Excludes transfer
                      payables, staff payables, deposits, derivatives, provisions, deferred income.
- cash              = efectivo y otros activos liquidos equivalentes
- net_debt          = financial_debt - cash (negative = net cash)
- player_trading_result = deterioro y resultado por enajenaciones del inmovilizado (player sales result)
- total_liabilities = pasivo no corriente + pasivo corriente
"""
from __future__ import annotations

import numpy as np
import pandas as pd

RATIOS = {
    "net_profit_margin": ("Net profit margin", "net_profit / revenue", True),
    "debt_ratio": ("Debt ratio", "total liabilities / total assets", False),
    "ebitda_to_debt": ("EBITDA / Debt", "EBITDA / borrowings", True),
    "ebitda_to_interest": ("EBITDA / Interest", "EBITDA / finance costs", True),
    "wages_to_revenue": ("Wages / Revenue", "staff costs / revenue", False),
    "tv_share": ("TV revenue / Revenue", "broadcasting / revenue", None),
    "matchday_share": ("Matchday revenue / Revenue", "ticketing + season tickets/members / revenue", None),
    "competitions_share": ("Competitions (incl. UEFA) / Revenue", "competitions / revenue", None),
    "commercial_share": ("Commercial revenue / Revenue", "commercial / revenue", None),
    "ebitda_margin": ("EBITDA / Revenue", "EBITDA / revenue", True),
}  # key: (label, formula, higher_is_better)


def _div(a: pd.Series, b: pd.Series) -> pd.Series:
    b = b.replace(0, np.nan)
    return a / b


def compute_ratios(items: pd.DataFrame) -> pd.DataFrame:
    df = items.copy()
    df["ebitda"] = df["operating_profit"] + df["d_and_a"]
    df["borrowings"] = df[["borrowings_lt", "borrowings_st"]].sum(axis=1, min_count=1)
    df["total_liabilities"] = df["non_current_liabilities"] + df["current_liabilities"]
    for c in ("financial_debt", "cash", "player_trading_result"):
        if c not in df:
            df[c] = np.nan
    df["net_debt"] = df["financial_debt"] - df["cash"]
    # financial debt where disclosed, otherwise total liabilities (flagged for the chart)
    df["debt_or_liabilities"] = df["financial_debt"].fillna(df["total_liabilities"])
    df["debt_is_liabilities_fallback"] = df["financial_debt"].isna() & df["total_liabilities"].notna()
    base = df["revenue"] + df["player_trading_result"].clip(lower=0)
    df["wages_to_revenue_plus_trading"] = _div(df.wages, base.where(df["player_trading_result"].notna()))
    df["net_profit_margin"] = _div(df.net_profit, df.revenue)
    df["debt_ratio"] = _div(df.total_liabilities, df.total_assets)
    df["ebitda_to_debt"] = _div(df.ebitda, df.borrowings)
    df["ebitda_to_interest"] = _div(df.ebitda, df.finance_costs)
    df["wages_to_revenue"] = _div(df.wages, df.revenue)
    df["tv_share"] = _div(df.tv_rev, df.revenue)
    df["matchday_share"] = _div(df.matchday_rev, df.revenue)
    if "competitions_rev" not in df:
        df["competitions_rev"] = np.nan
    df["competitions_share"] = _div(df.competitions_rev, df.revenue)
    # residual of revenue not in TV, matchday, competitions or commercial (blank if a part is missing)
    parts = df[["tv_rev", "matchday_rev", "competitions_rev", "commercial_rev"]]
    df["other_rev"] = df.revenue - parts.sum(axis=1, min_count=4)
    df["other_share"] = _div(df.other_rev, df.revenue)
    df["commercial_share"] = _div(df.commercial_rev, df.revenue)
    df["ebitda_margin"] = _div(df.ebitda, df.revenue)
    # Gross revenue incl. player sales = revenue + player-trading result, counting gains only:
    # a net loss on disposals / impairments adds nothing (it is not deducted).
    pt = df["player_trading_result"]
    df["player_trading_gains"] = pt.clip(lower=0)
    df["gross_revenue"] = (df["revenue"] + df["player_trading_gains"]).where(pt.notna())
    df["wages_to_gross"] = _div(df.wages, df.gross_revenue)
    df["net_profit_margin_gross"] = _div(df.net_profit, df.gross_revenue)
    df["ebitda_margin_gross"] = _div(df.ebitda, df.gross_revenue)
    for k in ("tv", "matchday", "competitions", "commercial", "other"):
        df[f"{k}_share_gross"] = _div(df[f"{k}_rev"], df.gross_revenue)
    df["player_trading_share_gross"] = _div(df["player_trading_gains"], df.gross_revenue)
    # borrowings at ~0 make EBITDA/Debt meaningless (e.g. Athletic Club): blank it out
    df.loc[df["borrowings"] < 0.01 * df["revenue"], "ebitda_to_debt"] = np.nan
    return df
