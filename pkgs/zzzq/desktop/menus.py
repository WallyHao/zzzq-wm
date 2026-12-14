"""Static desktop entries and on-demand providers. Never evaluate labels as commands."""

import configparser
import datetime
import os
import re
import signal
import subprocess as sp
from pathlib import Path
from urllib.parse import quote

import psutil
import usage
from settings import ime_enabled, ink, monitor, preview, settings, terminal

bindings = {
    "d": "apps",
    "w": "windows",
    "v": "clipboard",
    "shift+slash": "keys",
    "Tab": "grid",
    "o": "overview",
    "e": "btop",
    "shift+e": "date",
    "p": "session",
    "s": "find",
    "shift+s": "capture",
}
if not settings.get("clipboard"):
    del bindings["v"]

if not monitor:
    del bindings["e"]

search_pages = tuple(
    m for m in ("apps", "windows", "overview", "clipboard", "keys", "capture", "session")
    if m in bindings.values()
)
device_pages = ("brightness", "audio", "network", "bluetooth")

hints = {
    "btop": "Open the system monitor panel",
    "apps": "Launch an application",
    "windows": "Switch to an open window",
    "grid": "Browse windows across all workspaces",
    "overview": "Browse all workspaces",
    "clipboard": "Search copied text",
    "keys": "Look up keyboard shortcuts",
    "brightness": "Display backlight",
    "network": "Wi-Fi and saved connections (wifi)",
    "bluetooth": "Nearby and paired devices",
    "audio": "Volume, audio output devices and microphone",
    "capture": "Screenshots and recordings",
    "session": "Exit preview" if preview else "Lock, log out or shut down",
}
shortcuts = {
    m: ("Alt" if preview else "Super")
    + " + "
    + " + ".join("/" if part == "slash" else part.title() for part in k.split("+"))
    for k, m in bindings.items()
}
titles = {
    "find": "Search",
    "btop": "btop",
    "brightness": "Brightness",
    "apps": "Launcher",
    "windows": "Windows",
    "clipboard": "Clipboard",
    "keys": "Shortcuts",
    "grid": "Window previews",
    "overview": "Workspaces",
    "session": "Session",
    "capture": "Screenshots & recording",
    "network": "Wi-Fi",
    "audio": "Volume",
    "bluetooth": "Bluetooth",
    "date": "Calendar",
    "confirm": "Confirm",
}
watcher = recorder = None


def startup(q):
    global watcher
    if preview:
        return
    if ime_enabled:
        # Qtile 0.37 lacks text-input-v3. Use toolkit frontends in this session.
        for name in ("GTK_IM_MODULE", "QT_IM_MODULE"):
            os.environ.setdefault(name, "fcitx")
        os.environ.setdefault("XMODIFIERS", "@im=fcitx")
        os.environ.setdefault("GLFW_IM_MODULE", "ibus")
    sp.run(
        [
            "dbus-update-activation-environment",
            "--systemd",
            "WAYLAND_DISPLAY",
            "DISPLAY",
            "GTK_IM_MODULE",
            "QT_IM_MODULE",
            "XMODIFIERS",
            "GLFW_IM_MODULE",
            "XDG_CURRENT_DESKTOP",
            "XDG_SESSION_TYPE",
        ],
        check=False,
    )
    # graphical-session.target itself refuses manual starts. zzzq-session
    # pulls it in as a dependency, which then starts the units that are
    # bound to graphical-session.target.
    q.spawn(["systemctl", "--user", "start", "--no-block", "zzzq-session.target"])
    if settings.get("clipboard"):
        watcher = sp.Popen(
            ["wl-paste", "--type", "text", "--watch", "cliphist", "store"]
        )


def stop_children():
    for p in (watcher, recorder):
        if p and p.poll() is None:
            p.send_signal(signal.SIGINT)


def output(*args, timeout=5):
    return sp.check_output(
        args,
        timeout=timeout,
        stderr=sp.DEVNULL,
        text=True,
        errors="replace",
        env={**os.environ, "LC_ALL": "C.UTF-8", "LANGUAGE": "en"},
    ).strip()


def read(*args, timeout=0.65):
    try:
        return output(*args, timeout=timeout)
    except (OSError, sp.SubprocessError):
        return ""


def brightness_state():
    for path in Path("/sys/class/backlight").glob("*/brightness"):
        try:
            current = int(path.read_text())
            maximum = int(path.with_name("max_brightness").read_text())
            if maximum > 0:
                return round(100 * current / maximum), path.parent.name
        except (OSError, ValueError):
            continue
    raw = read("brightnessctl", "--class=backlight", "-m")
    if raw:
        fields = raw.split(",")
        if len(fields) >= 4:
            try:
                return int(fields[3].rstrip("%")), fields[0]
            except ValueError:
                pass
    return None, ""


