"""On-demand NetworkManager and BlueZ clients. One bus per operation."""
import asyncio
from contextlib import suppress

from dbus_fast import Message, Variant, unpack_variants
from dbus_fast.aio import MessageBus
from dbus_fast.constants import BusType, MessageType

from settings import preview

NM = "org.freedesktop.NetworkManager"
ROOT = "/org/freedesktop/NetworkManager"
WIFI = NM + ".Device.Wireless"
BT = "org.bluez"
ADAPTER = BT + ".Adapter1"
DEVICE = BT + ".Device1"
PROPS = "org.freedesktop.DBus.Properties"
AGENT = "/zzzq/agent"


class Failed(Exception):
    pass


async def request(bus, service, path, interface, member, signature="", *args):
    reply = await bus.call(Message(destination=service, path=path, interface=interface,
                                   member=member, signature=signature, body=list(args)))
    if reply.message_type == MessageType.ERROR:
        raise Failed(reply.error_name)
    return unpack_variants(reply.body)[0] if reply.body else None


async def network(call, op, target, ask):
    async def get(path, iface, prop):
        return await call(path, PROPS, "Get", "ss", iface, prop)

    enabled = await get(ROOT, NM, "WirelessEnabled")
    if op == "power":
        await call(ROOT, PROPS, "Set", "ssv", NM, "WirelessEnabled", Variant("b", not enabled))
        enabled = not enabled
    if not enabled:
        return False, []
    for dev in await call(ROOT, NM, "GetDevices"):
        if await get(dev, NM + ".Device", "DeviceType") == 2:
            break
    else:
        raise Failed("No Wi-Fi adapter")
    if op == "connect":
        await wifi_connect(call, get, dev, target, ask)
    if op in ("scan", "power"):
        last = await get(dev, WIFI, "LastScan")
        with suppress(Failed):  # NetworkManager rate-limits repeated requests.
            await call(dev, WIFI, "RequestScan", "a{sv}", {})
            for _ in range(24):
                await asyncio.sleep(.25)
                if last != await get(dev, WIFI, "LastScan"):
                    break
    active = await get(dev, WIFI, "ActiveAccessPoint")
    profiles = {}
    for profile in await get(dev, NM + ".Device", "AvailableConnections"):
        with suppress(Failed):
            config = await call(profile, NM + ".Settings.Connection", "GetSettings")
            if wifi := config.get("802-11-wireless"):
                profiles[bytes(wifi["ssid"])] = profile
    aps = {}
    for path in await call(dev, WIFI, "GetAccessPoints"):
        with suppress(Failed):
            props = await call(path, PROPS, "GetAll", "s", NM + ".AccessPoint")
            ssid = bytes(props["Ssid"])
            if not ssid:
                continue
            rank = (path == active, props["Strength"])
            if ssid in aps and rank <= aps[ssid][0]:
                continue
            flags = props["WpaFlags"] | props["RsnFlags"]
            security = ("WPA" if flags & 256 else "SAE" if flags & 1024 else
                        "Enterprise" if flags & 512 else "OWE" if flags & 6144 else
                        "WEP" if props["Flags"] & 1 else "Open")
            aps[ssid] = rank, dict(path=path, ssid=ssid, profile=profiles.get(ssid),
                                   security=security, connected=rank[0],
                                   info="Connected" if rank[0] else f"{security}   {rank[1]}%")
    return True, [(t["ssid"].decode(errors="replace"), ("connect", t))
                  for _, t in sorted(aps.values(), key=lambda v: v[0], reverse=True)]


async def wifi_connect(call, get, dev, target, ask):
    path, profile = target["path"], target["profile"]
    if target["connected"]:
        await call(dev, NM + ".Device", "Disconnect")
        return
    if profile and not target.get("retry"):
        connection = await call(ROOT, NM, "ActivateConnection", "ooo", profile, dev, path)
    else:
        kind = target["security"]
        if kind in ("Enterprise", "WEP"):
            raise Failed("Set up a network profile first")
        config = {"802-11-wireless": {"ssid": Variant("ay", target["ssid"])}}
        if kind != "Open":
            security = {"key-mgmt": Variant("s", {"SAE": "sae", "OWE": "owe"}.get(kind, "wpa-psk"))}
            if kind != "OWE":
                security["psk"] = Variant("s", await ask("Wi-Fi password"))
            config["802-11-wireless-security"] = security
        # Keep the password off argv, stdout, the query string and disk in ZZZQ.
        # Save only once activation succeeds. A bad password must not
        # become a persistent auto-connect profile.
        created = await call(ROOT, NM, "AddAndActivateConnection2", "a{sa{sv}}ooa{sv}",
                             config, dev, path, {"persist": Variant("s", "volatile")})
        connection = None
    for _ in range(80):
        await asyncio.sleep(.4)
        state = await get(dev, NM + ".Device", "State")
        if state == 100 and await get(dev, WIFI, "ActiveAccessPoint") == path:
            if not connection:
                await call(created, NM + ".Settings.Connection", "Save")
            return
        if state == 120 or (connection and await get(connection, NM + ".Connection.Active", "State") >= 3):
            break
    raise Failed("Connection failed")


