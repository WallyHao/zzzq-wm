"""Pure presentation data. Never run a command while changing selection."""
import re
from menus import hints, shortcuts


def value(status, key):
    if key == "audio":
        if status.get("audio") == "Muted":
            return "Muted"
        key = "volume"
    v = status.get(key)
    if v is None or v == "":
        return ""
    return f"{v}%" if key in ("volume", "brightness") else str(v)


def executable(command):
    # Only the executable is relevant. Arguments may contain credentials.
    match = re.match(r'^"?([\w./+~-]+)"?(?:\s|$)', command)
    return match[1] if match else ""


def describe(mode, action, status):
    if isinstance(action, str):
        return [("Purpose", hints.get(action)), ("Current", value(status, action)),
                ("Shortcut", shortcuts.get(action))]
    if isinstance(action, tuple):
        kind, data = action
        if kind == "app":
            _, comment, command = data
            return [("Description", comment), ("Command", executable(command))]
        if kind == "terminal":
            return [("Command", executable(data))]
        if kind == "key":
            key, target = data
            return [("Binding", key), ("Purpose", hints.get(target))]
        if kind == "window":
            if not data.group:
                return [("Window", "Closed")]
            return [("Application", " / ".join(data.get_wm_class() or ())),
                    ("Workspace", data.group.name)]
        if kind == "group":
            return [("Windows", str(len(data.windows))),
                    ("Focused", getattr(data.current_window, "name", None))]
    if mode == "audio":
        return [("Output", value(status, mode)), ("Microphone", status.get("mic"))]
    if mode == "brightness":
        return [("Display", status.get("brightness_device")), ("Backlight", value(status, mode))]
    if mode in ("network", "bluetooth"):
        return [("Current", value(status, mode))]
    if mode == "capture":
        return [("Location", "~/Videos" if action and action[1] == "record" else "~/Pictures/Screenshots")]
    return []
