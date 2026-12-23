"""Push-Mitteilungen auf Handy, Tablet und Browser.

Zwei Quellen:

* Ereignisse aus dem Regelkreis (Störung, Ladung beendet) kommen über den
  ``Notifier``, der sie zusätzlich an die eingerichteten Kanäle schickt.
* ``PushRules`` beobachtet den Live-Zustand und meldet Übergänge: Strom wird
  günstig, Batterie ist voll, viel Sonnenstrom bleibt übrig.

Jedes Gerät wählt selbst, welche Themen es hören will. Gemeldet wird immer nur
der Wechsel, nie ein Dauerzustand, und mit Abstand zum Schaltpunkt: Pendelt
ein Wert um die Grenze, bleibt das Handy trotzdem still.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import aiohttp
from sqlalchemy import delete, select

from ..core import webpush
from ..core.clock import local_now
from ..core.logsafe import redact
from ..db import async_session
from ..models import PushSubscription, Setting

log = logging.getLogger(__name__)

TOPICS = ("price", "car", "battery", "surplus", "fault")
#: Nachts still (Ortszeit), Störungen ausgenommen
QUIET_FROM, QUIET_TO = 22, 7
_TIMEOUT = aiohttp.ClientTimeout(total=10)
_CHECK_EVERY_S = 20.0
_KEY = "push_key"
_RETRY_S = 3.0
GONE = "Anmeldung abgelaufen, Push aus- und wieder einschalten"

SURPLUS_ON_W = 1000.0
SURPLUS_OFF_W = 300.0
SURPLUS_FOR_S = 600.0
#: Dasselbe Thema frühestens nach dieser Zeit erneut
REPEAT_S = {"price": 1800.0, "battery": 3600.0, "surplus": 4 * 3600.0}


@dataclass(frozen=True)
class Message:
    topic: str
    title: str
    body: str
    url: str = "/"
    #: (Titel, Text) für Geräte mit englischer Oberfläche
    en: tuple[str, str] | None = None

    def text(self, lang: str) -> tuple[str, str]:
        return self.en if lang == "en" and self.en else (self.title, self.body)


def _num(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def cheap_until(prices: list[tuple[datetime, float]], limit: float, now: datetime) -> datetime | None:
    """Ende des laufenden günstigen Fensters, soweit die Preise reichen."""
    rows = sorted(prices)
    current = max((i for i, (start, _) in enumerate(rows) if start <= now), default=None)
    if current is None or rows[current][1] > limit:
        return None
    for start, price in rows[current + 1:]:
        if price > limit:
            return start
    return None


@dataclass
class PushRules:
    """Übergänge im Live-Zustand. Ohne Uhr und Netz, damit gut testbar."""

    _cheap: bool | None = None
    _full: bool | None = None
    _surplus_since: float | None = None
    _surplus_told: bool = False
    _last: dict[str, float] = field(default_factory=dict)

    def check(self, snap: dict, mono: float, *, prices: list[tuple[datetime, float]] | None = None,
              now: datetime | None = None, tz=None) -> list[Message]:
        found = [self._price(snap, prices or [], now or datetime.now(timezone.utc), tz),
                 self._battery(snap), self._surplus(snap, mono)]
        out = []
        for m in found:
            if m and mono - self._last.get(m.topic, float("-inf")) >= REPEAT_S[m.topic]:
                self._last[m.topic] = mono
                out.append(m)
        return out

    def _price(self, snap: dict, prices, now: datetime, tz) -> Message | None:
        cheap, price = snap.get("price_cheap"), snap.get("price_ct")
        if cheap is None or price is None:
            return None                     # Preisdienst kurz weg: letzten Stand behalten
        before, self._cheap = self._cheap, bool(cheap)
        if before is not False or not cheap:
            return None                     # erster Blick nach dem Start oder kein Wechsel
        end = cheap_until(prices, float(snap.get("price_limit_ct") or price), now)
        until = f", bis {end.astimezone(tz):%H:%M} Uhr" if end else ""
        until_en = f", until {end.astimezone(tz):%H:%M}" if end else ""
        title = "Strompreis ist negativ" if price < 0 else "Strom ist jetzt günstig"
        return Message("price", title, f"{_num(price)} ct/kWh{until}", "/tarif",
                       en=("Power price is negative" if price < 0 else "Power is cheap now", f"{price:.1f} ct/kWh{until_en}"))

    def _battery(self, snap: dict) -> Message | None:
        soc = (snap.get("battery") or {}).get("soc")
        if soc is None:
            return None
        before = self._full
        # Voll ab 99 %, wieder scharf erst unter 90 %
        self._full = True if soc >= 99 else False if soc < 90 else before
        if before is False and self._full:
            return Message("battery", "Batterie ist voll", f"Ladestand {round(soc)} %", "/batterie",
                           en=("Battery is full", f"Charge level {round(soc)} %"))
        return None

    def _surplus(self, snap: dict, mono: float) -> Message | None:
        waste = float(snap.get("waste_w") or 0.0)
        if waste < SURPLUS_OFF_W:
            self._surplus_since, self._surplus_told = None, False
            return None
        if waste < SURPLUS_ON_W or self._surplus_told:
            return None
        if self._surplus_since is None:
            self._surplus_since = mono
        if mono - self._surplus_since < SURPLUS_FOR_S:
            return None
        self._surplus_told = True
        return Message("surplus", "Sonnenstrom übrig", f"{_num(waste / 1000)} kW gehen gerade ins Netz",
                       en=("Solar power to spare", f"{waste / 1000:.1f} kW going to the grid right now"))


def is_quiet(now: datetime) -> bool:
    return now.hour >= QUIET_FROM or now.hour < QUIET_TO


async def vapid_key() -> str:
    """Absenderschlüssel, beim ersten Bedarf erzeugt. Liegt bei den internen
    Einstellungen (wie das JWT-Secret) und verlässt den Server nie."""
    async with async_session() as session:
        row = await session.get(Setting, "system")
        value = dict(row.value) if row else {}
        if not value.get(_KEY):
            value[_KEY] = webpush.new_key()
            if row is None:
                session.add(Setting(key="system", value=value))
            else:
                row.value = value
            await session.commit()
        return value[_KEY]


async def broadcast(message: Message, *, user_id: int | None = None, endpoint: str | None = None,
                    now: datetime | None = None) -> dict:
    """An alle Geräte senden, die das Thema hören (``endpoint``: nur an dieses,
    für den Test). Abgemeldete Geräte werden dabei gelöscht."""
    async with async_session() as session:
        subs = (await session.scalars(select(PushSubscription))).all()
    if endpoint is not None:
        subs = [s for s in subs if s.endpoint == endpoint and s.user_id == user_id]
    else:
        quiet = is_quiet(now or local_now()) and message.topic != "fault"
        subs = [s for s in subs if message.topic in (s.topics or []) and not (quiet and s.quiet_night)]
    if not subs:
        return {"sent": 0, "failed": 0, "errors": []}
    key = await vapid_key()

    def payload(lang: str) -> bytes:
        title, body = message.text(lang)
        return json.dumps({"title": title, "body": body[:400], "url": message.url, "tag": message.topic},
                          ensure_ascii=False).encode()

    async with aiohttp.ClientSession(timeout=_TIMEOUT) as http:
        results = await asyncio.gather(*(_send_checked(http, s, payload(s.lang), key, message.topic) for s in subs))
    gone = [s.id for s, r in zip(subs, results) if r == GONE]
    if gone:
        async with async_session() as session:
            await session.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
            await session.commit()
    errors = [r for r in results if r]
    return {"sent": len(results) - len(errors), "failed": len(errors), "errors": errors}


async def _send_checked(http: aiohttp.ClientSession, sub: PushSubscription, payload: bytes, key: str, topic: str) -> str:
    """Wie ``_send``, aber „gibt es nicht mehr“ muss sich bestätigen: Googles
    Dienst meldet das vereinzelt auch für gültige Geräte. Würde sofort
    gelöscht, käme auf dem Gerät nie wieder etwas an."""
    result = await _send(http, sub, payload, key, topic)
    if result != GONE:
        return result
    await asyncio.sleep(_RETRY_S)
    return await _send(http, sub, payload, key, topic)


async def _send(http: aiohttp.ClientSession, sub: PushSubscription, payload: bytes, key: str, topic: str) -> str:
    """Leer bei Erfolg, sonst die Ursache in einem Satz."""
    host = urlsplit(sub.endpoint).hostname or "Push-Dienst"
    try:
        async with http.post(sub.endpoint, data=webpush.encrypt(payload, sub.p256dh, sub.auth),
                             headers=webpush.headers(sub.endpoint, key, ttl_s=4 * 3600, topic=topic),
                             allow_redirects=False) as resp:
            if resp.status in (404, 410):
                log.info("Push: %s kennt ein Gerät nicht mehr (HTTP %s)", host, resp.status)
                return GONE
            if resp.status < 300:
                return ""
            answer = redact((await resp.text())[:200])
            log.warning("Push abgelehnt von %s: HTTP %s %s", host, resp.status, answer)
            # Mit einem anderen Schlüssel angemeldet (etwa nach dem Einspielen
            # einer Sicherung): Diese Anmeldung kann nie mehr funktionieren
            if resp.status in (400, 401, 403) and "Vapid" in answer and "Mismatch" in answer or \
                    "do not correspond to the credentials" in answer:
                return GONE
            return f"{host} antwortet mit HTTP {resp.status}"
    except Exception as exc:  # noqa: BLE001 – ein Gerät darf die anderen nicht aufhalten
        log.warning("Push fehlgeschlagen (%s): %s", host, redact(f"{type(exc).__name__}: {exc}"))
    return f"{host} vom Server aus nicht erreichbar"


class PushWatcher:
    """Schaut alle 20 s auf den Live-Zustand. Bewusst außerhalb des
    Regelkreises: Ein langsamer Push-Dienst hält so nie die Regelung auf."""

    def __init__(self, loop) -> None:
        self._loop = loop
        self._rules = PushRules()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="push")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _run(self) -> None:
        from ..core.clock import local_tz

        while True:
            await asyncio.sleep(_CHECK_EVERY_S)
            try:
                tariff = self._loop.tariff
                for m in self._rules.check(self._loop.snapshot, asyncio.get_running_loop().time(),
                                           prices=tariff.prices if tariff else [], tz=local_tz()):
                    await broadcast(m)
            except Exception as exc:  # noqa: BLE001 – läuft im Hintergrund weiter
                log.warning("Push-Prüfung fehlgeschlagen: %s", redact(str(exc)))
