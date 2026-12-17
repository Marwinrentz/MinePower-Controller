"""Umzug PostgreSQL → SQLite (3.6) gegen einen echten PostgreSQL-Server.

Braucht das Paket ``pgserver`` (bringt PostgreSQL-Binärdateien mit); ohne
es wird der Test übersprungen. Läuft in eigenen Prozessen, weil app.db die
Engine beim Import festlegt.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

pgserver = pytest.importorskip("pgserver")

BACKEND = Path(__file__).resolve().parent.parent

SEED = r'''
import asyncio, json
from datetime import datetime, timedelta, timezone
from app import startup
from app.db import async_session, engine
from app.models import ApiToken, ChargeSession, Device, Event, Measurement, Setting, User, Vehicle

async def main():
    assert engine.dialect.name == "postgresql"
    await startup.init_db()
    now = datetime.now(timezone.utc)
    async with async_session() as s:
        u = User(email="a@b.de", name="A", password_hash="h", role="admin", prefs={"x": 1})
        s.add(u)
        await s.flush()
        s.add(ApiToken(user_id=u.id, name="KI", token_hash="f" * 64, prefix="mp_x"))
        # Lücke in den IDs: Die Verweise müssen nach dem Umzug noch stimmen
        d1 = Device(id=7, name="Wallbox", category="wallbox", driver_id="sim_wallbox",
                    config={"token": "enc:v1:abc"}, settings={"mode": "pv_only"})
        s.add(d1)
        await s.flush()
        s.add(Vehicle(name="Auto", wallbox_device_id=7))
        s.add(Setting(key="priority", value={"order": [7]}))
        s.add(ChargeSession(device_id=7, energy_kwh=12.5, started_at=now - timedelta(days=2)))
        s.add(Event(message="Hallo", data={"k": 1}))
        for i in range(30000):  # mehrere Pakete und Zeitfenster
            s.add(Measurement(time=now - timedelta(seconds=10 * i), source="site", field="pv_power", value=float(i)))
        await s.commit()

asyncio.run(main())
'''

CHECK = r'''
import asyncio, json
from sqlalchemy import func, select
from app import startup
from app.db import async_session, engine
from app.models import ApiToken, ChargeSession, Device, Event, HourlyValue, Measurement, Setting, User, Vehicle
from app.services import legacy_import

async def main():
    assert engine.dialect.name == "sqlite"
    await startup.init_db()
    moved = await legacy_import.import_config()
    await legacy_import.import_history()
    out = {"moved": moved}
    async with async_session() as s:
        for m in (User, ApiToken, Device, Vehicle, ChargeSession, Event, Measurement, HourlyValue):
            out[m.__tablename__] = await s.scalar(select(func.count()).select_from(m))
        dev = await s.get(Device, 7)
        out["device"] = [dev.name, dev.config, dev.settings]
        out["vehicle_wallbox"] = (await s.scalar(select(Vehicle))).wallbox_device_id
        out["prefs"] = (await s.scalar(select(User))).prefs
        out["priority"] = (await s.get(Setting, "priority")).value
        out["state"] = (await s.get(Setting, "legacy_import")).value
        # Neue Zeilen bekommen IDs hinter den übernommenen
        d = Device(name="Neu", category="meter", driver_id="sim_meter")
        s.add(d)
        await s.commit()
        out["new_id"] = d.id
    # Zweiter Start: nichts doppelt
    out["second"] = await legacy_import.import_config()
    print("RESULT" + json.dumps(out))

asyncio.run(main())
'''


def _run(code: str, env: dict) -> str:
    proc = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True,
                          text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr[-3000:]
    return proc.stdout


def test_postgres_to_sqlite_migration():
    pgdir = tempfile.mkdtemp()
    srv = pgserver.get_server(pgdir, cleanup_mode="stop")
    try:
        uri = srv.get_uri()  # postgresql://postgres:@/postgres?host=/tmp/…
        url = uri.replace("postgresql://", "postgresql+asyncpg://", 1)
        base = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "KEEP_POSTGRES")}
        base["JWT_SECRET"] = "x" * 40
        data = tempfile.mkdtemp()
        base["DATA_DIR"] = data
        base["BACKUP_DIR"] = tempfile.mkdtemp()

        _run(SEED, {**base, "DATABASE_URL": url, "KEEP_POSTGRES": "true"})
        out = _run(CHECK, {**base, "DATABASE_URL": url})
        result = json.loads(out.split("RESULT", 1)[1])

        assert result["moved"] is True and result["second"] is False
        assert result["users"] == 1 and result["api_tokens"] == 1 and result["devices"] == 1
        assert result["device"] == ["Wallbox", {"token": "enc:v1:abc"}, {"mode": "pv_only"}]
        assert result["vehicle_wallbox"] == 7 and result["priority"] == {"order": [7]}
        assert result["prefs"] == {"x": 1}
        assert result["charge_sessions"] == 1 and result["events"] == 1
        assert result["measurements"] == 30000
        assert result["hourly_values"] >= 1
        assert result["state"]["history_done"] is True
        assert result["new_id"] == 8
        assert (Path(data) / "minepower.db").exists()
    finally:
        srv.cleanup()
