"""Web Push ohne Zusatzpaket: Verschlüsselung und Absendernachweis.

* Inhalt: RFC 8291 (ECDH P-256, HKDF, AES-128-GCM). Der Push-Dienst (Apple,
  Google, Mozilla, Microsoft) stellt nur zu und kann nichts mitlesen.
* Absender: RFC 8292 (VAPID). Ein signiertes Token zeigt dem Dienst, dass die
  Nachricht von dem Server kommt, bei dem sich das Gerät angemeldet hat.
"""
from __future__ import annotations

import base64
import os
import time
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

#: Nur diese Dienste stellen Browsern zu. Die Adresse kommt vom Client; ohne
#: die Liste könnte ein Konto den Server beliebige Ziele aufrufen lassen.
PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com")
PUSH_SUFFIXES = (".push.apple.com", ".notify.windows.com", ".push.services.mozilla.com")

_CONTACT = "https://github.com/Marwinrentz/MinePower-Controller"
_RECORD_SIZE = 4096
#: Was nach Kopf (86), Trennbyte und Prüfsumme (16) in einen Datensatz passt
MAX_PAYLOAD = _RECORD_SIZE - 86 - 17


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def allowed_endpoint(url: str) -> bool:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return (parts.scheme == "https" and port in (None, 443) and not parts.username and not parts.password
            and (host in PUSH_HOSTS or host.endswith(PUSH_SUFFIXES)))


def new_key() -> str:
    """Neuer Absenderschlüssel (privat, base64url)."""
    return b64(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big"))


def _private(key: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(unb64(key), "big"), ec.SECP256R1())


def _point(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def public_key(key: str) -> str:
    """Öffentlicher Teil, den der Browser bei der Anmeldung verlangt."""
    return b64(_point(_private(key).public_key()))


def valid_subscription_keys(p256dh: str, auth: str) -> bool:
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(p256dh))
        return len(unb64(auth)) == 16
    except (ValueError, TypeError):
        return False


def _hkdf(salt: bytes, material: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(material)


def encrypt(payload: bytes, p256dh: str, auth: str, *, _key: ec.EllipticCurvePrivateKey | None = None,
            _salt: bytes | None = None) -> bytes:
    """Inhalt für ein Gerät verschlüsseln (Content-Encoding: aes128gcm).
    Schlüssel und Salz sind je Nachricht neu; Tests geben sie vor."""
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("Mitteilung zu lang")
    ua_public = unb64(p256dh)
    key = _key or ec.generate_private_key(ec.SECP256R1())
    salt = _salt or os.urandom(16)
    as_public = _point(key.public_key())
    shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public))
    ikm = _hkdf(unb64(auth), shared, b"WebPush: info\0" + ua_public + as_public, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\0", 12)
    header = salt + _RECORD_SIZE.to_bytes(4, "big") + bytes([len(as_public)]) + as_public
    return header + AESGCM(cek).encrypt(nonce, payload + b"\x02", None)


def headers(endpoint: str, key: str, *, ttl_s: int, topic: str | None = None, urgency: str = "normal") -> dict[str, str]:
    parts = urlsplit(endpoint)
    token = jwt.encode({"aud": f"{parts.scheme}://{parts.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": _CONTACT},
                       _private(key), algorithm="ES256")
    out = {"Authorization": f"vapid t={token}, k={public_key(key)}", "Content-Encoding": "aes128gcm",
           "Content-Type": "application/octet-stream", "TTL": str(ttl_s), "Urgency": urgency}
    if topic:
        # Liegt eine ältere Mitteilung zum selben Thema noch beim Dienst, ersetzt diese sie
        out["Topic"] = topic
    return out
