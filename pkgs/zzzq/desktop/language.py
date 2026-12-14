"""Read Fcitx's focused input method without spawning a CLI per poll."""
import asyncio
from dbus_fast import Message
from dbus_fast.aio import MessageBus
from dbus_fast.constants import MessageFlag, MessageType


def label(info):
    name, _, _, icon, badge, language, *_ = info
    if name.startswith("keyboard-") or not language.startswith("zh"):
        return "EN"
    if badge.lower() in ("a", "en", "英") or "ascii" in icon.lower():
        return "EN"
    return "中"


async def track(rail):
    bus = None
    try:
        while not rail.finalized:
            value = "EN"
            try:
                if not bus or not bus.connected:
                    bus = await MessageBus().connect()
                reply = await asyncio.wait_for(bus.call(Message(
                    destination="org.fcitx.Fcitx5", path="/controller",
                    interface="org.fcitx.Fcitx.Controller1", member="CurrentInputMethodInfo",
                    flags=MessageFlag.NO_AUTOSTART)), 1)
                if reply.message_type == MessageType.METHOD_RETURN:
                    value = label(reply.body)
                    if reply.body[0] == "rime":
                        # Rime can switch to ASCII without changing Fcitx engine.
                        ascii_mode = await asyncio.wait_for(bus.call(Message(
                            destination="org.fcitx.Fcitx5", path="/rime",
                            interface="org.fcitx.Fcitx.Rime1", member="IsAsciiMode",
                            flags=MessageFlag.NO_AUTOSTART)), 1)
                        if ascii_mode.message_type == MessageType.METHOD_RETURN and ascii_mode.body[0]:
                            value = "EN"
            except (OSError, asyncio.TimeoutError, ValueError):
                pass
            if not rail.finalized and rail.status.get("ime") != value:
                rail.status["ime"] = value
                rail.draw()
            await asyncio.sleep(.35 if bus and bus.connected else 3)
    finally:
        if bus:
            bus.disconnect()
