"""Optional: push tables to Postgres. Reads the connection URL from the DATABASE_URL env var
(e.g. postgresql://user:password@localhost:5432/soccer_story). Never hard-code credentials."""
from __future__ import annotations

import os

import pandas as pd


def get_engine():
    from sqlalchemy import create_engine  # optional dependency

    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Set DATABASE_URL (see .env.example) to export to a database")
    return create_engine(url)


def to_sql(df: pd.DataFrame, table: str) -> None:
    df.to_sql(table, get_engine(), if_exists="replace", index=False)


def list_tables() -> list[str]:
    from sqlalchemy import inspect  # engine.table_names() was removed in SQLAlchemy 2.0

    return inspect(get_engine()).get_table_names()
