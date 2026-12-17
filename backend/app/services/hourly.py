"""Stundenwerte und Aufbewahrung der Rohdaten (seit 3.6).

Bis 3.5 übernahm TimescaleDB beides: ein fortlaufendes Aggregat
``measurements_hourly`` und eine Löschregel für alte Rohwerte. Ohne
TimescaleDB (SQLite, reines PostgreSQL) macht MinePower das selbst:

* :func:`refresh` rechnet die Stunden ab der zuletzt berechneten neu und
  schreibt sie per ``ON CONFLICT … DO UPDATE`` in ``hourly_values`` – die
  laufende Stunde wird bei jedem Durchgang aktualisiert, bis sie voll ist.
* :func:`prune_raw` löscht Rohwerte, die älter als ``RAW_RETENTION_DAYS``
  sind – erst nachdem ihre Stunden berechnet sind, damit nichts verloren
  geht. Stundenwerte bleiben unbegrenzt (wenige MB pro Jahr).

Beides läuft im Hintergrund (:class:`HourlyService`), nie im Regelkreis.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from ..config import get_settings
from ..db import async_session, engine, parse_ts

log = logging.getLogger(__name__)

#: Abstand der Durchgänge
REFRESH_EVERY_S = 15 * 60
#: Größe eines Abschnitts beim Nachrechnen (Tage): kurze Transaktionen,
#: damit der Messwert-Writer nicht lange wartet.
CHUNK = timedelta(days=1)


def _hour_expr(col: str) -> str:
    if engine.dialect.name == "sqlite":
        return f"strftime('%Y-%m-%d %H:00:00.000000', {col})"
    return f"date_trunc('hour', {col})"


def _upsert_sql() -> str:
    hour = _hour_expr("time")
    return f"""
        INSERT INTO hourly_values (bucket, source, field, avg_value, min_value, max_value,
                                   avg_pos, avg_neg, samples, first_time, last_time)
        SELECT {hour} AS b, source, field, avg(value), min(value), max(value),
               avg(greatest(value, 0)), avg(least(value, 0)), count(*), min(time), max(time)
        FROM measurements
        WHERE time >= :start AND time < :end
        GROUP BY b, source, field
        ON CONFLICT (bucket, source, field) DO UPDATE SET
            avg_value = excluded.avg_value, min_value = excluded.min_value,
            max_value = excluded.max_value, avg_pos = excluded.avg_pos, avg_neg = excluded.avg_neg,
            samples = excluded.samples, first_time = excluded.first_time, last_time = excluded.last_time
    """


def _floor_hour(value: datetime) -> datetime:
    return value.replace(minute=0, second=0, microsecond=0)


async def _start_point() -> datetime | None:
    async with async_session() as session:
        last = parse_ts(await session.scalar(text("SELECT max(bucket) FROM hourly_values")))
        if last is not None:
            return last
        return parse_ts(await session.scalar(text("SELECT min(time) FROM measurements")))


async def refresh(since: datetime | None = None, until: datetime | None = None) -> int:
    """Stunden ab ``since`` (Vorgabe: letzte berechnete Stunde) neu rechnen.
    Gibt die Zahl der bearbeiteten Abschnitte zurück."""
    start = since or await _start_point()
    if start is None:
        return 0
    start = _floor_hour(start.astimezone(timezone.utc))
    end = until or (datetime.now(timezone.utc) + timedelta(hours=1))
    sql = text(_upsert_sql())
    chunks = 0
    while start < end:
        stop = min(start + CHUNK, end)
        async with async_session() as session:
            await session.execute(sql, {"start": start, "end": stop})
            await session.commit()
        start = stop
        chunks += 1
        await asyncio.sleep(0)  # Regelkreis und Writer dazwischenlassen
    return chunks


async def prune_raw(days: int | None = None) -> int:
    """Rohwerte vor der Aufbewahrungsgrenze löschen. Gibt die Zeilenzahl zurück."""
    days = max(7, int(days if days is not None else get_settings().raw_retention_days))
    cutoff = _floor_hour(datetime.now(timezone.utc) - timedelta(days=days))
    async with async_session() as session:
        oldest = parse_ts(await session.scalar(text("SELECT min(time) FROM measurements")))
    if oldest is None or oldest >= cutoff:
        return 0
    # Erst die Stunden sichern, dann löschen
    await refresh(since=oldest, until=cutoff)
    removed = 0
    start = oldest
    while start < cutoff:
        stop = min(start + CHUNK, cutoff)
        async with async_session() as session:
            res = await session.execute(text("DELETE FROM measurements WHERE time < :stop"), {"stop": stop})
            await session.commit()
            removed += max(0, res.rowcount or 0)
        start = stop
        await asyncio.sleep(0)
    if removed:
        log.info("Rohwerte älter als %d Tage entfernt: %d Zeilen (Stundenwerte bleiben)", days, removed)
    return removed


async def rebuild() -> int:
    """Alle Stunden aus den vorhandenen Rohdaten neu berechnen (nach einem
    Umzug oder dem Einspielen einer Datensicherung)."""
    async with async_session() as session:
        oldest = parse_ts(await session.scalar(text("SELECT min(time) FROM measurements")))
    if oldest is None:
        return 0
    return await refresh(since=oldest)


class HourlyService:
    """Hintergrund-Task: Stunden nachrechnen, einmal täglich Rohdaten kürzen.
    Läuft nur, wenn keine TimescaleDB das übernimmt."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._last_prune: datetime | None = None

    def start(self) -> None:
        from .. import startup

        if startup.TIMESCALE:
            return
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="hourly-values")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        await asyncio.sleep(30)
        while True:
            try:
                await refresh()
                now = datetime.now(timezone.utc)
                if self._last_prune is None or now - self._last_prune >= timedelta(hours=24):
                    await prune_raw()
                    self._last_prune = now
            except Exception as exc:  # noqa: BLE001 – nächster Durchgang versucht es erneut
                log.warning("Stundenwerte nicht berechnet: %s", str(exc).splitlines()[0][:200])
            await asyncio.sleep(REFRESH_EVERY_S)
