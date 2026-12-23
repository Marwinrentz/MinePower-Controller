"""Datenmodell (siehe Spezifikation §9).

`measurements` wird beim Erststart in eine TimescaleDB-Hypertable umgewandelt
(siehe app/startup.py) inkl. Retention-Policy.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _current_version() -> str:
    from . import __version__

    return __version__


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    # Rollen: admin | user | readonly
    role: Mapped[str] = mapped_column(String(20), default="user")
    rfid_tag: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    language: Mapped[str] = mapped_column(String(5), default="de")
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    #: Zuletzt gesehene Version (Hinweisfenster nach Updates). Neue Konten
    #: starten mit der laufenden Version – nach einer Neuinstallation gibt es
    #: also kein Hinweisfenster.
    last_seen_version: Mapped[str | None] = mapped_column(String(20), nullable=True, default=_current_version)
    #: Letzter Passwortwechsel (ganze Sekunden). Anmelde-Tokens, die davor
    #: ausgestellt wurden, gelten nicht mehr (siehe security.token_revoked).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: Persönliche Einstellungen der Oberfläche (z. B. BETA-Oberfläche an/aus).
    prefs: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class ApiToken(Base):
    """Zugangsschlüssel für KI-Assistenten (MCP). Gespeichert wird nur der
    SHA-256-Hash; der Schlüssel selbst wird genau einmal angezeigt."""

    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    #: Erste Zeichen zum Wiedererkennen in der Liste (z. B. mp_Ab3x)
    prefix: Mapped[str] = mapped_column(String(16))
    #: Rechte des Schlüssels, höchstens die des Kontos: readonly | user | admin
    role: Mapped[str] = mapped_column(String(20), default="readonly")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Device(Base):
    """Ein konfiguriertes Gerät. `driver_id` referenziert einen registrierten
    Treiber (drivers/registry.py); `config` enthält dessen Verbindungsdaten,
    `settings` die regelungsrelevanten Parameter (Schwellen, Min/Max, Modus …)."""

    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # Kategorie: inverter | meter | wallbox | water_heater | battery
    category: Mapped[str] = mapped_column(String(30), index=True)
    driver_id: Mapped[str] = mapped_column(String(60))
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # Laufzeitstatus (persistiert für Anzeige nach Neustart)
    status: Mapped[str] = mapped_column(String(20), default="unknown")  # online|offline|error|unknown
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PushSubscription(Base):
    """Ein Gerät (Handy, Tablet, Browser), das Push-Mitteilungen empfängt.
    Adresse und Schlüssel vergibt der Push-Dienst des Browsers."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(120))
    auth: Mapped[str] = mapped_column(String(60))
    topics: Mapped[list] = mapped_column(JSON, default=list)
    quiet_night: Mapped[bool] = mapped_column(Boolean, default=True)
    lang: Mapped[str] = mapped_column(String(5), default="de", server_default="de")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Setting(Base):
    """Globale Key-Value-Einstellungen (JSON-Werte). Zentrale Keys:
    regulation (Intervall, Deadband, Puffer, Glättung),
    priority (geordnete Device-IDs), grid (Hausanschluss-Limit),
    tariff, forecast, notifications, mqtt."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    capacity_kwh: Mapped[float] = mapped_column(Float, default=60.0)
    # Standard-Wallbox dieses Fahrzeugs (optional)
    wallbox_device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    # SoC-Quelle: none | wallbox | driver (z. B. Tesla-Treiber liefert SoC)
    soc_source: Mapped[str] = mapped_column(String(20), default="none")
    default_target_soc: Mapped[int] = mapped_column(Integer, default=80)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Schedule(Base):
    """Zeitfenster für Modus 'schedule' (und Warmwasser-Zeitpläne)."""

    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    # Bitmaske Mo=1 … So=64, 127 = täglich
    days_mask: Mapped[int] = mapped_column(Integer, default=127)
    start_time: Mapped[str] = mapped_column(String(5))  # "22:00"
    end_time: Mapped[str] = mapped_column(String(5))    # "06:00"
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class ChargeSession(Base):
    __tablename__ = "charge_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    rfid_tag: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    energy_kwh: Mapped[float] = mapped_column(Float, default=0.0)
    solar_kwh: Mapped[float] = mapped_column(Float, default=0.0)
    cost_eur: Mapped[float] = mapped_column(Float, default=0.0)
    avg_price_ct: Mapped[float | None] = mapped_column(Float, nullable=True)


class Measurement(Base):
    """Zeitreihen-Messwerte → TimescaleDB-Hypertable.

    Schmales Schema (source, field, value) für beliebige Größen:
    field ∈ {pv_power, grid_power, battery_power, battery_soc, house_power,
             wallbox_power, water_power, vehicle_soc, surplus, price_ct, …}
    """

    __tablename__ = "measurements"

    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, default=utcnow)
    source: Mapped[str] = mapped_column(String(60), primary_key=True)
    field: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[float] = mapped_column(Float)

    __table_args__ = (
        Index("ix_measurements_field_time", "field", "time"),
        # SQLite: Tabelle direkt nach dem Primärschlüssel ordnen (kein
        # zusätzlicher Rowid-Index) – spart bei Millionen Zeilen rund ein
        # Drittel Platz. Auf PostgreSQL ohne Wirkung.
        {"sqlite_with_rowid": False},
    )


class HourlyValue(Base):
    """Stundenwerte je Quelle und Größe (seit 3.6).

    Ersetzt das TimescaleDB-Aggregat ``measurements_hourly``: MinePower
    rechnet die Stunden selbst nach (services/hourly.py) und behält sie
    über Jahre, während die Rohdaten nach ``RAW_RETENTION_DAYS`` gehen.
    Spalten wie im alten Aggregat, damit Statistik und Verlauf dieselben
    Abfragen nutzen.
    """

    __tablename__ = "hourly_values"

    bucket: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    source: Mapped[str] = mapped_column(String(60), primary_key=True)
    field: Mapped[str] = mapped_column(String(40), primary_key=True)
    avg_value: Mapped[float] = mapped_column(Float)
    min_value: Mapped[float] = mapped_column(Float)
    max_value: Mapped[float] = mapped_column(Float)
    avg_pos: Mapped[float] = mapped_column(Float)
    avg_neg: Mapped[float] = mapped_column(Float)
    samples: Mapped[int] = mapped_column(Integer)
    first_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_hourly_values_field_bucket", "field", "bucket"),
        {"sqlite_with_rowid": False},
    )


class Event(Base):
    """Audit-Log / Ereignis-Historie."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String(10), default="info")  # info|warning|error
    category: Mapped[str] = mapped_column(String(30), default="system")  # system|control|device|auth|config
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
