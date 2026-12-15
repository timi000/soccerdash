"""Small HTTP helpers shared by the scrapers (polite delays, a real User-Agent, StringIO for read_html)."""
from __future__ import annotations

import time
from io import StringIO

import pandas as pd
import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; soccer-story/1.0)"}


def get(url: str, *, retries: int = 3, sleep: float = 2.0, timeout: int = 30) -> requests.Response:
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code == 200 and r.content:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {url}")
        except requests.RequestException as e:  # network error
            last = e
        time.sleep(sleep * (attempt + 1))
    raise RuntimeError(f"Could not download {url}: {last}")


def read_html(url_or_html: str, **kwargs) -> list[pd.DataFrame]:
    """pandas.read_html that accepts a URL or raw HTML (wrapped in StringIO, as pandas>=2.1 requires)."""
    if url_or_html.lstrip().startswith("<"):
        return pd.read_html(StringIO(url_or_html), **kwargs)
    return pd.read_html(StringIO(get(url_or_html).text), **kwargs)
