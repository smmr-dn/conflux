"""Database connection. Uses a local SQLite file unless DATABASE_URL is set."""

import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

_DEFAULT_URL = f"sqlite:///{Path(__file__).resolve().parent.parent / 'conflux.db'}"


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL") or _DEFAULT_URL
    for prefix in ("postgres://", "postgresql://"):  # the forms most hosts hand out
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


engine = create_engine(_database_url())


def create_tables() -> None:
    from . import models  # noqa: F401  (importing registers the tables)

    SQLModel.metadata.create_all(engine)


def get_session():
    """FastAPI gives each request its own session and closes it afterwards."""
    with Session(engine) as session:
        yield session
