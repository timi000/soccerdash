"""Draft a line_items.csv row from a club's annual accounts PDF.

Usage (from the repo root):
    python scripts/extract_accounts.py path/to/club_2025-26_accounts.pdf --club "Real Betis" --season 2025-26 --division Primera
    python scripts/extract_accounts.py ... --prior      # also draft the prior-year column (season before)
    python scripts/extract_accounts.py ... --dry-run    # print the draft, don't write anything

The PDF text is read with pdftotext -layout. If the PDF is scanned (no text layer) and tesseract is
installed, the pages are OCR'd with pdftoppm + tesseract (Spanish). The script searches the profit and
loss statement and the balance sheet for the key lines and takes the first amount columns.

Drafts are written to data/raw/club_financials/line_items_auto_drafts.csv, flagged
extraction=auto_check. line_items.csv is never modified: check every figure against the PDF, fix the
revenue split, copy the row into line_items.csv, set extraction to text or ocr, then run
    python scripts/build_data.py --only finances

Amounts are stored in EUR thousands, like the existing rows.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FIN_DIR = ROOT / "data" / "raw" / "club_financials"
LINE_ITEMS = FIN_DIR / "line_items.csv"
DRAFTS = FIN_DIR / "line_items_auto_drafts.csv"

NUM = r"\(?-?\d{1,3}(?:\.\d{3})+(?:,\d+)?\)?|\(?-?\d+,\d+\)?|\(?-?\d{1,3}(?:,\d{3})+(?:\.\d+)?\)?"

PATTERNS = {
    "revenue": [r"importe neto de la cifra de negocios", r"xifra de negocis"],
    "wages": [r"gastos de personal", r"despeses de personal"],
    "d_and_a": [r"amortizaci[oó]n del inmovilizado", r"amortitzaci[oó] de l.immobilitzat"],
    "operating_profit": [r"resultado de explotaci[oó]n", r"resultat d.explotaci[oó]"],
    "finance_costs": [r"gastos financieros", r"despeses financeres"],
    "net_profit": [r"resultado del ejercicio", r"resultat de l.exercici"],
    "total_assets": [r"total activo", r"total actiu"],
    "non_current_liabilities": [r"total pasivo no corriente"],
    "current_liabilities": [r"total pasivo corriente"],
    "competitions_rev": [r"ingresos por competici[oó]n(es)?\b", r"ingresos deportivos", r"amistosos y competiciones"],
    "members_rev": [r"ingresos por abonados y socios", r"abonados y socios", r"socios y abonados", r"socios y estadios?\b"],
    "tickets_rev": [r"taquillajes?\b"],
    "tv_rev": [r"ingresos por retransmisi[oó]n", r"derechos de retransmisi[oó]n", r"retransmisiones"],
    "commercial_rev": [r"comercializaci[oó]n y publicidad", r"ingresos de comercializaci[oó]n", r"marketing"],
    "advertising_rev": [r"ingresos (de |por )?publicidad"],
}
EXPENSE_KEYS = {"wages", "d_and_a", "finance_costs"}


def pdf_text(pdf: Path) -> tuple[str, str]:
    txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
    if len(txt.strip()) > 2000:
        return txt, "text"
    if shutil.which("tesseract") and shutil.which("pdftoppm"):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["pdftoppm", "-r", "200", "-png", str(pdf), f"{tmp}/p"], check=True)
            lang = "spa" if "spa" in subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True).stdout else "eng"
            pages = [subprocess.run(["tesseract", str(img), "-", "-l", lang], capture_output=True, text=True).stdout
                     for img in sorted(Path(tmp).glob("p*.png"))]
        return "\n".join(pages), "ocr"
    return txt, "none"


def to_number(tok: str) -> float:
    neg = tok.startswith("(") or tok.startswith("-")
    t = tok.strip("()-")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", "") if (len(t.split(",")[-1]) == 3) else t.replace(",", ".")
    elif "." in t:
        t = t.replace(".", "")
    return -float(t) if neg else float(t)


def numbers(line: str) -> list[float]:
    out = []
    for m in re.finditer(NUM, line):
        tok = m.group(0)
        if re.fullmatch(r"\d{1,2}\.\d", tok):  # note reference such as 13.1
            continue
        out.append(to_number(tok))
    return out


def label_of(line: str) -> str:
    low = line.lower().strip()
    return re.sub(r"^[\divxlc]+[\.\)]?\s*|^[a-z][\.\)]\s*", "", low)


def find(lines: list[str], pats: list[str], start: int = 0) -> list[float] | None:
    for pat in pats:
        for i in range(start, len(lines)):
            if re.match(pat, label_of(lines[i])):
                nums = numbers(lines[i])
                if not nums and i + 1 < len(lines):
                    nums = numbers(lines[i + 1])
                if nums:
                    return nums
    return None


def extract(text: str) -> dict:
    lines = [l for l in text.splitlines() if l.strip()]
    start = next((i for i, l in enumerate(lines) if re.search(r"p[eé]rdidas y ganancias|p[eè]rdues i guanys", l, re.I)
                  and not re.search(r"\.{4,}", l)), 0)
    found = {}
    for key, pats in PATTERNS.items():
        hit = find(lines, pats, 0 if key in ("total_assets", "non_current_liabilities", "current_liabilities") else start)
        if hit:
            found[key] = hit
    for name, pat in [("borrowings_lt", r"deudas a largo plazo"), ("borrowings_st", r"deudas a corto plazo")]:
        cands = [numbers(l) for l in lines if re.match(pat, label_of(l)) and numbers(l)]
        if cands:  # the balance-sheet total line usually carries the largest amounts
            found[name] = max(cands, key=lambda n: abs(n[0]))
    return found


def unit_divisor(text: str, found: dict) -> float:
    """Return 1 if the accounts are in EUR thousands, 1000 if in EUR."""
    low = text.lower()
    for l in low.splitlines():
        if re.search(r"balance|p[eé]rdidas y ganancias|bilan", l) and re.search(r"miles de euros|milers d.euros", l):
            return 1.0
    miles = len(re.findall(r"miles de euros|milers d.euros", low))
    cents = len(re.findall(r"\d\.\d{3},\d{2}\b", text))
    vals = [abs(x) for v in found.values() for x in v[:2]]
    if cents > 20:
        return 1000.0
    if miles >= 2:
        return 1.0
    return 1000.0 if vals and max(vals) >= 1_000_000 else 1.0


def draft_rows(found: dict, div: float, club: str, season: str, division: str, source: str, method: str,
               prior: bool) -> list[dict]:
    def col(key, k):
        v = found.get(key)
        return v[k] if v and len(v) > k else None

    seasons = [(season, 0)]
    if prior:
        y = int(season[:4]) - 1
        seasons.append((f"{y}-{str(y + 1)[-2:]}", 1))
    cols = pd.read_csv(LINE_ITEMS, nrows=0).columns
    rows = []
    for s, k in seasons:
        r = {c: None for c in cols}
        for key in ["revenue", "wages", "d_and_a", "operating_profit", "finance_costs", "net_profit", "total_assets",
                    "non_current_liabilities", "current_liabilities", "tv_rev", "competitions_rev",
                    "borrowings_lt", "borrowings_st"]:
            v = col(key, k)
            r[key] = None if v is None else round(abs(v) / div if key in EXPENSE_KEYS else v / div, 1)
        members, tickets = col("members_rev", k), col("tickets_rev", k)
        if members is not None:
            r["matchday_rev"] = round((members + (tickets or 0)) / div, 1)
        comm, adv = col("commercial_rev", k), col("advertising_rev", k)
        if comm is not None:
            r["commercial_rev"] = round((comm + (adv or 0)) / div, 1)
        r.update({"club": club, "season": s, "division": division if k == 0 else None, "source_file": source,
                  "extraction": "auto_check",
                  "notes": f"DRAFT from scripts/extract_accounts.py ({method}); verify every figure against the PDF, "
                           "split matchday/competitions by hand if needed, then set extraction to text or ocr"})
        rows.append(r)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--club", required=True, help="club name as used in line_items.csv")
    ap.add_argument("--season", required=True, help="e.g. 2025-26")
    ap.add_argument("--division", default="Primera")
    ap.add_argument("--prior", action="store_true", help="also draft the prior-year column")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    text, method = pdf_text(a.pdf)
    if method == "none" or len(text.strip()) < 500:
        sys.exit("No text layer and no OCR available (install tesseract-ocr and tesseract-ocr-spa), "
                 "or enter the figures by hand in line_items.csv.")
    found = extract(text)
    div = unit_divisor(text, found)
    print(f"text source: {method}; units detected: {'EUR thousands' if div == 1 else 'EUR'}")
    for k, v in found.items():
        print(f"  found {k}: {v[:2]}")
    rows = draft_rows(found, div, a.club, a.season, a.division, a.pdf.name, method, a.prior)
    draft = pd.DataFrame(rows)
    print(draft.drop(columns=["notes"]).T.to_string())
    if a.dry_run:
        return
    old = pd.read_csv(DRAFTS) if DRAFTS.exists() else pd.read_csv(LINE_ITEMS, nrows=0)
    for r in rows:
        old = old[~((old.club == r["club"]) & (old.season == r["season"]))]
    pd.concat([old, draft], ignore_index=True).to_csv(DRAFTS, index=False)
    print(f"draft written to {DRAFTS} (line_items.csv not touched). Check every figure against the PDF, copy the "
          "verified row into line_items.csv, set extraction to text or ocr, then run: "
          "python scripts/build_data.py --only finances")


if __name__ == "__main__":
    main()
