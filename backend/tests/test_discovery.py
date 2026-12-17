"""Gerätesuche (3.6): mDNS-Antworten lesen, Netze begrenzen, Merkmale erkennen."""
import asyncio
import struct

from aiohttp import web

from app.services import discovery


def _name(n: str) -> bytes:
    return discovery._encode_name(n)


def _rr(name: str, rtype: int, rdata: bytes) -> bytes:
    return _name(name) + struct.pack("!HHIH", rtype, 1, 120, len(rdata)) + rdata


def test_parse_mdns_shelly_announcement():
    inst = "shellypro3em-a8032ab1._shelly._tcp.local."
    host = "shellypro3em-a8032ab1.local."
    txt = b"".join(bytes([len(e)]) + e for e in (b"gen=2", b"app=Pro3EM"))
    packet = (struct.pack("!HHHHHH", 0, 0x8400, 0, 1, 0, 3)
              + _rr("_shelly._tcp.local.", 12, _name(inst))
              + _rr(inst, 33, struct.pack("!HHH", 0, 0, 80) + _name(host))
              + _rr(inst, 16, txt)
              + _rr(host, 1, bytes([192, 168, 1, 50])))
    found = discovery._found_from_mdns(discovery.parse_mdns(packet))
    assert len(found) == 1
    f = found[0]
    assert f.ip == "192.168.1.50" and f.port == 80 and f.via == "mdns"
    assert f.driver_id == "shelly_3em" and f.config == {"host": "192.168.1.50"}


def test_network_limits():
    assert str(discovery.network_for("192.168.1.23")) == "192.168.1.0/24"
    assert str(discovery.network_for("10.0.0.0/8")) == "10.0.0.0/24"  # nie mehr als 254 Adressen
    assert discovery.network_for("8.8.8.8") is None
    assert discovery.network_for("127.0.0.1") is None
    assert discovery.network_for("169.254.169.254") is None
    assert discovery.network_for("kein-netz") is None


async def test_probe_recognises_shelly_and_fronius(monkeypatch):
    routes = web.RouteTableDef()

    @routes.get("/shelly")
    async def shelly(_):
        return web.json_response({"name": "Heizstab", "model": "SNSW-001P16EU", "gen": 2, "mac": "x"})

    app = web.Application()
    app.add_routes(routes)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    real_open = asyncio.open_connection

    async def fake_open(ip, p):  # Port 80 auf den Testserver umleiten
        return await real_open(ip, port if p == 80 else 1)

    monkeypatch.setattr(discovery.asyncio, "open_connection", fake_open)
    import aiohttp

    class Session(aiohttp.ClientSession):
        def get(self, url, **kw):
            return super().get(url.replace("http://127.0.0.1/", f"http://127.0.0.1:{port}/"), **kw)

    try:
        async with Session(timeout=aiohttp.ClientTimeout(total=2)) as session:
            found = await discovery.probe_host(session, "127.0.0.1")
    finally:
        await runner.cleanup()
    assert [f.driver_id for f in found] == ["shelly_relay_heater"]
    assert found[0].name == "Heizstab" and found[0].config == {"host": "127.0.0.1", "generation": "2"}