# Cheap enough for the rail timer. Control providers add host services on top.
def metrics():
    status = {}
    volume = read("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    status.update(volume=None, brightness=None, audio=None, brightness_device="")
    if match := re.search(r"Volume: ([0-9.]+)", volume):
        status["volume"] = min(100, round(float(match[1]) * 100))
        status["audio"] = "Muted" if "MUTED" in volume else "Default"
    level, device = brightness_state()
    if level is not None:
        status["brightness"] = level
        status["brightness_device"] = device
    status["cpu"] = round(psutil.cpu_percent(.08))
    status["memory"] = round(psutil.virtual_memory().percent)
    return status


def apps():
    seen = set()
    roots = [
        os.getenv("XDG_DATA_HOME", str(Path.home() / ".local/share")),
        * os.getenv("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"),
    ]
    for root in roots:
        for file in (Path(root) / "applications").glob("*.desktop"):
            if file.name in seen:
                continue
            seen.add(file.name)
            data = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                data.read(file)
                e = data["Desktop Entry"]
                if e.get("Type") == "Application" and not any(
                    e.getboolean(k, False) for k in ("Hidden", "NoDisplay")
                ):
                    yield (
                        e.get("Name[en_US]") or e.get("Name[en]") or e["Name"],
                        ("app", (str(file), e.get("Comment[en]") or e.get("Comment", ""), e.get("Exec", ""))),
                    )
            except (KeyError, ValueError, configparser.Error, OSError):
                continue


def provide(mode):
    # Runs outside the compositor thread.
    if mode == "apps":
        entries = [("Terminal", ("terminal", terminal))] if terminal else []
        return usage.ranked(entries + sorted(apps(), key=lambda row: row[0].casefold()))
    if mode == "keys":
        rows = [
            (titles[m], ("key", (shortcut, m if m != "keys" else None)))
            for m, shortcut in shortcuts.items()
        ]
        mod = "Alt" if preview else "Super"
        more = [
            "Return   Terminal",
            "Q   Close window",
            "F   Maximize / restore",
            "1…0   Workspaces",
            "Shift + Number   Move window",
            "H / L   Window left / right",
            "J / K   Workspace down / up",
            "← / →   Window left / right",
            "↓ / ↑   Workspace down / up",
        ]
        if not terminal:
            more.pop(0)
        more.append("Shift + Q   Exit preview" if preview else "Shift + L   Lock")
        return rows + [(label, ("key", (mod + " + " + key, None)))
                       for key, label in (t.split("   ") for t in more)]
    if mode == "clipboard":
        if not settings.get("clipboard"):
            return [("History is disabled", None)]
        return [
            (s.partition("\t")[2], ("copy", s))
            for s in output("cliphist", "list").splitlines()[:100]
            if "\t" in s
        ]
    if mode == "brightness":
        return []
    if mode == "audio":
        sink = "@DEFAULT_AUDIO_SINK@"
        status = (
            read("wpctl", "status").partition("Sinks:")[2].partition("Sources:")[0]
        )
        if not status:
            return [("Audio unavailable", None)]
        devices = re.findall(r"(\d+)\. (.+?)\s+\[vol:", status)
        return [
            ("Toggle mute", ["wpctl", "set-mute", sink, "toggle"]),
            (
                "Toggle microphone",
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
            ),
        ] + [(name, ["wpctl", "set-default", index]) for index, name in devices]
    if mode == "date":
        rows = []
        if city := settings.get("weatherCity"):
            try:
                rows.append(
                    (
                        output(
                            "curl",
                            "-fsS",
                            "--max-time",
                            "4",
                            "https://wttr.in/"
                            + quote(city, safe="")
                            + "?format=3&lang=en",
                        ),
                        None,
                    )
                )
            except (OSError, sp.SubprocessError):
                rows.append(("Weather unavailable", None))
        return rows
    if mode == "capture":
        recording = recorder and recorder.poll() is None
        return [
            ("Capture screen", ("capture", "all")),
            ("Capture region", ("capture", "region")),
            (
                "Stop recording" if recording else "Start recording",
                ("capture", "record"),
            ),
        ]
    if mode == "session":
        if preview:
            return [("Exit preview", ("confirm", "logout"))]
        return [("Lock", ["swaylock", "-c", ink])] + [
            (v, ("confirm", k))
            for k, v in [
                ("suspend", "Suspend"),
                ("logout", "Log out"),
                ("reboot", "Restart"),
                ("poweroff", "Shut down"),
            ]
        ]
    return []


def capture(kind):
    global recorder
    if kind == "record" and recorder and recorder.poll() is None:
        recorder.send_signal(signal.SIGINT)
        return
    folder = Path.home() / ("Videos" if kind == "record" else "Pictures/Screenshots")
    folder.mkdir(parents=True, exist_ok=True)
    base = folder / datetime.datetime.now().strftime("zzzq-%Y%m%d-%H%M%S-%f")
    if kind == "record":
        recorder = sp.Popen(["wf-recorder", "-f", str(base) + ".mkv"])
    else:
        region = (
            ["-g", sp.check_output(["slurp"], text=True).strip()]
            if kind == "region"
            else []
        )
        sp.run(["grim", *region, str(base) + ".png"], check=True)


def copy(entry):
    data = sp.check_output(["cliphist", "decode"], input=entry.encode(), timeout=5)
    sp.run(["wl-copy"], input=data, timeout=5, check=True)


# Sample host services only when opening a device page. A missing service
# must not prevent the other groups from rendering.
def indicators():
    status = metrics()
    mic = read("wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@")
    if mic:
        status["mic"] = "Muted" if "MUTED" in mic else "On"
    connections = read(
        "nmcli", "-t", "-f", "TYPE,NAME", "connection", "show", "--active"
    )
    status["network"] = next(
        (
            "Connected"
            for s in connections.splitlines()
            if "ethernet:" in s or "wireless:" in s
        ),
        "",
    )
    status["bluetooth"] = (
        read("bluetoothctl", "devices", "Connected")
        .partition(" ")[2]
        .partition(" ")[2]
        .split("\n")[0]
    )
    return status
