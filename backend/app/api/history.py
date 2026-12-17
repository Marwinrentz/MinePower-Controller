"""Historische Zeitreihen (aggregiert) für Charts."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import sqlx
from ..db import get_db, parse_ts
from ..models import User
from ..security import get_current_user

router = APIRouter(prefix="/api/history", tags=["history"])

# range → (Zeitraum, Bucket-Größe) – Buckets als timedelta, damit asyncpg
# sie nativ als PostgreSQL-interval bindet (String + CAST schlägt fehl)
RANGES: dict[str, tuple[timedelta, timedelta]] = {
    "1h": (timedelta(hours=1), timedelta(seconds=30)),
    "6h": (timedelta(hours=6), timedelta(minutes=2)),
    "24h": (timedelta(hours=24), timedelta(minutes=5)),
    "7d": (timedelta(days=7), timedelta(minutes=30)),
    "30d": (timedelta(days=30), timedelta(hours=2)),
    "365d": (timedelta(days=365), timedelta(days=1)),
}


def _series_sql(table: str, time_col: str, value_col: str) -> str:
    """Mittel je Zeit-Eimer für eine Größe. Auf PostgreSQL ``date_bin``
    (PG14+, ohne TimescaleDB), auf SQLite über Unix-Sekunden."""
    if sqlx.sqlite():
        ts = sqlx.bucket_sqlite(time_col)
    else:
        ts = f"date_bin(:bucket, {time_col}, TIMESTAMPTZ '2020-01-01')"
    # Alias nicht "t" nennen: Row.t ist ein SQLAlchemy-Builtin und verschattet die Spalte
    return (f"SELECT {ts} AS ts, avg({value_col}) AS val FROM {table} "
            f"WHERE field = :field AND source = :source AND {time_col} >= :since "
            f"GROUP BY ts ORDER BY ts")


def _points(rows) -> list[dict]:
    out = []
    for r in rows:
        when = parse_ts(r.ts)
        if when is not None and r.val is not None:
            out.append({"time": when.isoformat(), "value": round(float(r.val), 1)})
    return out


@router.get("")
async def get_history(
    fields: str = Query("pv_power,grid_power,house_power,battery_power,battery_soc"),
    range: str = Query("24h"),
    source: str = Query("site"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    from .. import startup

    span, bucket = RANGES.get(range, RANGES["24h"])
    since = datetime.now(timezone.utc) - span
    field_list = [f.strip() for f in fields.split(",") if f.strip()][:12]
    # Lange Zeiträume aus den Stundenwerten: Die Rohdaten reichen nur
    # RAW_RETENTION_DAYS zurück, das Jahr zeigte deshalb nur ein Quartal.
    hourly = startup.HOURLY_VIEW and span >= timedelta(days=30)
    sql = text(_series_sql(startup.HOURLY_TABLE, "bucket", "avg_value") if hourly
               else _series_sql("measurements", "time", "value"))

    result: dict[str, list[dict]] = {}
    for field in field_list:
        params = {"field": field, "source": source, "since": since}
        if sqlx.sqlite():
            params["bucket_s"] = int(bucket.total_seconds())
        else:
            params["bucket"] = bucket
        rows = await db.execute(sql, params)
        result[field] = _points(rows)
    return result


#: Größter Abstand zweier Messwerte, der als durchgehende Messung zählt (s)
MAX_SAMPLE_GAP_S = 300.0

def _daily_raw_sql() -> str:
    dt = sqlx.epoch_diff("lead(time) OVER (PARTITION BY field ORDER BY time)", "time")
    return f"""
    WITH s AS (
        SELECT time, field, value, {dt} AS dt
        FROM measurements
        WHERE source = 'site' AND time >= :since AND field IN ('pv_power', 'house_power', 'grid_power')
    )
    SELECT {sqlx.trunc('day', 'time')} AS day, field,
           sum(greatest(value, 0) * least(COALESCE(dt, 0), :gap)) / 3600000.0 AS pos_kwh,
           sum(greatest(-value, 0) * least(COALESCE(dt, 0), :gap)) / 3600000.0 AS neg_kwh
    FROM s GROUP BY day, field ORDER BY day
