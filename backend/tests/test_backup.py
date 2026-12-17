"""Tests für die automatische lokale Sicherung (services/backup.py).

Der Zweck dieses Moduls ist, eine durch Stromausfall geleerte Datenbank
automatisch wiederherzustellen – ein Fehler in dieser Rückspur wäre ein
Fehler in genau dem Sicherheitsnetz, das den ursprünglichen Bug beheben
soll. Deshalb ein echter Rundlauf statt gemockter Bausteine: Geräte,
Einstellungen, Konten und ein Fahrzeug anlegen, sichern, die Datenbank
leeren (das simuliert eine neu initialisierte Postgres-Datendatei),
zurückspielen, vergleichen.
"""
from sqlalchemy import delete, select

from app import startup
from app.config import get_settings
from app.db import Base, async_session, engine
from app.models import Device, Setting, User, Vehicle
from app.services import backup


async def _clear_schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def _seed() -> int:
    async with async_session() as session:
        dev = Device(name="Wallbox", category="wallbox", driver_id="sim_wallbox",
                     config={"max_current": 16}, settings={"mode": "pv_only"})
        session.add(dev)
        session.add(Setting(key="priority", value={"order": []}))
        session.add(User(email="a@b.de", name="Admin", password_hash="hash", role="admin"))
        await session.flush()
        session.add(Vehicle(name="Auto", wallbox_device_id=dev.id))
        await session.commit()
        return dev.id


async def _empty_all():
    async with async_session() as session:
        await session.execute(delete(Vehicle))
        await session.execute(delete(Device))
        await session.execute(delete(Setting))
        await session.execute(delete(User))
        await session.commit()


async def test_run_once_writes_atomic_json(tmp_path, monkeypatch):
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    await _seed()

    path = await backup.run_once()

    assert path.exists()
    assert path.parent == tmp_path
    # keine Tmp-Leiche liegen geblieben (siehe _write_atomic)
    assert list(tmp_path.glob(".tmp-*")) == []


def test_prune_keeps_only_last_n(tmp_path):
    for i in range(5):
        (tmp_path / f"minepower-2024010{i}-000000.json").write_text("{}")

    backup._prune(tmp_path, keep=2)

    left = sorted(tmp_path.glob("minepower-*.json"))
    assert [p.name for p in left] == ["minepower-20240103-000000.json", "minepower-20240104-000000.json"]


def test_prune_keep_zero_disables_pruning(tmp_path):
    for i in range(3):
        (tmp_path / f"minepower-2024010{i}-000000.json").write_text("{}")

    backup._prune(tmp_path, keep=0)

    assert len(list(tmp_path.glob("minepower-*.json"))) == 3


async def test_restore_round_trip(tmp_path, monkeypatch):
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    await _seed()
    path = await backup.run_once()

    # Simuliert eine neu initialisierte Postgres-Datendatei nach einem
    # Stromausfall: alles weg, aber die DB selbst funktioniert wieder.
    await _empty_all()

    count = await backup.restore(path)
    assert count == 1

    async with async_session() as session:
        devices = (await session.scalars(select(Device))).all()
        users = (await session.scalars(select(User))).all()
        vehicles = (await session.scalars(select(Vehicle))).all()
        settings = (await session.scalars(select(Setting))).all()

    assert [d.name for d in devices] == ["Wallbox"]
    assert [u.email for u in users] == ["a@b.de"]
    # Passwort-Hash wandert 1:1 mit – kein Re-Hash, sonst könnte sich
    # niemand nach einer automatischen Wiederherstellung mehr anmelden.
    assert users[0].password_hash == "hash"
    # Alte Anmeldungen gelten nach der Wiederherstellung nicht mehr (neue
    # Konto-IDs, widerrufene Tokens aus der Sicherung).
    assert users[0].password_changed_at is not None
    assert len(vehicles) == 1
    # Fremdschlüssel korrekt auf die NEU vergebene Geräte-ID nachgezogen,
    # nicht auf die alte (die nach dem Neuanlegen nicht mehr existiert).
    assert vehicles[0].wallbox_device_id == devices[0].id
    assert {s.key for s in settings} == {"priority"}


async def test_maybe_restore_from_backup_leaves_populated_db_alone(tmp_path, monkeypatch):
    """Darf eine Anlage mit vorhandenen Geräten nie anfassen – sonst würde
    jeder Neustart frische Änderungen mit einer alten Sicherung überschreiben."""
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    await _seed()
    await backup.run_once()

    restored = await startup.maybe_restore_from_backup()

    assert restored is False


async def test_maybe_restore_from_backup_restores_when_empty(tmp_path, monkeypatch):
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    await _seed()
    await backup.run_once()
    await _empty_all()

    restored = await startup.maybe_restore_from_backup()
    assert restored is True

    async with async_session() as session:
        devices = (await session.scalars(select(Device))).all()
    assert [d.name for d in devices] == ["Wallbox"]


async def test_maybe_restore_from_backup_noop_without_backup(tmp_path, monkeypatch):
    """Frische Erstinstallation: leere DB, aber noch keine Sicherung
    vorhanden – darf nichts tun, damit der normale Setup-Assistent greift."""
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))

    restored = await startup.maybe_restore_from_backup()
    assert restored is False


def test_status_reports_no_backup_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    status = backup.status()
    assert (status["count"], status["latest"], status["dir"]) == (0, None, str(tmp_path))
    # Seit 3.3.0 zusätzlich die Datensicherung (Stundenwerte, Ladevorgänge)
    assert (status["data_count"], status["data_latest"]) == (0, None)


