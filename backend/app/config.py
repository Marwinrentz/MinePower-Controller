"""Zentrale Anwendungs-Konfiguration (ENV-getrieben).

Alle laufzeitveränderlichen Einstellungen (Prioritäten, Schwellen, …) liegen
in der Datenbank (settings-Tabelle) und werden über das GUI gepflegt.
Hier stehen nur Bootstrap-Werte: DB-Verbindung, Secrets, Logging.
"""
import os
from functools import lru_cache

from pydantic_settings import BaseSettings


class AppSettings(BaseSettings):
    #: Leer = eingebaute SQLite-Datenbank im Datenverzeichnis
    #: (``/app/data/minepower.db``, seit 3.6). Eine PostgreSQL-Adresse aus
    #: älteren Compose-Dateien gilt als Umzugsquelle: Beim ersten Start mit
    #: 3.6 werden alle Daten von dort übernommen, danach läuft MinePower auf
    #: SQLite. Wer bewusst bei PostgreSQL bleiben will: ``KEEP_POSTGRES=true``.
    database_url: str = ""
    keep_postgres: bool = False

    jwt_secret: str = "insecure-dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    #: Gültigkeitsdauer eines Anmelde-Tokens.
    #:
    #: 12 Stunden waren für eine Anlagensteuerung im eigenen Netz zu kurz: Wer
    #: morgens nachsieht und abends noch einmal, musste sich jedes Mal neu
    #: anmelden. Dazu kommt, dass die Oberfläche das Token nur im Browser
    #: hält – ein abgelaufenes bedeutet also nicht 'unsicher", sondern nur
    #: 'lästig". 30 Tage, und solange die Oberfläche offen ist, wird das Token
    #: laufend erneuert (siehe /api/auth/refresh).
    jwt_expire_minutes: int = 30 * 24 * 60

    log_level: str = "INFO"
    control_interval_s: float = 3.0

    # Erststart-Verhalten
    demo_mode: bool = False
    headless_config: str = ""  # Pfad zu gemounteter JSON-Config (optional)

    #: Zusätzliche Ursprünge für Browser-Zugriffe von fremden Seiten
    #: (kommagetrennt, ``*`` = alle). Leer = keine: Die mitgelieferte
    #: Oberfläche läuft auf demselben Ursprung und braucht kein CORS, die
    #: Apps und KI-Konnektoren ebenso wenig.
    cors_origins: str = ""
    #: Interaktive API-Dokumentation (/docs, /redoc, /openapi.json).
    #: Standardmäßig aus – sie beschreibt jede Schnittstelle ohne Anmeldung.
    api_docs: bool = False
    #: Reverse-Proxys, deren X-Forwarded-For geglaubt wird (kommagetrennte
    #: IPs oder Netze, z. B. 172.17.0.0/16 für Nginx Proxy Manager).
    #: Leer = keinem. Ohne diese Angabe sehen hinter einem Proxy alle
    #: Anmeldungen dieselbe Adresse – 30 Fehlversuche von irgendwem sperrten
    #: dann die Anmeldung für alle.
    trusted_proxies: str = ""

    # Optionale MQTT-Integration (mqtt://host:port oder leer = deaktiviert)
    mqtt_url: str = ""
    mqtt_base_topic: str = "minepower"

    # Automatische lokale Sicherung (siehe services/backup.py). Schützt vor
    # Stromausfällen, die die Postgres-Datendatei beschädigen: eigenes
    # Volume, eigenes Format, unabhängig vom manuellen Export im GUI.
    backup_dir: str = "/app/backups"
    #: Persistente Daten der Anwendung (Schlüssel für Zugangsdaten). Eigenes
    #: Volume, nicht in der Datenbank – ein DB-Dump enthält keinen Schlüssel.
    data_dir: str = "/app/data"
    #: True, wenn /app/data nicht eingebunden ist und deshalb der Unterordner
    #: ``data`` der Sicherungen genutzt wird (siehe _fallback_data_dir).
    data_dir_fallback: bool = False
    backup_interval_h: float = 6.0
    backup_keep: int = 30
    #: Datensicherung (Stundenwerte, Ladevorgänge, Ereignisse): Abstand und
    #: Anzahl aufbewahrter Dateien.
    backup_data_interval_h: float = 24.0
    backup_data_keep: int = 7
    #: Aufbewahrung der Rohmesswerte in Tagen. Stundenwerte bleiben länger.
    raw_retention_days: int = 90

    class Config:
        env_file = ".env"
        extra = "ignore"


def mount_points() -> set[str] | None:
    """Einhängepunkte dieses Containers (None, wenn nicht feststellbar)."""
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as f:
            return {line.split()[4] for line in f if len(line.split()) > 4}
    except OSError:
        return None


def on_mount(path: str, mounts: set[str] | None = None) -> bool | None:
    """Liegt ``path`` auf einem eingebundenen Ordner (Volume/Bind-Mount)?
    None außerhalb von Docker oder wenn es sich nicht feststellen lässt."""
    if not os.path.exists("/.dockerenv"):
        return None
    mounts = mount_points() if mounts is None else mounts
    if mounts is None:
        return None
    real = os.path.realpath(path)
    return any(real == m or real.startswith(m.rstrip("/") + "/") for m in mounts if m != "/")


def _fallback_data_dir(cfg: AppSettings) -> None:
    """Datenordner nicht eingebunden, Sicherungsordner schon? Dann liegen
    Datenbank, Schlüssel und Tokens im Unterordner ``data`` der Sicherungen.

    Alte Unraid-Anleitungen (bis 3.5) haben nur ``/app/backups`` eingebunden.
    Ohne diesen Ausweg wäre mit der SQLite-Datenbank bei jedem Update alles
    weg. Wer ``/app/data`` einbindet, bekommt den normalen Ort."""
    if cfg.data_dir != "/app/data" or os.environ.get("DATA_DIR"):
        return
    mounts = mount_points()
    if on_mount(cfg.data_dir, mounts) is not False:
        return
    if not on_mount(cfg.backup_dir, mounts):
        return
    target = os.path.join(cfg.backup_dir.rstrip("/"), "data")
    try:
        os.makedirs(target, exist_ok=True)
    except OSError:
        return
    cfg.data_dir = target
    cfg.data_dir_fallback = True


@lru_cache
def get_settings() -> AppSettings:
    cfg = AppSettings()
    _fallback_data_dir(cfg)
    return cfg


def sqlite_url(cfg: AppSettings | None = None) -> str:
    cfg = cfg or get_settings()
    return f"sqlite+aiosqlite:///{cfg.data_dir.rstrip('/')}/minepower.db"


def database_urls(cfg: AppSettings | None = None) -> tuple[str, str | None]:
    """(aktive Datenbank, Umzugsquelle oder None)."""
    cfg = cfg or get_settings()
    url = (cfg.database_url or "").strip()
    if not url:
        return sqlite_url(cfg), None
    if url.startswith("postgresql") and not cfg.keep_postgres:
        return sqlite_url(cfg), url
    return url, None
