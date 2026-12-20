"""Canonical club-name matching across Soccerdash datasets.

Soccerdash combines datasets from different sources (football-data.co.uk /
engsoccerdata for matches & league tables, Transfermarkt for transfer_totals,
published annual accounts for laliga_finances, UEFA feeds for UCL, and TV rights
tables). This module maps external club names onto the canonical team names used
in matches.csv / league_tables.csv without modifying the underlying CSVs or
merging M'Gladbach/M'gladbach.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

TRANSFER_COMPETITION_TO_LEAGUE = {
    "Premier League": "Premier League",
    "LaLiga": "La Liga",
    "Serie A": "Serie A",
    "Bundesliga": "Bundesliga",
    "Ligue 1": "Ligue 1",
}

# Explicit aliases: normalized external name -> normalized canonical (matches.csv) name(s)
_EXPLICIT_ALIASES: dict[str, str | list[str]] = {
    # Premier League
    "manchester united": "man united",
    "man utd": "man united",
    "manchester city": "man city",
    "nottingham forest": "nott'm forest",
    "queens park rangers": "qpr",
    "sheffield wednesday": "sheffield weds",
    "sheffield united": "sheffield united",
    "wolverhampton wanderers": "wolves",
    "west bromwich albion": "west brom",
    "tottenham hotspur": "tottenham",
    "spurs": "tottenham",
    "brighton hove albion": "brighton",
    "newcastle united": "newcastle",
    "leeds united": "leeds",
    "leicester city": "leicester",
    "norwich city": "norwich",
    "stoke city": "stoke",
    "swansea city": "swansea",
    "cardiff city": "cardiff",
    "hull city": "hull",
    "coventry city": "coventry",
    "birmingham city": "birmingham",
    "bradford city": "bradford",
    "derby county": "derby",
    "bolton wanderers": "bolton",
    "blackburn rovers": "blackburn",
    "charlton athletic": "charlton",
    "wigan athletic": "wigan",
    "oldham athletic": "oldham",
    "ipswich town": "ipswich",
    "luton town": "luton",
    "huddersfield town": "huddersfield",
    "swindon town": "swindon",
    "west ham united": "west ham",
    # La Liga
    "atletico madrid": "atletico madrid",
    "atletico de madrid": "atletico madrid",
    "ath madrid": "atletico madrid",
    "atleti": "atletico madrid",
    "athletic bilbao": "athletic club",
    "ath bilbao": "athletic club",
    "espanyol barcelona": "espanyol",
    "rcd espanyol": "espanyol",
    "rcd espanyol barcelona": "espanyol",
    "deportivo de la coruna": "deportivo la coruna",
    "deportivo la coruna": "deportivo la coruna",
    "deportivo": "deportivo la coruna",
    "celta de vigo": "celta vigo",
    "rc celta": "celta vigo",
    "celta": "celta vigo",
    "real betis balompie": "real betis",
    "betis": "real betis",
    "real sociedad": "real sociedad",
    "sociedad": "real sociedad",
    "real valladolid": ["real valladolid", "valladolid"],
    "real zaragoza": ["zaragoza", "real zaragoza"],
    "real murcia": "murcia",
    "real oviedo": ["real oviedo", "oviedo"],
    "real sporting": "sporting gijon",
    "sporting de gijon": "sporting gijon",
    "sp gijon": "sporting gijon",
    "racing santander": "racing santander",
    "santander": "racing santander",
    "gimnastic de tarragona": "gimnastic",
    "gimnastic": "gimnastic",
    "alaves": "alaves",
    "deportivo alaves": "alaves",
    "cd alaves": "alaves",
    "rayo vallecano": "rayo vallecano",
    "vallecano": "rayo vallecano",
    "las palmas": "las palmas",
    "ud las palmas": "las palmas",
    "recreativo huelva": "recreativo",
    "recreativo": "recreativo",
    "xerez cd": "xerez",
    "cd leganes": "leganes",
    "sd huesca": "huesca",
    "sd eibar": "eibar",
    "cp merida": "merida",
    "cd logrones": "logrones",
    "cd numancia": "numancia",
    "cd tenerife": "tenerife",
    "cf extremadura": "extremadura",
    "ca osasuna": "osasuna",
    "rcd mallorca": "mallorca",
    "levante ud": "levante",
    "granada cf": "granada",
    "hercules cf": "hercules",
    "cadiz cf": "cadiz",
    "cordoba cf": "cordoba",
    "elche cf": "elche",
    "getafe cf": "getafe",
    "malaga cf": "malaga",
    "sevilla fc": "sevilla",
    "valencia cf": "valencia",
    "villarreal cf": "villarreal",
    "fc barcelona": "barcelona",
    "ud almeria": "almeria",
    "ud salamanca": "salamanca",
    "girona fc": "girona",
    "albacete balompie": "albacete",
    "sd compostela": "compostela",
    "ue lleida": ["lerida", "lleida"],
    "real burgos": "real burgos",
    # Bundesliga
    "bayern munchen": "bayern munich",
    "fc bayern munchen": "bayern munich",
    "fc bayern munich": "bayern munich",
    "borussia dortmund": "dortmund",
    "b dortmund": "dortmund",
    "bayer leverkusen": "leverkusen",
    "bayer 04 leverkusen": "leverkusen",
    "eintracht frankfurt": "ein frankfurt",
    "bor monchengladbach": "m'gladbach",
    "borussia monchengladbach": "m'gladbach",
    "monchengladbach": "m'gladbach",
    "fc schalke 04": "schalke 04",
    "schalke": "schalke 04",
    "vfb stuttgart": "stuttgart",
    "werder bremen": "werder bremen",
    "sv werder bremen": "werder bremen",
    "vfl wolfsburg": "wolfsburg",
    "hamburger sv": "hamburg",
    "hertha bsc": "hertha",
    "hertha berlin": "hertha",
    "1 fc koln": "fc koln",
    "fc koln": "fc koln",
    "cologne": "fc koln",
    "1 fsv mainz 05": "mainz",
    "fsv mainz 05": "mainz",
    "1899 hoffenheim": "hoffenheim",
    "tsg 1899 hoffenheim": "hoffenheim",
    "tsg hoffenheim": "hoffenheim",
    "sc freiburg": "freiburg",
    "fc augsburg": "augsburg",
    "hannover 96": "hannover",
    "1 fc nurnberg": "nurnberg",
    "1 fc kaiserslautern": "kaiserslautern",
    "1 fc union berlin": "union berlin",
    "1 fc heidenheim": "heidenheim",
    "1 fc heidenheim 1846": "heidenheim",
    "vfl bochum": "bochum",
    "arminia bielefeld": "bielefeld",
    "alemannia aachen": "aachen",
    "dynamo dresden": "dresden",
    "energie cottbus": "cottbus",
    "eintracht braunschweig": "braunschweig",
    "hansa rostock": "hansa rostock",
    "fc hansa rostock": "hansa rostock",
    "msv duisburg": "duisburg",
    "fortuna dusseldorf": ["fortuna dusseldorf", "dusseldorf"],
    "spvgg greuther furth": "greuther furth",
    "greuther furth": "greuther furth",
    "sc paderborn 07": "paderborn",
    "sv darmstadt 98": "darmstadt",
    "sv elversberg": "elversberg",
    "fc ingolstadt 04": "ingolstadt",
    "fc st pauli": "st pauli",
    "st pauli": "st pauli",
    "tsv 1860 munich": "munich 1860",
    "1860 munich": "munich 1860",
    "tsv 1860 munchen": "munich 1860",
    "karlsruher sc": "karlsruhe",
    "ssv ulm 1846": "ulm",
    "spvgg unterhaching": "unterhaching",
    "bayer 05 uerdingen": "uerdingen",
    "kfc uerdingen 05": "uerdingen",
    "sg wattenscheid 09": "wattenscheid",
    "vfb leipzig": "leipzig",
    "rb leipzig": "rb leipzig",
    "rasenballsport leipzig": "rb leipzig",
    "holstein kiel": "holstein kiel",
    "1 fc saarbrucken": "1 fc saarbrucken",
    # Serie A
    "ac milan": "milan",
    "inter milan": "inter",
    "fc internazionale": "inter",
    "internazionale": "inter",
    "as roma": "roma",
    "ss lazio": "lazio",
    "lazio roma": "lazio",
    "ssc napoli": "napoli",
    "juventus fc": "juventus",
    "acf fiorentina": "fiorentina",
    "atalanta bc": "atalanta",
    "torino fc": "torino",
    "udinese calcio": "udinese",
    "uc sampdoria": "sampdoria",
    "genoa cfc": "genoa",
    "parma calcio 1913": "parma",
    "parma fc": "parma",
    "ac parma": "parma",
    "hellas verona": "verona",
    "chievo verona": "chievo",
    "us sassuolo": "sassuolo",
    "us lecce": "lecce",
    "us salernitana 1919": "salernitana",
    "salernitana sport": "salernitana",
    "us cremonese": "cremonese",
    "spezia calcio": "spezia",
    "benevento calcio": "benevento",
    "spal": "spal",
    "spal 2013": "spal",
    "spal 1907 ferrara": "spal",
    "us palermo": "palermo",
    "us foggia": ["us foggia", "foggia"],
    "delfino pescara 1936": "pescara",
    "pescara calcio": "pescara",
    "novara calcio": "novara",
    "reggina 1914": "reggina",
    "reggina calcio": "reggina",
    "modena fc": "modena",
    "piacenza calcio": "piacenza",
    "vicenza calcio": "vicenza",
    "treviso fbc": "treviso",
    "as bari": "bari",
    "as livorno": "livorno",
    "ac cesena": "cesena",
    "ac monza": "monza",
    "ac perugia": "perugia",
    "ac reggiana": "reggiana",
    "ac siena": "siena",
    "ac venezia": "venezia",
    "venezia fc": "venezia",
    "ancona calcio": "ancona",
    "ascoli calcio": "ascoli",
    "bologna fc": "bologna",
    "bologna fc 1909": "bologna",
    "brescia calcio": "brescia",
    "cagliari calcio": "cagliari",
    "calcio catania": "catania",
    "calcio padova": "padova",
    "carpi fc": "carpi",
    "como calcio": "como",
    "como 1907": "como",
    "empoli fc": "empoli",
    "fc crotone": "crotone",
    "fc messina": "messina",
    "frosinone calcio": "frosinone",
    "pisa sc": "pisa",
    "ac pisa": "pisa",
    "pisa sporting club": "pisa",
    # Ligue 1
    "paris saint germain": "paris sg",
    "paris": "paris sg",
    "psg": "paris sg",
    "olympique marseille": "marseille",
    "olympique de marseille": "marseille",
    "olympique lyon": "lyon",
    "olympique lyonnais": "lyon",
    "as monaco": "monaco",
    "losc lille": "lille",
    "lille osc": "lille",
    "ogc nice": "nice",
    "stade rennais": "rennes",
    "stade rennais fc": "rennes",
    "stade rennes": "rennes",
    "rc lens": "lens",
    "rc strasbourg": "strasbourg",
    "rc strasbourg alsace": "strasbourg",
    "stade reims": "reims",
    "stade de reims": "reims",
    "stade brestois 29": "brest",
    "stade brestois": "brest",
    "stade brest": "brest",
    "montpellier hsc": "montpellier",
    "toulouse fc": "toulouse",
    "fc nantes": "nantes",
    "fc lorient": "lorient",
    "fc metz": "metz",
    "fc sochaux": "sochaux",
    "fc sochaux montbeliard": "sochaux",
    "as saint etienne": "st etienne",
    "saint etienne": "st etienne",
    "girondins bordeaux": "bordeaux",
    "fc girondins bordeaux": "bordeaux",
    "aj auxerre": "auxerre",
    "angers sco": "angers",
    "amiens sc": "amiens",
    "ac ajaccio": "ajaccio",
    "gfc ajaccio": "ajaccio gfco",
    "ac arles avignon": "arles",
    "as cannes": "cannes",
    "as nancy": "nancy",
    "as nancy lorraine": "nancy",
    "cs sedan": "sedan",
    "clermont foot 63": "clermont",
    "clermont foot": "clermont",
    "dijon fco": "dijon",
    "ea guingamp": "guingamp",
    "estac troyes": "troyes",
    "fc gueugnon": "gueugnon",
    "fc istres": "istres",
    "fc martigues": "martigues",
    "grenoble foot 38": "grenoble",
    "lb chateauroux": "chateauroux",
    "le havre ac": "le havre",
    "le mans fc": "le mans",
    "le mans uc 72": "le mans",
    "nimes olympique": "nimes",
    "sc bastia": "bastia",
    "sm caen": "caen",
    "us boulogne": "boulogne",
    "valenciennes fc": "valenciennes",
    "us valenciennes anzin": ["us valenciennes anzin", "valenciennes"],
    "evian thonon gaillard": "evian thonon gaillard",
    "evian tg": "evian thonon gaillard",
    "paris fc": "paris fc",
    "sc toulon": ["sporting toulon var", "toulon"],
}

_STRIP_TOKENS = {
    "fc", "cf", "sc", "ac", "as", "cd", "ud", "rcd", "sd", "ca", "afc", "acf",
    "ssc", "ss", "us", "uc", "sv", "vfb", "vfl", "tsg", "fsv", "bsc", "ogc",
    "rc", "sm", "aj", "ea", "lb", "cs", "calcio", "foot", "club", "deportivo",
    "balompie", "real", "olympique", "stade", "sporting", "1", "04", "05", "07",
    "09", "1846", "1860", "1899", "1907", "1909", "1913", "1914", "1919", "1936",
    "29", "38", "63", "96", "98",
}


def normalize_name(name: str) -> str:
    """Lowercase, strip accents and punctuation, collapse spaces."""
    if not isinstance(name, str):
        return ""
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace("&", " ").replace("-", " ").replace(".", " ")
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _core_tokens(norm: str) -> str:
    toks = [t for t in norm.split() if t not in _STRIP_TOKENS]
    return " ".join(toks) if toks else norm


def build_team_matcher(canonical_teams: Iterable[str]):
    """Return a function mapping an external club name -> canonical name (or None)."""
    teams = list(dict.fromkeys(canonical_teams))
    exact_map: dict[str, str] = {t: t for t in teams}
    norm_map: dict[str, str] = {}
    core_map: dict[str, str] = {}
    for t in teams:
        n = normalize_name(t)
        norm_map.setdefault(n, t)
        c = _core_tokens(n)
        if c:
            core_map.setdefault(c, t)

    def match(external: str) -> str | None:
        if not isinstance(external, str) or not external.strip():
            return None
        if external in exact_map:
            return exact_map[external]
        n = normalize_name(external)
        if n in norm_map:
            return norm_map[n]
        aliased = _EXPLICIT_ALIASES.get(n)
        if aliased:
            candidates = [aliased] if isinstance(aliased, str) else aliased
            for cand in candidates:
                if cand in norm_map:
                    return norm_map[cand]
                c_alias = _core_tokens(cand)
                if c_alias in core_map:
                    return core_map[c_alias]
        c = _core_tokens(n)
        if c in norm_map:
            return norm_map[c]
        if c in core_map:
            return core_map[c]
        return None

    return match
