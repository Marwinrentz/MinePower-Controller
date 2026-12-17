"""SQL-Bausteine, die auf SQLite und PostgreSQL gleich rechnen (seit 3.6).

Verlauf und Statistik brauchen ein paar Zeitfunktionen, die beide
Datenbanken verschieden schreiben. Statt jede Abfrage doppelt zu führen,
liefern diese Funktionen den passenden Ausdruck für die aktive Datenbank.

SQLite speichert Zeitstempel als Text in UTC (``2026-12-17 15:56:13.123456``,
siehe app.db). ``julianday``/``strftime`` lesen genau dieses Format.
"""
from __future__ import annotations

from ..db import engine


def sqlite() -> bool:
    return engine.dialect.name == "sqlite"


def epoch_diff(later: str, earlier: str) -> str:
    """Abstand zweier Zeitstempel in Sekunden."""
    if sqlite():
        return f"((julianday({later}) - julianday({earlier})) * 86400.0)"
    return f"extract(epoch FROM ({later} - {earlier}))"


def trunc(unit: str, col: str) -> str:
    """Auf Stunde oder Tag abrunden (UTC)."""
    if unit not in ("hour", "day"):
        raise ValueError(unit)
    if sqlite():
        fmt = "%Y-%m-%d %H:00:00.000000" if unit == "hour" else "%Y-%m-%d 00:00:00.000000"
        return f"strftime('{fmt}', {col})"
    return f"date_trunc('{unit}', {col})"


def bucket_sqlite(col: str) -> str:
    """Zeit-Eimer beliebiger Länge (Parameter ``:bucket_s`` in Sekunden)."""
    return (f"strftime('%Y-%m-%d %H:%M:%S.000000', "
            f"(CAST(strftime('%s', {col}) AS INTEGER) / :bucket_s) * :bucket_s, 'unixepoch')")