async def test_status_reports_latest_after_backup(tmp_path, monkeypatch):
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    await _seed()
    await backup.run_once()

    info = backup.status()
    assert info["count"] == 1
    assert info["latest"] is not None


async def test_api_tokens_survive_restore(tmp_path, monkeypatch):
    """Eingetragene KI-Schlüssel (MCP) müssen nach einer Wiederherstellung
    weiter gelten -- sonst ist nach jedem Neuaufbau der Datenbank jede
    Anwendung ausgesperrt und der Schlüssel (nur einmal sichtbar) verloren."""
    from app.api.mcp import hash_token
    from app.models import ApiToken

    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    await _seed()
    token = "mp_demo_geheimer_schluessel"
    async with async_session() as session:
        user = await session.scalar(select(User))
        session.add(ApiToken(user_id=user.id, name="Grok", token_hash=hash_token(token), prefix=token[:7],
                             role="user"))
        await session.commit()

    path = await backup.run_once()
    assert token not in path.read_text(), "der Schlüssel selbst darf nie in der Sicherung stehen"

    await _clear_schema()
    await backup.restore(path)

    async with async_session() as session:
        row = await session.scalar(select(ApiToken).where(ApiToken.token_hash == hash_token(token)))
        assert row is not None
        assert (row.name, row.role, row.prefix) == ("Grok", "user", token[:7])
        assert (await session.get(User, row.user_id)).email == "a@b.de"


async def test_restore_of_old_backup_without_tokens(tmp_path, monkeypatch):
    import json

    await _clear_schema()
    path = tmp_path / "minepower-20260101-000000.json"
    path.write_text(json.dumps({"version": 1, "devices": [], "settings": {}, "users": [
        {"email": "x@y.de", "name": "X", "password_hash": "h", "role": "admin"}]}))
    await backup.restore(path)
    async with async_session() as session:
        assert (await session.scalar(select(User))).email == "x@y.de"


async def test_setup_screen_lists_and_restores_backups(tmp_path, monkeypatch):
    """Nach Datenverlust: Sicherungen auf der Startseite wählbar (3.6)."""
    from app.api.system import setup_backups, setup_restore

    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    await _seed()
    path = await backup.run_once()
    await _empty_all()

    async with async_session() as db:
        listing = await setup_backups(db)
    entry = listing["backups"][0]
    assert entry["name"] == path.name and entry["devices"] == 1 and entry["users"] == 1
    assert entry["device_names"] == ["Wallbox"] and entry["key_ok"] is True

    async with async_session() as db:
        result = await setup_restore(path.name, db)
    assert result["devices"] == 1
    async with async_session() as session:
        assert [u.email for u in (await session.scalars(select(User))).all()] == ["a@b.de"]
        assert (await session.get(Setting, "last_restore")).value["automatic"] is False


async def test_backup_found_in_second_location(tmp_path, monkeypatch):
    """Fehlt der Sicherungsordner, liegt eine Kopie im Datenverzeichnis."""
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path / "b"))
    await _seed()
    path = await backup.run_once()
    path.unlink()  # Sicherungsordner verloren
    found = backup.latest_backup()
    assert found is not None and found.name == path.name and found.parent != path.parent


# ------------------------------------------------- leere Datenbank verdrängt keine guten Sicherungen (3.6)

async def test_scheduled_backup_skipped_when_database_has_no_devices(tmp_path, monkeypatch):
    await _clear_schema()
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path / "b"))
    await _seed()
    good = await backup.run_once()
    await _empty_all()
    again = await backup.run_once(scheduled=True)
    assert again == good
    assert backup._config_files(good.parent) == [good]
    # Von Hand gesichert wird trotzdem – aber die automatische
    # Wiederherstellung nimmt weiter die Sicherung mit Geräten.
    manual = await backup.run_once()
    assert manual != good and backup.device_count(manual) == 0
    assert backup.latest_backup() == good


async def test_prune_keeps_backups_with_devices(tmp_path, monkeypatch):
    await _clear_schema()
    cfg = get_settings()
    monkeypatch.setattr(cfg, "backup_dir", str(tmp_path / "b"))
    monkeypatch.setattr(cfg, "backup_keep", 3)
    await _seed()
    good = await backup.run_once()
    await _empty_all()
    for _ in range(6):
        await backup.run_once()
    files = backup._config_files(good.parent)
    assert good in files
    assert len(files) == 4  # drei neueste + die letzte mit Geräten


def test_data_dir_falls_back_to_mounted_backup_dir(tmp_path, monkeypatch):
    """Unraid-Vorlage bis 3.5: nur /app/backups eingebunden. Dann liegen
    Datenbank und Schlüssel im Sicherungsordner statt im Container."""
    from app import config

    monkeypatch.delenv("DATA_DIR", raising=False)
    backups = tmp_path / "backups"
    backups.mkdir()
    monkeypatch.setattr(config.os.path, "exists", lambda p: True if p == "/.dockerenv" else __import__("os").path.lexists(p))
    monkeypatch.setattr(config, "mount_points", lambda: {"/", str(backups)})
    cfg = config.AppSettings(backup_dir=str(backups))
    config._fallback_data_dir(cfg)
    assert cfg.data_dir == str(backups / "data") and cfg.data_dir_fallback is True
    assert (backups / "data").is_dir()

    # /app/data eingebunden: alles bleibt, wie es ist
    cfg2 = config.AppSettings(backup_dir=str(backups))
    monkeypatch.setattr(config, "mount_points", lambda: {"/", str(backups), "/app/data"})
    config._fallback_data_dir(cfg2)
    assert cfg2.data_dir == "/app/data" and cfg2.data_dir_fallback is False
