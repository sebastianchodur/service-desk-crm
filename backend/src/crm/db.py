"""Engine and session factory. The database is one SQLite file."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.orm import Session, sessionmaker

from crm.models import Base

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "crm.sqlite"


def make_engine(url: str | None = None) -> Engine:
    if url is None:
        path = Path(os.environ.get("CRM_DB", DEFAULT_PATH))
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{path}"
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _record):  # type: ignore[no-untyped-def]
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    return engine


class Database:
    def __init__(self, url: str | None = None) -> None:
        self.engine = make_engine(url)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def create_all(self) -> None:
        Base.metadata.create_all(self.engine)

    def drop_all(self) -> None:
        Base.metadata.drop_all(self.engine)

    def schema_outdated(self) -> bool:
        """True when the file has tables from an older version (a table or column is missing)."""
        insp = inspect(self.engine)
        existing = set(insp.get_table_names())
        if not existing:
            return False
        for table in Base.metadata.sorted_tables:
            if table.name not in existing:
                return True
            have = {c["name"] for c in insp.get_columns(table.name)}
            if any(col.name not in have for col in table.columns):
                return True
        return False

    def session(self) -> Iterator[Session]:
        with self.sessions() as s:
            yield s