async def bluetooth(call, op, target, ask):
    async def objects():
        return await call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")

    devices = await objects()
    adapter = next((p for p, obj in devices.items() if ADAPTER in obj), None)
    if not adapter:
        raise Failed("No Bluetooth adapter")
    enabled = devices[adapter][ADAPTER]["Powered"]
    if op == "power":
        await call(adapter, PROPS, "Set", "ssv", ADAPTER, "Powered", Variant("b", not enabled))
        enabled = not enabled
    if not enabled:
        return False, []
    if op in ("scan", "power"):
        await call(adapter, ADAPTER, "StartDiscovery")
        await asyncio.sleep(5)
        await call(adapter, ADAPTER, "StopDiscovery")
    if op == "connect":
        path = target["path"]
        if target["connected"]:
            await call(path, DEVICE, "Disconnect")
        else:
            if not target["paired"]:
                await call("/org/bluez", BT + ".AgentManager1", "RegisterAgent",
                           "os", AGENT, "KeyboardDisplay")
                await call(path, DEVICE, "Pair")
            if not await call(path, PROPS, "Get", "ss", DEVICE, "Connected"):
                await call(path, DEVICE, "Connect")
    if op != "list":
        devices = await objects()
    rows = []
    for path, obj in devices.items():
        props = obj.get(DEVICE)
        if not props or props["Adapter"] != adapter:
            continue
        connected, paired = props["Connected"], props["Paired"]
        info = "Connected" if connected else "Paired" if paired else "Pair"
        rows.append((props["Alias"], ("connect", dict(path=path, connected=connected,
                                                      paired=paired, info=info))))
    rows.sort(key=lambda row: (not row[1][1]["connected"], not row[1][1]["paired"], row[0]))
    return True, rows


async def operate(view, op, target):
    if preview and op != "list":
        return
    wifi = view.mode == "network"
    service = NM if wifi else BT
    view.loading = True
    view.notice = {"scan": "Scanning…", "connect": "Working…"}.get(op, "Loading…")
    view.draw()
    bus = None
    try:
        async with asyncio.timeout(100):
            bus = await MessageBus(bus_type=BusType.SYSTEM).connect()

            async def call(*args):
                return await request(bus, service, *args)

            if not wifi and op == "connect":
                owner = await request(bus, "org.freedesktop.DBus", "/org/freedesktop/DBus",
                                      "org.freedesktop.DBus", "GetNameOwner", "s", BT)
                bus.add_message_handler(agent(bus, owner, target["path"], view))
            provider = network if wifi else bluetooth
            if op == "scan":
                view.power, view.items = await provider(call, "list", None, view.ask)
                view.scanning = True
                view.draw()
            if op != "scan" or view.power:
                view.power, view.items = await provider(call, op, target, view.ask)
            view.notice = "Preview · Read only" if preview else ""
            view.selected = view.offset = 0
    except (OSError, TimeoutError, Failed) as error:
        view.notice = str(error) if isinstance(error, Failed) and " " in str(error) else "Could not complete request"
        if wifi and op == "connect" and not target["connected"]:
            target["retry"] = True
            view.notice = "Connection failed · Select again to retry"
    finally:
        if bus:
            bus.disconnect()
        if view.operation is asyncio.current_task():
            view.scanning = view.loading = False
            view.end_prompt()
            view.draw()


def agent(bus, owner, device, view):
    """Only accept BlueZ prompts for this specific outbound pairing."""
    async def answer(msg):
        try:
            if msg.member == "RequestPinCode":
                result = ("s", [await view.ask("Bluetooth PIN")])
            elif msg.member == "RequestPasskey":
                code = await view.ask("Passkey · up to six digits")
                if not code.isdecimal() or len(code) > 6:
                    raise ValueError
                result = ("u", [int(code)])
            elif msg.member in ("RequestConfirmation", "RequestAuthorization", "AuthorizeService"):
                text = f"Confirm code  {msg.body[1]:06d}" if msg.member == "RequestConfirmation" else "Allow pairing?"
                await view.ask(text, confirm=True)
                result = ("", [])
            elif msg.member in ("DisplayPinCode", "DisplayPasskey"):
                view.notice = "Enter on device  " + (str(msg.body[1]).zfill(6) if msg.member == "DisplayPasskey" else msg.body[1])
                view.draw()
                result = ("", [])
            else:
                raise ValueError
            reply = Message.new_method_return(msg, *result)
        except (ValueError, asyncio.CancelledError):
            reply = Message.new_error(msg, "org.bluez.Error.Rejected", "Rejected")
        if bus.connected:
            bus.send(reply)

    def handle(msg):
        if (msg.sender != owner or msg.path != AGENT or msg.interface != BT + ".Agent1"
                or msg.message_type != MessageType.METHOD_CALL):
            return False
        if msg.member in ("Release", "Cancel"):
            view.end_prompt()
            return Message.new_method_return(msg)
        if not msg.body or msg.body[0] != device:
            return Message.new_error(msg, "org.bluez.Error.Rejected", "Unexpected device")
        asyncio.create_task(answer(msg))
        return True

    return handle
