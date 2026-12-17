"""Umzug von PostgreSQL/TimescaleDB nach SQLite (seit 3.6).

Bis 3.5 lagen alle Daten in einem eigenen Datenbank-Container
(``timescale/timescaledb``). Seit 3.6 nutzt MinePower eine eingebaute
SQLite-Datei im Datenverzeichnis. Steht in der Umgebung noch die alte
``DATABASE_URL`` (postgresql://…), gilt sie als Umzugsquelle:

1. **Beim Start, vor allem anderen:** Ist die SQLite-Datei leer, werden
   Konten, Zugangsschlüssel, Geräte, Einstellungen, Fahrzeuge, Zeitpläne,
   Ladevorgänge und Ereignisse übernommen – mit ihren IDs, damit alle
   Verweise stimmen. Das dauert Sekunden.
2. **Im Hintergrund:** Stundenwerte und Rohmesswerte (das können Millionen
   Zeilen sein), neueste zuerst, in Paketen. Die Anlage regelt währenddessen
   schon. Bricht der Umzug ab (Neustart), setzt er beim nächsten Start dort
   fort, wo er war – Doppelte verhindert der Primärschlüssel.

Der Fortschritt steht in der Einstellung ``legacy_import``. Die alte
Datenbank wird nur gelesen, nie verändert – wer zurück will, startet ein
älteres Image mit unverändertem Compose.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, text

from ..db import LEGACY_URL, async_session, engine, make_engine
from ..models import (
    ApiToken,
    ChargeSession,
    Device,
    Event,
    HourlyValue,
    Measurement,
    Schedule,
    Setting,
    User,
    Vehicle,
)

log = logging.getLogger(__name__)

STATE_KEY = "legacy_import"
#: Tabellen in Abhängigkeitsreihenfolge (Fremdschlüssel)
CONFIG_MODELS = (User, ApiToken, Device, Setting, Vehicle, Schedule, ChargeSession, Event)
#: Zeilen je Paket beim Kopieren der Messwerte
CHUNK_ROWS = 5000
#: Zeitfenster je Abfrage beim Kopieren der Rohmesswerte
WINDOW = timedelta(hours=6)
#: Warten auf die alte Datenbank beim Start (Versuche × Abstand)
CONNECT_ATTEMPTS = 24
CONNECT_DELAY_S = 5.0

_task: asyncio.Task | None = None
_progress: dict[str, Any] = {}


def configured() -> bool:
    return bool(LEGACY_URL)


def progress() -> dict[str, Any]:
    return dict(_progress)


async def _state() -> dict:
    async with async_session() as session:
        row = await session.get(Setting, STATE_KEY)
        return dict(row.value) if row and isinstance(row.value, dict) else {}


async def _save_state(value: dict) -> None:
    async with async_session() as session:
        row = await session.get(Setting, STATE_KEY)
        if row is None:
            session.add(Setting(key=STATE_KEY, value=value))
        else:
            row.value = value
        await session.commit()


async def _target_empty() -> bool:
    async with async_session() as session:
        users = await session.scalar(select(func.count(User.id)))
        devices = await session.scalar(select(func.count(Device.id)))
    return not users and not devices


def _row_dict(model, row) -> dict:
    return {c.key: getattr(row, c.key) for c in model.__mapper__.column_attrs}


async def _copy_table(src_session, model) -> int:
    """Alle Zeilen einer Konfigurationstabelle übernehmen, IDs inklusive.
    Spalten, die die alte Datenbank noch nicht kennt, bekommen ihre Vorgabe."""
    table = model.__table__
    try:
        src_cols = {r[0] for r in (await src_session.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
            {"t": table.name})).all()}
    except Exception:  # noqa: BLE001
        src_cols = set()
    cols = [c for c in table.columns if not src_cols or c.name in src_cols]
    if not cols:
        return 0
    result = await src_session.execute(select(*cols))
    rows = [dict(r._mapping) for r in result.all()]
    if not rows:
        return 0
    async with async_session() as session:
        for i in range(0, len(rows), 500):
            await session.execute(table.insert(), rows[i:i + 500])
        await session.commit()
    return len(rows)


async def import_config() -> bool:
    """Schritt 1: Konfiguration und kleine Tabellen. True, wenn übernommen."""
    if not LEGACY_URL:
        return False
    state = await _state()
    if state.get("config_done"):
        return False
    if not await _target_empty():
        # Die neue Datenbank hat schon Daten (z. B. aus einer Sicherung) –
        # nichts überschreiben.
        await _save_state({**state, "config_done": True, "skipped": "Ziel nicht leer"})
        return False
    src = make_engine(LEGACY_URL)
    try:
        # Nach einem Stromausfall starten beide Container gleichzeitig, und
        # PostgreSQL braucht einen Moment – also eine Weile warten.
        for attempt in range(1, CONNECT_ATTEMPTS + 1):
            try:
                async with src.connect() as conn:
                    await conn.execute(text("SELECT 1"))
                break
            except Exception as exc:  # noqa: BLE001
                if attempt == CONNECT_ATTEMPTS:
                    log.warning("Alte PostgreSQL-Datenbank nicht erreichbar (%s) – kein Umzug. Läuft der "
                                "db-Container noch? Nach dem Umzug kann er entfernt werden.",
                                str(exc).splitlines()[0][:160])
                    return False
                await asyncio.sleep(CONNECT_DELAY_S)
        counts: dict[str, int] = {}
        from sqlalchemy.ext.asyncio import AsyncSession

        async with AsyncSession(src) as src_session:
            for model in CONFIG_MODELS:
                try:
                    counts[model.__tablename__] = await _copy_table(src_session, model)
                except Exception as exc:  # noqa: BLE001
                    await src_session.rollback()
                    log.error("Umzug: Tabelle %s nicht übernommen: %s", model.__tablename__,
                              str(exc).splitlines()[0][:200])
                    counts[model.__tablename__] = -1
        # Die eigene Kennung der Datenbank-Sicherung nicht mitnehmen
        log.warning("Umzug von PostgreSQL nach SQLite: %s",
                    ", ".join(f"{k} {v}" for k, v in counts.items()))
        await _save_state({"config_done": True, "counts": counts,
                           "started_at": datetime.now(timezone.utc).isoformat()})
        return True
    finally:
        await src.dispose()


async def _copy_hourly(src_session) -> int:
    """Stundenwerte aus dem TimescaleDB-Aggregat übernehmen (reichen weiter
    zurück als die Rohdaten)."""
    try:
        result = await src_session.stream(text(
            "SELECT bucket, source, field, avg_value, min_value, max_value, avg_pos, avg_neg, "
            "samples, first_time, last_time FROM measurements_hourly ORDER BY bucket"))
    except Exception:  # noqa: BLE001 – ohne TimescaleDB gibt es kein Aggregat
        await src_session.rollback()
        return 0
    table = HourlyValue.__table__
    batch: list[dict] = []
    count = 0
    async for r in result:
        batch.append(dict(r._mapping))
        if len(batch) >= CHUNK_ROWS:
            count += await _insert_ignore(table, batch)
            batch = []
            _progress["hourly_rows"] = count
            await asyncio.sleep(0)
    if batch:
        count += await _insert_ignore(table, batch)
    _progress["hourly_rows"] = count
    return count


async def _insert_ignore(table, rows: list[dict]) -> int:
    if engine.dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    async with async_session() as session:
        await session.execute(insert(table).on_conflict_do_nothing(), rows)
        await session.commit()
    return len(rows)


async def _copy_measurements(src_session, state: dict) -> int:
    """Rohmesswerte rückwärts in Zeitfenstern, neueste zuerst. Merkt sich
    nach jedem Fenster, wie weit er ist."""
    oldest = await src_session.scalar(text("SELECT min(time) FROM measurements"))
    newest = await src_session.scalar(text("SELECT max(time) FROM measurements"))
    if oldest is None or newest is None:
        return 0
    cursor = datetime.fromisoformat(state["raw_cursor"]) if state.get("raw_cursor") else newest + timedelta(seconds=1)
    total = int(state.get("raw_rows") or 0)
    table = Measurement.__table__
    while cursor > oldest:
        start = cursor - WINDOW
        rows = [dict(r._mapping) for r in (await src_session.execute(text(
            "SELECT time, source, field, value FROM measurements WHERE time >= :a AND time < :b"),
            {"a": start, "b": cursor})).all()]
        for i in range(0, len(rows), CHUNK_ROWS):
            await _insert_ignore(table, rows[i:i + CHUNK_ROWS])
        total += len(rows)
        cursor = start
        state = {**state, "raw_cursor": cursor.isoformat(), "raw_rows": total}
        await _save_state(state)
        _progress.update({"raw_rows": total, "raw_cursor": cursor.isoformat(),
                          "raw_oldest": oldest.isoformat()})
        await asyncio.sleep(0)
    return total


async def import_history() -> None:
    """Schritt 2 (Hintergrund): Stundenwerte und Rohmesswerte."""
    state = await _state()
    if not LEGACY_URL or not state.get("config_done") or state.get("history_done") or state.get("skipped"):
        return
    _progress.clear()
    _progress["running"] = True
    src = make_engine(LEGACY_URL)
    try:
        from sqlalchemy.ext.asyncio import AsyncSession

        async with AsyncSession(src) as src_session:
            if not state.get("hourly_done"):
                count = await _copy_hourly(src_session)
                state = {**state, "hourly_done": True, "hourly_rows": count}
                await _save_state(state)
                log.info("Umzug: %d Stundenwerte übernommen", count)
            total = await _copy_measurements(src_session, state)
        from . import hourly

        await hourly.rebuild()
        state = {**(await _state()), "history_done": True,
                 "finished_at": datetime.now(timezone.utc).isoformat()}
        await _save_state(state)
        log.warning("Umzug nach SQLite abgeschlossen (%d Rohmesswerte). Der alte db-Container wird "
                    "nicht mehr gebraucht und kann aus dem Compose entfernt werden.", total)
    except Exception as exc:  # noqa: BLE001 – nächster Start setzt fort
        log.error("Umzug des Verlaufs unterbrochen (%s) – wird beim nächsten Start fortgesetzt",
                  str(exc).splitlines()[0][:200])
    finally:
        _progress["running"] = False
        await src.dispose()


def start_background() -> None:
    global _task
    if LEGACY_URL and (_task is None or _task.done()):
        _task = asyncio.create_task(import_history(), name="legacy-import")


async def stop() -> None:
    if _task and not _task.done():
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass


async def status() -> dict[str, Any]:
    state = await _state()
    return {"configured": configured(), **{k: v for k, v in state.items() if k != "counts"},
            "counts": state.get("counts"), "progress": progress()}
