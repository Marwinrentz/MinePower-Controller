"""Push-Mitteilungen: Geräte an- und abmelden, Themen wählen, testen.

Jedes Konto verwaltet nur die eigenen Geräte. Auch „Nur lesen“ darf sich
anmelden: Eine Mitteilung ändert nichts an der Anlage.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import webpush
from ..db import get_db
from ..models import PushSubscription, User
from ..security import get_current_user
from ..services import push

router = APIRouter(prefix="/api/push", tags=["push"])

#: Genug für jede Familie, zu wenig zum Vollmüllen der Datenbank
MAX_PER_USER = 20


class Keys(BaseModel):
    p256dh: str = Field(max_length=120)
    auth: str = Field(max_length=60)


class SubscribeIn(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: Keys
    topics: list[Literal["price", "car", "battery", "surplus", "fault"]] = Field(max_length=10)
    quiet_night: bool = True
    lang: Literal["de", "en"] = "de"


class EndpointIn(BaseModel):
    endpoint: str = Field(max_length=1000)


@router.get("/key")
async def key(user: User = Depends(get_current_user)):
    return {"key": webpush.public_key(await push.vapid_key())}


async def _own(db: AsyncSession, user: User, endpoint: str) -> PushSubscription | None:
    return await db.scalar(select(PushSubscription).where(
        PushSubscription.endpoint == endpoint, PushSubscription.user_id == user.id))


@router.post("/state")
async def state(body: EndpointIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Einstellungen dieses Geräts. POST, weil die Adresse geheim ist und
    nicht im Zugriffsprotokoll stehen soll."""
    row = await _own(db, user, body.endpoint)
    return {"subscribed": row is not None, "topics": row.topics if row else [],
            "quiet_night": row.quiet_night if row else True}


@router.put("/subscription")
async def subscribe(body: SubscribeIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if not webpush.allowed_endpoint(body.endpoint):
        raise HTTPException(422, "Unbekannter Push-Dienst")
    if not webpush.valid_subscription_keys(body.keys.p256dh, body.keys.auth):
        raise HTTPException(422, "Ungültige Schlüssel")
    row = await db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if row is None:
        count = await db.scalar(select(func.count(PushSubscription.id)).where(PushSubscription.user_id == user.id))
        if (count or 0) >= MAX_PER_USER:
            raise HTTPException(status.HTTP_409_CONFLICT, "Zu viele Geräte angemeldet")
        row = PushSubscription(endpoint=body.endpoint)
        db.add(row)
    # Dasselbe Gerät mit anderem Konto: gehört ab jetzt diesem
    row.user_id = user.id
    row.p256dh, row.auth = body.keys.p256dh, body.keys.auth
    row.topics = [t for t in push.TOPICS if t in body.topics]
    row.quiet_night, row.lang = body.quiet_night, body.lang
    await db.commit()
    return {"subscribed": True, "topics": row.topics, "quiet_night": row.quiet_night}


@router.post("/unsubscribe")
async def unsubscribe(body: EndpointIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = await _own(db, user, body.endpoint)
    if row is not None:
        await db.delete(row)
        await db.commit()
    return {"subscribed": False}


@router.post("/test")
async def test(body: EndpointIn, user: User = Depends(get_current_user)):
    result = await push.broadcast(push.Message("test", "MinePower", "Push funktioniert auf diesem Gerät",
                                               en=("MinePower", "Push works on this device")),
                                  user_id=user.id, endpoint=body.endpoint)
    if not result["sent"]:
        # Die Ursache mitgeben: „ging nicht“ hilft bei der Suche niemandem
        why = result["errors"][0] if result["errors"] else "Gerät nicht angemeldet, Push aus- und wieder einschalten"
        # 410: Die App holt sich daraufhin selbst eine neue Anmeldung
        code = status.HTTP_502_BAD_GATEWAY if result["errors"] and why != push.GONE else status.HTTP_410_GONE
        raise HTTPException(code, f"Push nicht zugestellt: {why}")
    return {"sent": result["sent"], "failed": result["failed"]}
