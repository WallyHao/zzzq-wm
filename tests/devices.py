"""Use in-memory device replies only. No radio access or system bus needed."""
import asyncio
import tempfile
from pathlib import Path

import language
import radios
import usage


async def check():
    assert language.label(["keyboard-us", "", "", "", "", "en"]) == "EN"
    assert language.label(["rime", "", "", "", "ㄓ", "zh"]) == "中"
    assert language.label(["rime", "", "", "", "A", "zh"]) == "EN"

    seen = []
    async def ask(title):
        seen.append(title)
        return "x" * 8

    async def get(path, iface, prop):
        return {"State": 100, "ActiveAccessPoint": "/ap"}[prop]

    async def call(path, iface, method, sig="", *args):
        seen.append(method)
        if method == "AddAndActivateConnection2":
            assert args[0]["802-11-wireless-security"]["psk"].value == "x" * 8
            assert args[-1]["persist"].value == "volatile"
            return "/new"
        if method == "ActivateConnection":
            return "/active"
        if method == "GetManagedObjects":
            return {"/adapter": {radios.ADAPTER: {"Powered": True}},
                    "/speaker": {radios.DEVICE: dict(Alias="Speaker", Connected=False,
                                                    Paired=False, Adapter="/adapter")}}

    target = dict(connected=False, ssid=b"Example", profile=None, path="/ap", security="WPA")
    await radios.wifi_connect(call, get, "/device", target, ask)
    assert seen == ["Wi-Fi password", "AddAndActivateConnection2", "Save"]
    seen.clear()
    target["profile"] = "/saved"
    await radios.wifi_connect(call, get, "/device", target, ask)
    assert seen == ["ActivateConnection"]
    enabled, rows = await radios.bluetooth(call, "list", None, ask)
    assert enabled and rows[0][0] == "Speaker"
    await radios.bluetooth(call, "connect", rows[0][1][1], ask)
    assert seen[-5:] == ["RegisterAgent", "Pair", "Get", "Connect", "GetManagedObjects"]


with tempfile.TemporaryDirectory() as root:
    usage.database = Path(root) / "counts"
    entries = [("A", ("terminal", "foot")), ("B", ("app", ("/app/b.desktop", "", "")))]
    usage.record(entries[1][1])
    assert usage.ranked(entries)[0][0] == "B"
asyncio.run(check())


async def check_agent():
    from dbus_fast import Message
    from types import SimpleNamespace

    sent = []
    async def ask(title, confirm=False):
        if confirm:
            assert "123456" in title
            return ""
        return "012345"

    bus = SimpleNamespace(connected=True, send=sent.append)
    handler = radios.agent(bus, ":1.5", "/example", SimpleNamespace(ask=ask))
    for method, sig, args, result in (
        ("RequestPinCode", "o", [], ["012345"]),
        ("RequestPasskey", "o", [], [12345]),
        ("RequestConfirmation", "ou", [123456], []),
    ):
        msg = Message(sender=":1.5", serial=9, path=radios.AGENT, interface="org.bluez.Agent1",
                      member=method, signature=sig, body=["/example", *args])
        assert handler(msg)
        await asyncio.sleep(0)
        assert sent.pop().body == result
        msg.sender = ":1.7"
        assert not handler(msg)


asyncio.run(check_agent())
