"""Async-Datenbankzugriff (SQLAlchemy 2.x).

Seit 3.6 ist die Standard-Datenbank SQLite: eine einzige Datei im
Datenverzeichnis (``/app/data/minepower.db``), kein zweiter Container, keine
Lizenzfrage (SQLite ist gemeinfrei, \"public domain\"). PostgreSQL bleibt
möglich (``KEEP_POSTGRES=true``) und dient sonst nur als Umzugsquelle, siehe
:mod:`app.services.legacy_import`.

Haltbarkeit bei SQLite – jede Verbindung bekommt beim Öffnen:

* ``journal_mode=WAL``: Schreiben hängt an ein Protokoll an, die Datenbank
  selbst wird erst beim Checkpoint geändert. Ein Absturz mitten im Schreiben
  lässt die letzte bestätigte Transaktion heil.
* ``synchronous=FULL``: Jede bestätigte Transaktion ist per ``fsync`` auf der
  Platte, bevor ``COMMIT`` zurückkehrt – auch ein Stromausfall direkt danach
  verliert sie nicht.
* ``busy_timeout``: Gleichzeitige Schreiber warten aufeinander, statt mit
  ``database is locked`` abzubrechen.
"""
from __future__ import annotations

import logging
import sqlite3
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import database_urls

log = logging.getLogger(__name__)

#: Format, in dem SQLAlchemy Zeitstempel in SQLite ablegt (UTC, ohne Zone).
#: Parameter in rohem SQL müssen genauso aussehen, sonst vergleicht SQLite
#: Texte unterschiedlicher Form.
SQLITE_TS_FORMAT = "%Y-%m-%d %H:%M:%S.%f"


class Base(DeclarativeBase):
    pass


def sqlite_ts(value: datetime) -> str:
    """Zeitstempel so, wie er in SQLite steht (UTC, ohne Zonenangabe)."""
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.strftime(SQLITE_TS_FORMAT)


def parse_ts(value) -> datetime | None:
    """Zeitstempel aus rohem SQL: PostgreSQL liefert datetime, SQLite Text."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).replace("T", " ")
    try:
        out = datetime.fromisoformat(text)
    except ValueError:
        return None
    return out if out.tzinfo else out.replace(tzinfo=timezone.utc)


# Rohes SQL mit datetime-Parametern: einheitlich wie die gespeicherten Werte.
# (Der eingebaute Adapter von Python hängt \"+00:00\" an und ist seit 3.12
# abgekündigt.)
sqlite3.register_adapter(datetime, sqlite_ts)


def _greatest(*args):
    vals = [a for a in args if a is not None]
    return max(vals) if vals else None


def _least(*args):
    vals = [a for a in args if a is not None]
    return min(vals) if vals else None


def _on_sqlite_connect(dbapi_conn, _record) -> None:
    cur = dbapi_conn.cursor()
    try:
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=FULL")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA temp_store=MEMORY")
    finally:
        cur.close()
    # GREATEST/LEAST wie in PostgreSQL, damit Abfragen auf beiden laufen
    for name, fn in (("greatest", _greatest), ("least", _least)):
        dbapi_conn.create_function(name, -1, fn, deterministic=True)


def _engine_options(url: str) -> dict:
    """Zeitlimits für PostgreSQL: Eine Datenbank, die nicht antwortet, darf
    weder den Start noch den Regelkreis auf unbestimmte Zeit anhalten.
    Ohne sie wartet asyncpg bis zu 60 s auf die Verbindung und unbegrenzt
    auf eine Antwort."""
    options: dict = {"pool_pre_ping": True}
    if url.startswith("postgresql+asyncpg"):
        options["connect_args"] = {"timeout": 10, "command_timeout": 60}
        options["pool_recycle"] = 1800
    elif url.startswith("sqlite"):
        options["connect_args"] = {"timeout": 30}
    return options


def _prepare_sqlite_dir(url: str) -> None:
    path = url.split(":///", 1)[-1]
    if path and path != ":memory:":
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.error("Datenverzeichnis für die Datenbank nicht anlegbar: %s", exc)


def make_engine(url: str):
    if url.startswith("sqlite"):
        _prepare_sqlite_dir(url)
    eng = create_async_engine(url, **_engine_options(url))
    if url.startswith("sqlite"):
        event.listen(eng.sync_engine, "connect", _on_sqlite_connect)
    return eng


_url, LEGACY_URL = database_urls()
engine = make_engine(_url)
async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def is_sqlite() -> bool:
    return engine.dialect.name == "sqlite"


def sqlite_path() -> Path | None:
    if not is_sqlite():
        return None
    path = str(engine.url.database or "")
    return Path(path) if path and path != ":memory:" else None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session