"""


def _daily_hourly_sql(table: str) -> str:
    span = sqlx.epoch_diff("last_time", "first_time")
    return f"""
    SELECT {sqlx.trunc('day', 'bucket')} AS day, field,
           sum(avg_pos * dur) / 3600000.0 AS pos_kwh,
           sum(-avg_neg * dur) / 3600000.0 AS neg_kwh
    FROM (
        SELECT bucket, field, avg_pos, avg_neg,
               least(3600.0, CASE
                    WHEN samples > 1 THEN {span} * samples / (samples - 1)
                    -- ein einzelner Wert genau zur vollen Stunde ist ein aus der
                    -- Sicherung eingespielter Stundenwert und gilt für die ganze Stunde
                    WHEN first_time = bucket THEN 3600.0
                    ELSE 0 END) AS dur
        FROM {table}
        WHERE source = 'site' AND bucket >= :since AND field IN ('pv_power', 'house_power', 'grid_power')
    ) h
    GROUP BY day, field ORDER BY day
"""


@router.get("/energy")
async def energy_balance(
    range: str = Query("7d"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Tages-Energiebilanz (kWh) aus den Leistungs-Zeitreihen integriert.

    Jeder Messwert gilt bis zum nächsten, höchstens MAX_SAMPLE_GAP_S. Die
    frühere Rechnung (Summe mal mittlerer Abstand) lag bei Bezug und
    Einspeisung daneben: Der Abstand wurde nur aus den Werten einer Richtung
    bestimmt, zwei Stunden Bezug am Abend zählten damit wie ein ganzer Tag."""
    from .. import startup

    span, _bucket = RANGES.get(range, RANGES["7d"])
    since = datetime.now(timezone.utc) - span
    if startup.HOURLY_VIEW and span > timedelta(days=30):
        rows = await db.execute(text(_daily_hourly_sql(startup.HOURLY_TABLE)), {"since": since})
    else:
        rows = await db.execute(text(_daily_raw_sql()), {"since": since, "gap": MAX_SAMPLE_GAP_S})
    out: dict[str, dict[str, float]] = {}
    for r in rows:
        when = parse_ts(r.day)
        if when is None:
            continue
        day = out.setdefault(when.date().isoformat(), {})
        if r.field == "grid_power":
            day["grid_import"] = round(r.pos_kwh or 0.0, 2)
            day["grid_export"] = round(r.neg_kwh or 0.0, 2)
        else:
            day[r.field] = round(r.pos_kwh or 0.0, 2)
    return out


@router.get("/export.csv")
async def export_history_csv(
    fields: str = Query("pv_power,grid_power,house_power,wallbox_power,water_power,battery_power,battery_soc"),
    range: str = Query("24h"),
    source: str = Query("site"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Verlauf als CSV (Semikolon, Dezimalkomma – öffnet in Excel direkt).
    Eine Zeile je Zeitpunkt, eine Spalte je Größe; fehlende Werte bleiben leer."""
    import csv
    import io

    from fastapi.responses import Response

    data = await get_history(fields=fields, range=range, source=source, db=db, _=user)
    names = list(data)
    by_time: dict[str, dict[str, float]] = {}
    for name, points in data.items():
        for point in points:
            by_time.setdefault(point["time"], {})[name] = point["value"]
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Zeit (UTC)", *names])
    for when in sorted(by_time):
        row = by_time[when]
        writer.writerow([when, *("" if row.get(n) is None else f"{row[n]:.1f}".replace(".", ",") for n in names)])
    safe_range = range if range in RANGES else "24h"
    return Response(
        "\ufeff" + buf.getvalue(),  # BOM: Excel erkennt UTF-8
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="minepower_verlauf_{safe_range}.csv"'},
    )
