"""SQLite als Standard-Datenbank (3.6): Haltbarkeit, Stundenwerte, Verlauf,
Statistik, Sicherung mit OAuth-Tokens."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, text

from app import startup
from app.config import AppSettings, database_urls, get_settings
from app.db import Base, async_session, engine, parse_ts, sqlite_ts
from app.models import HourlyValue, Measurement, User
from app.services import backup, hourly


async def _fresh():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await startup.setup_timeseries()


async def _add(rows):
    async with async_session() as session:
        for when, field, value in rows:
            session.add(Measurement(time=when, source="site", field=field, value=value))
        await session.commit()


def test_database_urls_default_and_legacy():
    cfg = AppSettings(database_url="", data_dir="/x/data")
    assert database_urls(cfg) == ("sqlite+aiosqlite:////x/data/minepower.db", None)
    pg = "postgresql+asyncpg://u:p@db:5432/minepower"
    cfg = AppSettings(database_url=pg, data_dir="/x/data")
    assert database_urls(cfg) == ("sqlite+aiosqlite:////x/data/minepower.db", pg)
    cfg = AppSettings(database_url=pg, data_dir="/x/data", keep_postgres=True)
    assert database_urls(cfg) == (pg, None)


async def test_sqlite_pragmas_are_durable():
    async with engine.connect() as conn:
        assert (await conn.execute(text("PRAGMA journal_mode"))).scalar().lower() == "wal"
        # 2 = FULL: jede bestätigte Transaktion ist per fsync auf der Platte
        assert (await conn.execute(text("PRAGMA synchronous"))).scalar() == 2
        assert (await conn.execute(text("PRAGMA foreign_keys"))).scalar() == 1
        assert (await conn.execute(text("SELECT greatest(1, 5, 3), least(4, -2)"))).one() == (5, -2)


def test_timestamp_roundtrip():
    when = datetime(2026, 12, 17, 15, 0, tzinfo=timezone.utc)
    assert sqlite_ts(when) == "2026-12-17 15:00:00.000000"
    assert parse_ts("2026-12-17 15:00:00.000000") == when
    assert parse_ts(when) == when


async def test_hourly_values_and_retention():
    await _fresh()
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    old = now - timedelta(days=100)
    await _add([(old + timedelta(minutes=10), "pv_power", 1000.0),
                (old + timedelta(minutes=20), "pv_power", 3000.0),
                (old + timedelta(minutes=30), "grid_power", -500.0),
                (now - timedelta(minutes=50), "pv_power", 2000.0)])

    removed = await hourly.prune_raw(days=90)
    assert removed == 3
    async with async_session() as session:
        hours = (await session.scalars(select(HourlyValue).order_by(HourlyValue.bucket))).all()
        raw = (await session.scalars(select(Measurement))).all()
    assert len(raw) == 1
    pv_old = next(h for h in hours if h.field == "pv_power" and parse_ts(h.bucket) == old)
    assert pv_old.avg_value == 2000.0 and pv_old.samples == 2 and pv_old.max_value == 3000.0
    grid = next(h for h in hours if h.field == "grid_power")
    assert grid.avg_neg == -500.0 and grid.avg_pos == 0.0

    # Bis jetzt rechnen nimmt die laufende Stunde dazu; ein zweiter Durchgang
    # ändert nichts mehr (ON CONFLICT … DO UPDATE)
    await hourly.refresh(since=old)
    async with async_session() as session:
        first = len((await session.scalars(select(HourlyValue))).all())
    await hourly.refresh(since=old)
    async with async_session() as session:
        assert len((await session.scalars(select(HourlyValue))).all()) == first == len(hours) + 1


async def test_history_and_statistics_on_sqlite():
    from app.api.history import energy_balance, get_history
    from app.api.statistics import _energy_sums

    await _fresh()
    now = datetime.now(timezone.utc)
    rows = []
    for i in range(60):  # eine Stunde, alle 60 s: 1 kW PV, 0,5 kW Einspeisung
        t = now - timedelta(minutes=60 - i)
        rows += [(t, "pv_power", 1000.0), (t, "grid_power", -500.0), (t, "house_power", 500.0)]
    await _add(rows)
    async with async_session() as db:
        hist = await get_history(fields="pv_power", range="6h", source="site", db=db, _=None)
        assert hist["pv_power"] and all(p["value"] == 1000.0 for p in hist["pv_power"])
        assert "T" in hist["pv_power"][0]["time"]
        sums = await _energy_sums(db, now - timedelta(days=1), 1)
        assert abs(sums["pv_power"] - 59 / 60) < 0.02
        assert abs(sums["grid_export"] - 59 / 120) < 0.02
        days = await energy_balance(range="7d", db=db, _=None)
        assert days and abs(sum(d.get("pv_power", 0) for d in days.values()) - 59 / 60) < 0.02

    # Lange Zeiträume aus den Stundenwerten
    await hourly.rebuild()
    async with async_session() as db:
        sums = await _energy_sums(db, now - timedelta(days=365), 365)
        assert 0.9 < sums["pv_power"] < 1.05
        hist = await get_history(fields="pv_power", range="30d", source="site", db=db, _=None)
        assert hist["pv_power"] and abs(hist["pv_power"][-1]["value"] - 1000.0) < 1


async def test_backup_keeps_oauth_tokens_and_user_prefs(tmp_path, monkeypatch):
    from app.core import secrets
    from app.drivers import oauth_store

    await _fresh()
    cfg = get_settings()
    monkeypatch.setattr(cfg, "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(cfg, "data_dir", str(tmp_path / "data"))
    secrets.reset_cache()
    try:
        async with async_session() as session:
            session.add(User(email="a@b.de", name="A", password_hash="h", role="admin",
                             prefs={"theme": "dark"}, last_seen_version="3.5.5"))
            await session.commit()
        assert oauth_store.save("abc123", "rotiertes-token")
        path = await backup.run_once()
        raw = path.read_text()
        assert "rotiertes-token" not in raw  # nur verschlüsselt in der Sicherung
        assert "oauth_tokens" in raw and "key_id" in raw

        # Totalverlust: Datenbank und OAuth-Speicher leer
        async with async_session() as session:
            await session.execute(delete(User))
            await session.commit()
        oauth_store.forget("abc123")
        assert oauth_store.load("abc123") is None

        await backup.restore(path)
        assert oauth_store.load("abc123") == "rotiertes-token"
        async with async_session() as session:
            user = await session.scalar(select(User))
        assert user.prefs == {"theme": "dark"} and user.last_seen_version == "3.5.5"
    finally:
        secrets.reset_cache()
