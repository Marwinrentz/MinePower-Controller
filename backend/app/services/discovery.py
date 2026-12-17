"""Geräte im Heimnetz finden (seit 3.6).

Zwei Wege, die sich ergänzen:

* **mDNS/DNS-SD** (Bonjour/Avahi): Geräte, die sich selbst ankündigen –
  Shelly, Home Assistant, Homey, Tasmota, go-e, myPV, Fronius u. a. Das klappt
  nur, wenn der Container das Heimnetz direkt sieht (Unraid: Netzwerk
  ``host`` oder ``br0`` mit eigener IP). Im Standard-Netz ``bridge`` kommen
  Multicast-Pakete nicht an, dann bleibt die Liste leer.
* **Netzwerk-Abfrage:** Das /24-Netz, aus dem die Oberfläche aufgerufen wird
  (oder ein angegebenes), wird nach bekannten Erkennungsmerkmalen abgefragt:
  ``/shelly``, Fronius Solar API, go-e, Tasmota, Daikin, my-PV, Home
  Assistant und offene Modbus-TCP-Ports (Wechselrichter, Wallboxen).
  Funktioniert auch im Bridge-Netz.

Gefunden wird nur, was antwortet; eingerichtet wird nichts. Die Oberfläche
schlägt aus einem Fund einen Treiber und die Adresse vor.

Sicherheit: Nur private IPv4-Netze, höchstens /24 (254 Adressen), feste
kurze Zeitlimits, begrenzte Gleichzeitigkeit. Nur Admins dürfen suchen.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import socket
import struct
import time
from dataclasses import asdict, dataclass, field

import aiohttp

log = logging.getLogger(__name__)

MDNS_ADDR = ("224.0.0.251", 5353)
#: Dienste, nach denen per mDNS gefragt wird → (Treiber-Vorschlag, Bezeichnung)
MDNS_SERVICES: dict[str, tuple[str | None, str]] = {
    "_shelly._tcp.local.": ("shelly_3em", "Shelly"),
    "_http._tcp.local.": (None, "Webgerät"),
    "_home-assistant._tcp.local.": ("ha_meter", "Home Assistant"),
    "_homey._tcp.local.": ("homey_pro", "Homey"),
    "_athom._tcp.local.": ("homey_pro", "Homey"),
    "_mqtt._tcp.local.": (None, "MQTT-Broker"),
    "_modbus._tcp.local.": (None, "Modbus-Gerät"),
}
#: Namensteile in mDNS-Ankündigungen → Treiber
NAME_HINTS: tuple[tuple[str, str, str], ...] = (
    ("shellypro3em", "shelly_3em", "Shelly Pro 3EM"),
    ("shellyem3", "shelly_3em", "Shelly 3EM"),
    ("shelly", "shelly_relay_heater", "Shelly"),
    ("go-echarger", "goe_charger", "go-e Charger"),
    ("go-e", "goe_charger", "go-e Charger"),
    ("wattpilot", "fronius_wattpilot", "Fronius Wattpilot"),
    ("fronius", "fronius_inverter", "Fronius"),
    ("tasmota", "tasmota_meter", "Tasmota"),
    ("acthor", "mypv_acthor", "my-PV AC•THOR"),
    ("elwa", "mypv_acthor", "my-PV ELWA"),
    ("openwb", "openwb_pro", "openWB"),
    ("daikin", "daikin_local", "Daikin"),
    ("homey", "homey_pro", "Homey"),
    ("homeassistant", "ha_meter", "Home Assistant"),
    ("victron", "victron_gx", "Victron GX"),
    ("venus", "victron_gx", "Victron GX"),
)

HTTP_TIMEOUT_S = 1.5
TCP_TIMEOUT_S = 0.8
CONCURRENCY = 64


@dataclass
class Found:
    ip: str
    name: str
    driver_id: str | None = None
    port: int | None = None
    via: str = "scan"            # mdns | scan
    detail: str = ""
    config: dict = field(default_factory=dict)

    def key(self) -> tuple:
        return (self.ip, self.driver_id or self.name)


# ---------------------------------------------------------------- mDNS

def _encode_name(name: str) -> bytes:
    out = b""
    for part in name.rstrip(".").split("."):
        raw = part.encode()
        out += bytes([len(raw)]) + raw
    return out + b"\x00"


def _query(names: list[str]) -> bytes:
    header = struct.pack("!HHHHHH", 0, 0, len(names), 0, 0, 0)
    body = b"".join(_encode_name(n) + struct.pack("!HH", 12, 1) for n in names)  # PTR, IN
    return header + body


def _read_name(data: bytes, offset: int, depth: int = 0) -> tuple[str, int]:
    labels: list[str] = []
    jumped = False
    end = offset
    while offset < len(data) and depth < 20:
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0 == 0xC0:
            pointer = ((length & 0x3F) << 8) | data[offset + 1]
            if not jumped:
                end = offset + 2
            jumped = True
            offset = pointer
            depth += 1
            continue
        labels.append(data[offset + 1:offset + 1 + length].decode("utf-8", "replace"))
        offset += 1 + length
    return ".".join(labels) + ".", (end if jumped else offset)


def parse_mdns(data: bytes) -> dict:
    """Antworten auswerten: PTR (Instanzname), SRV (Port), A (IPv4), TXT."""
    out: dict = {"ptr": [], "srv": {}, "a": {}, "txt": {}}
    try:
        _id, _flags, qd, an, ns, ar = struct.unpack("!HHHHHH", data[:12])
        offset = 12
        for _ in range(qd):
            _, offset = _read_name(data, offset)
            offset += 4
        for _ in range(an + ns + ar):
            name, offset = _read_name(data, offset)
            rtype, _cls, _ttl, rdlen = struct.unpack("!HHIH", data[offset:offset + 10])
            offset += 10
            rdata_at = offset
            offset += rdlen
            if rtype == 12:
                target, _ = _read_name(data, rdata_at)
                out["ptr"].append((name, target))
            elif rtype == 33:
                _prio, _weight, port = struct.unpack("!HHH", data[rdata_at:rdata_at + 6])
                target, _ = _read_name(data, rdata_at + 6)
                out["srv"][name] = (target, port)
            elif rtype == 1 and rdlen == 4:
                out["a"][name] = socket.inet_ntoa(data[rdata_at:rdata_at + 4])
            elif rtype == 16:
                txt: dict[str, str] = {}
                pos = rdata_at
                while pos < rdata_at + rdlen:
                    ln = data[pos]
                    entry = data[pos + 1:pos + 1 + ln].decode("utf-8", "replace")
                    if "=" in entry:
                        k, v = entry.split("=", 1)
                        txt[k.lower()] = v
                    pos += 1 + ln
                out["txt"][name] = txt
    except (struct.error, IndexError):
        pass
    return out


def _hint_for(text: str) -> tuple[str | None, str | None]:
    low = text.lower().replace(" ", "").replace("_", "")
    for needle, driver, label in NAME_HINTS:
        if needle.replace("-", "") in low.replace("-", ""):
            return driver, label
    return None, None


async def browse_mdns(timeout_s: float = 3.0) -> list[Found]:
    """mDNS-Abfrage im lokalen Netz. Leere Liste, wenn Multicast nicht geht."""
    loop = asyncio.get_running_loop()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        sock.setblocking(False)
        sock.bind(("", 0))
    except OSError as exc:
        log.info("mDNS nicht möglich: %s", exc)
        return []
    records: dict = {"ptr": [], "srv": {}, "a": {}, "txt": {}}
    try:
        packet = _query(list(MDNS_SERVICES))
        for _ in range(2):  # UDP kann verloren gehen
            try:
                sock.sendto(packet, MDNS_ADDR)
            except OSError as exc:
                log.info("mDNS-Anfrage nicht gesendet: %s", exc)
                return []
            await asyncio.sleep(0.05)
        deadline = time.monotonic() + timeout_s
        while (left := deadline - time.monotonic()) > 0:
            try:
                data = await asyncio.wait_for(loop.sock_recv(sock, 9000), timeout=left)
            except (asyncio.TimeoutError, OSError):
                break
            parsed = parse_mdns(data)
            records["ptr"] += parsed["ptr"]
            for k in ("srv", "a", "txt"):
                records[k].update(parsed[k])
    finally:
        sock.close()
    return _found_from_mdns(records)


def _found_from_mdns(records: dict) -> list[Found]:
    out: list[Found] = []
    for service, instance in records["ptr"]:
        srv = records["srv"].get(instance)
        if not srv:
            continue
        host, port = srv
        ip = records["a"].get(host)
        if not ip:
            continue
        txt = records["txt"].get(instance, {})
        label = instance.split("._", 1)[0]
        driver, hint = _hint_for(f"{label} {host} {txt.get('app', '')} {txt.get('model', '')}")
        default_driver, kind = MDNS_SERVICES.get(service, (None, "Gerät"))
        driver = driver or default_driver
        out.append(Found(ip=ip, name=label or hint or kind, driver_id=driver, port=port, via="mdns",
                         detail=hint or kind, config=_config_for(driver, ip, port)))
    return out


# ---------------------------------------------------------------- Netzwerk-Abfrage

def _config_for(driver: str | None, ip: str, port: int | None = None) -> dict:
    if driver is None:
        return {"host": ip}
    if driver.startswith("ha_"):
        return {"url": f"http://{ip}:{port or 8123}"}
    return {"host": ip}


async def _get(session: aiohttp.ClientSession, url: str) -> tuple[int, str] | None:
    try:
        async with session.get(url, allow_redirects=False) as resp:
            body = await resp.content.read(16384)
            return resp.status, body.decode("utf-8", "replace")
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
        return None


def _json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


async def _tcp_open(ip: str, port: int) -> bool:
    try:
        _r, w = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=TCP_TIMEOUT_S)
    except (OSError, asyncio.TimeoutError):
        return False
    w.close()
    try:
        await w.wait_closed()
    except OSError:
        pass
    return True


async def probe_host(session: aiohttp.ClientSession, ip: str) -> list[Found]:
    """Ein Gerät nach bekannten Merkmalen fragen."""
    out: list[Found] = []
    http = await _tcp_open(ip, 80)
    if http:
        shelly = await _get(session, f"http://{ip}/shelly")
        data = _json(shelly[1]) if shelly and shelly[0] == 200 else None
        if isinstance(data, dict) and ("mac" in data or "gen" in data or "type" in data):
            model = str(data.get("model") or data.get("type") or data.get("app") or "Shelly")
            gen = data.get("gen") or 1
            meter = "3em" in model.lower() or "em3" in model.lower() or "SPEM-003" in model
            driver = "shelly_3em" if meter else "shelly_relay_heater"
            out.append(Found(ip=ip, name=str(data.get("name") or model), driver_id=driver, port=80,
                             detail=f"Shelly {model} (Gen {gen})",
                             config={"host": ip, "generation": "2" if int(gen) >= 2 else "1"}))
            return out
        fronius = await _get(session, f"http://{ip}/solar_api/GetAPIVersion.cgi")
        if fronius and fronius[0] == 200 and "APIVersion" in fronius[1]:
            out.append(Found(ip=ip, name="Fronius Wechselrichter", driver_id="fronius_inverter", port=80,
                             detail="Fronius Solar API", config={"host": ip}))
            out.append(Found(ip=ip, name="Fronius Smart Meter", driver_id="fronius_meter", port=80,
                             detail="Zähler am Fronius-Wechselrichter", config={"host": ip}))
            return out
        goe = await _get(session, f"http://{ip}/api/status?filter=sse,fwv,typ")
        data = _json(goe[1]) if goe and goe[0] == 200 else None
        if isinstance(data, dict) and "sse" in data:
            out.append(Found(ip=ip, name=f"go-e Charger {data.get('sse')}", driver_id="goe_charger", port=80,
                             detail=f"Firmware {data.get('fwv', '?')}", config={"host": ip}))
            return out
        daikin = await _get(session, f"http://{ip}/common/basic_info")
        if daikin and daikin[0] == 200 and daikin[1].startswith("ret=OK"):
            fields = dict(p.split("=", 1) for p in daikin[1].split(",") if "=" in p)
            from urllib.parse import unquote

            name = unquote(fields.get("name", "")) or "Daikin"
            out.append(Found(ip=ip, name=name, driver_id="daikin_local", port=80,
                             detail="Daikin WLAN-Adapter", config={"host": ip}))
            return out
        mypv = await _get(session, f"http://{ip}/data.jsn")
        data = _json(mypv[1]) if mypv and mypv[0] == 200 else None
        if isinstance(data, dict) and ("power_elwa2" in data or "device" in data or "fwversion" in data):
            out.append(Found(ip=ip, name=str(data.get("device") or "my-PV"), driver_id="mypv_acthor", port=80,
                             detail="my-PV", config={"host": ip}))
            return out
        tasmota = await _get(session, f"http://{ip}/cm?cmnd=Status%200")
        data = _json(tasmota[1]) if tasmota and tasmota[0] == 200 else None
        if isinstance(data, dict) and "Status" in data:
            name = (data.get("Status") or {}).get("DeviceName") or "Tasmota"
            sns = json.dumps(data.get("StatusSNS") or {})
            driver = "tasmota_meter" if any(k in sns for k in ("SML", "Power_curr", "MT", "E320")) \
                else "tasmota_relay_heater"
            out.append(Found(ip=ip, name=str(name), driver_id=driver, port=80, detail="Tasmota",
                             config={"host": ip}))
            return out
    if await _tcp_open(ip, 8123):
        ha = await _get(session, f"http://{ip}:8123/manifest.json")
        if ha and "Home Assistant" in ha[1]:
            out.append(Found(ip=ip, name="Home Assistant", driver_id="ha_meter", port=8123,
                             detail="Home Assistant", config={"url": f"http://{ip}:8123"}))
    if await _tcp_open(ip, 502):
        out.append(Found(ip=ip, name=f"Modbus-TCP-Gerät {ip}", driver_id=None, port=502,
                         detail="Modbus TCP offen (Wechselrichter, Speicher oder Wallbox) – Hersteller wählen",
                         config={"host": ip, "port": 502}))
    return out


def network_for(value: str) -> ipaddress.IPv4Network | None:
    """Privates /24-Netz zu einer IP oder Netzangabe, sonst None."""
    try:
        if "/" in value:
            net = ipaddress.ip_network(value, strict=False)
        else:
            net = ipaddress.ip_network(f"{value}/24", strict=False)
    except ValueError:
        return None
    if not isinstance(net, ipaddress.IPv4Network) or not net.is_private or net.is_loopback:
        return None
    if net.prefixlen < 24:
        net = ipaddress.ip_network(f"{net.network_address}/24", strict=False)
    if net.network_address.is_link_local:
        return None
    return net


def _own_networks() -> list[ipaddress.IPv4Network]:
    """Netze, in denen der Container selbst eine Adresse hat (ohne Docker-
    interne 172.16/12-Bridges, die nur den Container selbst enthalten)."""
    nets: list[ipaddress.IPv4Network] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))  # kein Paket, nur Routenwahl
        ip = s.getsockname()[0]
        s.close()
        net = network_for(ip)
        if net and not net.subnet_of(ipaddress.ip_network("172.16.0.0/12")):
            nets.append(net)
    except OSError:
        pass
    return nets


async def scan(networks: list[ipaddress.IPv4Network], skip: set[str] | None = None) -> list[Found]:
    skip = skip or set()
    sem = asyncio.Semaphore(CONCURRENCY)
    timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_S)
    out: list[Found] = []
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async def one(ip: str) -> None:
            async with sem:
                try:
                    out.extend(await probe_host(session, ip))
                except Exception as exc:  # noqa: BLE001 – ein Gerät darf die Suche nicht abbrechen
                    log.debug("Suche %s: %s", ip, exc)

        hosts = [str(h) for net in networks for h in net.hosts() if str(h) not in skip]
        await asyncio.gather(*(one(ip) for ip in hosts))
    return out


async def discover(hint: str | None = None, configured: set[str] | None = None) -> dict:
    """mDNS und Netzwerk-Abfrage zusammen. ``hint``: IP oder Netz, aus dem die
    Oberfläche aufgerufen wurde (Host-Kopfzeile) bzw. vom Nutzer angegeben."""
    networks: list[ipaddress.IPv4Network] = []
    if hint:
        net = network_for(hint)
        if net:
            networks.append(net)
    for net in _own_networks():
        if net not in networks:
            networks.append(net)
    started = time.monotonic()
    mdns_task = asyncio.create_task(browse_mdns())
    scanned = await scan(networks[:2]) if networks else []
    found_mdns = await mdns_task
    merged: dict[tuple, Found] = {}
    for item in scanned + found_mdns:  # Netzwerk-Abfrage zuerst: genauere Treiberwahl
        merged.setdefault(item.key(), item)
    configured = configured or set()
    items = []
    for f in sorted(merged.values(), key=lambda f: tuple(int(p) for p in f.ip.split("."))):
        d = asdict(f)
        d["configured"] = f.ip in configured
        items.append(d)
    return {"devices": items, "networks": [str(n) for n in networks[:2]], "mdns": bool(found_mdns),
            "seconds": round(time.monotonic() - started, 1)}
