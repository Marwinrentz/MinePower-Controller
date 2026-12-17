"""Gemeinsame Test-Fixtures.

Setzt `DATABASE_URL` auf eine Wegwerf-SQLite-Datei, bevor irgendein
Testmodul `app.db` importiert – das Modul legt die Engine beim Import an
(`create_async_engine(get_settings().database_url)`), zu spät gesetzte
Umgebungsvariablen kämen also nicht mehr an. `conftest.py` lädt garantiert
vor jedem Testmodul im Verzeichnis, deshalb steht das hier und nicht in
einer einzelnen Testdatei.
"""
import os
import tempfile

os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/minepower_test.db")
os.environ.setdefault("JWT_SECRET", "test-secret")
# Schlüssel für Zugangsdaten (sonst Schlüsseldatei unter /app/data)
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_mirror(tmp_path, monkeypatch):
    """Zweiter Sicherungsort (DATA_DIR/backups, seit 3.6) je Test getrennt:
    Sonst fänden Tests die Sicherungen anderer Tests."""
    from app.config import get_settings
    from app.services import backup

    mirror = tmp_path / "_mirror"
    mirror.mkdir()

    def search_dirs():
        out = []
        for d in (backup.Path(get_settings().backup_dir), mirror):
            if d.is_dir() and d not in out:
                out.append(d)
        return out

    monkeypatch.setattr(backup, "_mirror_dir", lambda: mirror)
    monkeypatch.setattr(backup, "search_dirs", search_dirs)
