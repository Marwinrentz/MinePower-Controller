"""Push-Mitteilungen: Verschlüsselung nach Norm, Regeln, Anmeldung, Versand."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from app import startup
from app.core import webpush
from app.db import Base, async_session, engine
from app.models import PushSubscription, Setting, User
from app.security import create_token, hash_password
from app.services import push
from app.services.notifications import push_text

from .asgi import request

# Beispiel aus RFC 8291, Abschnitt 5 und Anhang A
UA_PUBLIC = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
AS_PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
AS_PUBLIC = "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8"
SALT = "DGv6ra1nlYgDCS1FRnbzlw"
HEADER = "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8"
CIPHER = "8pfeW0KbunFT06SuDKoJH9Ql87S1QUrdirN6GcG7sFz1y1sqLgVi1VhjVkHsUoEsbI_0LpXMuGvnzQ"

APPLE = "https://web.push.apple.com/abc"
NOW = datetime(2026, 12, 23, 12, 5, tzinfo=timezone.utc)
NOON = datetime(2026, 12, 23, 12, 0)


def test_encryption_matches_the_standard():
    out = webpush.encrypt(b"When I grow up, I want to be a watermelon", UA_PUBLIC, AUTH,
                          _key=webpush._private(AS_PRIVATE), _salt=webpush.unb64(SALT))
    assert out == webpush.unb64(HEADER) + webpush.unb64(CIPHER)
    assert webpush.public_key(AS_PRIVATE) == AS_PUBLIC


def test_sender_token_is_signed_for_the_push_service():
    key = webpush.new_key()
    head = webpush.headers(APPLE, key, ttl_s=60, topic="price")
    token = head["Authorization"].split("t=")[1].split(",")[0]
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), webpush.unb64(webpush.public_key(key)))
    claims = jwt.decode(token, public, algorithms=["ES256"], audience="https://web.push.apple.com")
    assert claims["sub"].startswith("https://") and head["Topic"] == "price"


@pytest.mark.parametrize("url,ok", [
    (APPLE, True), ("https://fcm.googleapis.com/fcm/send/x", True), ("https://wns2-am3p.notify.windows.com/w/?t=1", True),
    ("http://web.push.apple.com/abc", False), ("https://192.168.1.1/x", False), ("https://evilpush.apple.com.example/x", False),
    ("https://fcm.googleapis.com:8443/x", False), ("https://a@fcm.googleapis.com/x", False), ("https://fcm.googleapis.com:x/", False),
])
def test_only_known_push_services(url, ok):
    assert webpush.allowed_endpoint(url) is ok


# ---------------------------------------------------------------- Regeln

def snap(**kw):
    return {"price_ct": 30.0, "price_cheap": False, "price_limit_ct": 20.0, "waste_w": 0.0, "battery": {"soc": 50}, **kw}


def test_price_message_only_on_the_change():
    r = push.PushRules()
    prices = [(NOW.replace(minute=0) + timedelta(hours=h), p) for h, p in enumerate((15, 14, 30))]
    cheap = snap(price_ct=15.0, price_cheap=True)
    assert r.check(cheap, 0) == []                                   # schon günstig beim Start: still
    assert r.check(snap(), 10_000) == []
    m, = r.check(cheap, 20_000, prices=prices, now=NOW, tz=timezone.utc)
    assert (m.topic, m.title, m.body) == ("price", "Strom ist jetzt günstig", "15,0 ct/kWh, bis 14:00 Uhr")
    assert r.check(cheap, 20_020) == []
    assert r.check(snap(price_ct=None, price_cheap=None), 20_040) == []   # Preisdienst kurz weg
    assert r.check(cheap, 20_060) == []


def test_negative_price_and_flapping():
    r = push.PushRules()
    r.check(snap(), 0)
    assert r.check(snap(price_ct=-1.2, price_cheap=True), 10_000)[0].title == "Strompreis ist negativ"
    r.check(snap(), 10_020)
    assert r.check(snap(price_ct=19.9, price_cheap=True), 10_040) == []   # pendelt um die Grenze


def test_battery_full_once_until_it_was_used():
    r = push.PushRules()
    seen = [len(r.check(snap(battery={"soc": s}), i * 4000)) for i, s in enumerate((100, 95, 100, 80, 98, 99, 100))]
    assert seen == [0, 0, 0, 0, 0, 1, 0]
    assert r.check(snap(battery=None), 99_999) == []


def test_surplus_needs_ten_minutes():
    r = push.PushRules()
    busy = snap(waste_w=2300.0)
    assert r.check(busy, 0) == [] and r.check(busy, 590) == []
    assert r.check(busy, 610)[0].body == "2,3 kW gehen gerade ins Netz"
    assert r.check(busy, 5000) == []
    r.check(snap(), 6000)
    r.check(busy, 6100)
    assert r.check(busy, 7000) == []                                 # frühestens nach vier Stunden wieder


def test_lock_screen_text():
    assert push_text("⚠️ Wallbox ist offline: Timeout", "fault") == ("Wallbox ist offline", "Timeout")
    assert push_text("✅ Wallbox ist wieder online", "fault") == ("MinePower", "Wallbox ist wieder online")
    assert push_text("🔋 Ladung beendet an Tesla: 12.4 kWh", "car") == ("Ladung beendet an Tesla", "12.4 kWh")


# ---------------------------------------------------------------- API und Versand

@pytest.fixture
async def users():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await startup.init_db()
    async with async_session() as db:
        rows = [User(email=f"{n}@example.com", name=n, password_hash=hash_password("geheim123"), role=r)
                for n, r in (("anna", "admin"), ("ben", "readonly"))]
        db.add_all(rows)
        await db.commit()
        return {u.name: create_token(u) for u in rows}


def sub(endpoint=APPLE, topics=("price", "fault"), quiet=True):
    return {"endpoint": endpoint, "keys": {"p256dh": UA_PUBLIC, "auth": AUTH}, "topics": list(topics), "quiet_night": quiet}


class FakePush:
    """Ersatz für aiohttp: merkt sich Aufrufe, antwortet mit festem Status."""

    def __init__(self, monkeypatch, status=201):
        self.calls, self.status = [], status
        outer = self

        class Resp:
            def __init__(self):
                # Eine Liste steht für aufeinanderfolgende Antworten
                self.status = outer.status.pop(0) if isinstance(outer.status, list) else outer.status

            async def text(self): return "nein"
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False

        class Session:
            def __init__(self, **kw): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            def post(self, url, **kw):
                outer.calls.append((url, kw))
                return Resp()

        monkeypatch.setattr(push.aiohttp, "ClientSession", Session)
        monkeypatch.setattr(push, "_RETRY_S", 0)


async def test_subscribe_change_and_leave(users):
    assert (await request("GET", "/api/push/key"))[0] in (401, 403)
    status, _, body = await request("GET", "/api/push/key", token=users["ben"])
    assert status == 200 and len(webpush.unb64(body["key"])) == 65
    assert (await request("GET", "/api/push/key", token=users["anna"]))[2] == body      # Schlüssel bleibt
    status, _, body = await request("PUT", "/api/push/subscription", token=users["ben"], body=sub())
    assert status == 200 and body["topics"] == ["price", "fault"]
    await request("PUT", "/api/push/subscription", token=users["ben"], body=sub(topics=["car"], quiet=False))
    state = (await request("POST", "/api/push/state", token=users["ben"], body={"endpoint": APPLE}))[2]
    assert state == {"subscribed": True, "topics": ["car"], "quiet_night": False}
    # Fremde Konten sehen und löschen es nicht
    assert not (await request("POST", "/api/push/state", token=users["anna"], body={"endpoint": APPLE}))[2]["subscribed"]
    await request("POST", "/api/push/unsubscribe", token=users["anna"], body={"endpoint": APPLE})
    async with async_session() as db:
        assert len((await db.scalars(select(PushSubscription))).all()) == 1
    await request("POST", "/api/push/unsubscribe", token=users["ben"], body={"endpoint": APPLE})
    assert not (await request("POST", "/api/push/state", token=users["ben"], body={"endpoint": APPLE}))[2]["subscribed"]


async def test_bad_subscriptions_are_refused(users):
    put = lambda b: request("PUT", "/api/push/subscription", token=users["anna"], body=b)  # noqa: E731
    assert (await put(sub("https://192.168.178.1/admin")))[0] == 422
    assert (await put({**sub(), "keys": {"p256dh": "AAAA", "auth": AUTH}}))[0] == 422
    assert (await put(sub(topics=["quatsch"])))[0] == 422


async def test_key_is_internal(users):
    await push.vapid_key()
    async with async_session() as db:
        secret = (await db.get(Setting, "system")).value["push_key"]
    for path in ("/api/settings", "/api/system/export"):
        status, _, body = await request("GET", path, token=users["anna"])
        assert status == 200 and secret not in json.dumps(body)


async def test_broadcast_by_topic_night_and_gone(users, monkeypatch):
    await request("PUT", "/api/push/subscription", token=users["anna"], body=sub())
    await request("PUT", "/api/push/subscription", token=users["ben"], body=sub(APPLE + "2", quiet=False))
    fake = FakePush(monkeypatch)
    price, night = push.Message("price", "t", "b"), NOON.replace(hour=2)
    assert await push.broadcast(price, now=NOON) == {"sent": 2, "failed": 0, "errors": []}
    assert await push.broadcast(push.Message("car", "t", "b"), now=NOON) == {"sent": 0, "failed": 0, "errors": []}
    assert (await push.broadcast(price, now=night))["sent"] == 1
    assert (await push.broadcast(push.Message("fault", "t", "b"), now=night))["sent"] == 2
    assert all(kw["allow_redirects"] is False and b"watermelon" not in kw["data"] for _, kw in fake.calls)
    fake.status = 410
    assert await push.broadcast(price, now=NOON) == {"sent": 0, "failed": 2, "errors": [push.GONE] * 2}
    async with async_session() as db:
        assert (await db.scalars(select(PushSubscription))).all() == []


async def test_test_button_reaches_only_this_device(users, monkeypatch):
    await request("PUT", "/api/push/subscription", token=users["anna"], body=sub(topics=[]))
    await request("PUT", "/api/push/subscription", token=users["ben"], body=sub(APPLE + "2"))
    fake = FakePush(monkeypatch)
    assert (await request("POST", "/api/push/test", token=users["anna"], body={"endpoint": APPLE}))[0] == 200
    assert [u for u, _ in fake.calls] == [APPLE]
    assert (await request("POST", "/api/push/test", token=users["anna"], body={"endpoint": APPLE + "2"}))[0] == 410


async def test_message_in_the_language_of_the_device(users, monkeypatch):
    await request("PUT", "/api/push/subscription", token=users["anna"], body={**sub(), "lang": "en"})
    await request("PUT", "/api/push/subscription", token=users["ben"], body=sub(APPLE + "2"))
    FakePush(monkeypatch)
    seen = []
    monkeypatch.setattr(webpush, "encrypt", lambda payload, *_: seen.append(json.loads(payload)) or b"")
    await push.broadcast(push.Message("price", "Strom ist jetzt günstig", "15,0 ct", en=("Power is cheap now", "15.0 ct")), now=NOON)
    assert sorted(x["title"] for x in seen) == ["Power is cheap now", "Strom ist jetzt günstig"]


async def test_failed_test_names_the_cause(users, monkeypatch):
    await request("PUT", "/api/push/subscription", token=users["anna"], body=sub())
    fake = FakePush(monkeypatch, status=403)
    status, _, body = await request("POST", "/api/push/test", token=users["anna"], body={"endpoint": APPLE})
    assert status == 502 and body["detail"] == "Push nicht zugestellt: web.push.apple.com antwortet mit HTTP 403"
    fake.status = 201
    assert (await request("POST", "/api/push/test", token=users["anna"], body={"endpoint": APPLE}))[0] == 200


async def test_subscription_with_an_old_key_is_dropped(users, monkeypatch):
    await request("PUT", "/api/push/subscription", token=users["anna"], body=sub())
    FakePush(monkeypatch, status=400)
    monkeypatch.setattr(push, "redact", lambda _: '{"reason":"VapidPkHashMismatch"}')
    assert (await push.broadcast(push.Message("price", "t", "b"), now=NOON))["errors"] == [push.GONE]
    async with async_session() as db:
        assert (await db.scalars(select(PushSubscription))).all() == []


async def test_one_hiccup_of_the_push_service_does_not_unsubscribe(users, monkeypatch):
    await request("PUT", "/api/push/subscription", token=users["anna"], body=sub())
    fake = FakePush(monkeypatch, status=[410, 201])
    assert (await push.broadcast(push.Message("price", "t", "b"), now=NOON))["sent"] == 1
    assert len(fake.calls) == 2
    async with async_session() as db:
        assert len((await db.scalars(select(PushSubscription))).all()) == 1
