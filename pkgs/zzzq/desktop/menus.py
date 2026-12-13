"""Static desktop entries and on-demand providers. Never evaluate labels as commands."""

import configparser
import datetime
import os
import re
import shutil
import signal
import subprocess as sp
from pathlib import Path
from urllib.parse import quote

import psutil
from settings import preview, settings, terminal

bindings = {
    "d": "apps",
    "w": "windows",
    "v": "clipboard",
    "slash": "keys",
    "Tab": "overview",
    "c": "control",
    "p": "session",
    "s": "capture",
}
sections = {
    "find": ("apps", "windows", "overview", "clipboard", "keys"),
    "control": ("network", "bluetooth", "audio", "power", "proxy"),
    "tools": ("stats", "capture", "session"),
}
hints = {
    "apps": "Launch an application",
    "windows": "Switch to an open window",
    "overview": "Browse all workspaces",
    "clipboard": "Search copied text",
    "keys": "Look up keyboard shortcuts",
    "network": "Wi-Fi and saved connections",
    "bluetooth": "Paired devices",
    "audio": "Output devices and microphone",
    "power": "Battery and power profiles",
    "proxy": "Proxy status and routing",
    "stats": "CPU, memory and storage",
    "capture": "Screenshots and recordings",
    "session": "Exit preview" if preview else "Lock, log out or shut down",
}
shortcuts = {
    m: ("Alt" if preview else "Super")
    + " + "
    + ("Shift + /" if k == "slash" else k.title())
    for k, m in bindings.items()
}
titles = {
    "find": "Search",
    "tools": "Tools",
    "apps": "Launcher",
    "windows": "Windows",
    "clipboard": "Clipboard",
    "keys": "Shortcuts",
    "overview": "Workspaces",
    "control": "Controls",
    "session": "Session",
    "capture": "Capture",
    "network": "Network",
    "audio": "Audio",
    "bluetooth": "Bluetooth",
    "power": "Power",
    "proxy": "Mihomo",
    "stats": "System",
    "date": "Calendar",
    "confirm": "Confirm",
}
watcher = recorder = None
proxy = "/etc/yggdrasil/proxy-panel"


def startup(q):
    global watcher
    if preview:
        return
    q.spawn(
        [
            "dbus-update-activation-environment",
            "--systemd",
            "WAYLAND_DISPLAY",
            "XDG_CURRENT_DESKTOP",
            "XDG_SESSION_TYPE",
        ]
    )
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


def apps():
    seen = set()
    roots = [
        os.getenv("XDG_DATA_HOME", str(Path.home() / ".local/share")),
        *os.getenv("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"),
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
                        ["gio", "launch", str(file)],
                    )
            except (KeyError, ValueError, configparser.Error, OSError):
                continue


def provide(mode):
    # Runs outside the compositor thread.
    if mode == "apps":
        return [("Terminal", ("terminal", terminal))] + sorted(apps())
    if mode == "keys":
        rows = [
            (shortcut + "   " + titles[m], m if m != "keys" else None)
            for m, shortcut in shortcuts.items()
        ]
        mod = "Alt" if preview else "Super"
        more = [
            "Return   Terminal",
            "Q   Close window",
            "F   Maximize / restore",
            "1…0   Workspaces",
            "Shift + Number   Move window",
            "Arrows   Switch focus",
        ]
        more.append("Shift + E   Exit preview" if preview else "L   Lock")
        return rows + [(mod + " + " + t, None) for t in more]
    if mode == "clipboard":
        if not settings.get("clipboard"):
            return [("History is disabled", None)]
        return [
            (s.partition("\t")[2], ("copy", s))
            for s in output("cliphist", "list").splitlines()[:100]
            if "\t" in s
        ]
    if mode == "network":
        rows = [
            ("Wi-Fi  " + label, ["nmcli", "radio", "wifi", v])
            for label, v in [("On", "on"), ("Off", "off")]
        ]
        return rows + [
            (
                s.partition(":")[2],
                ["nmcli", "connection", "up", "uuid", s.split(":", 1)[0]],
            )
            for s in output(
                "nmcli", "-t", "-f", "UUID,NAME", "connection", "show"
            ).splitlines()
        ]
    if mode == "bluetooth":
        rows = [("Power " + v, ["bluetoothctl", "power", v]) for v in ["on", "off"]]
        for line in output("bluetoothctl", "devices", "Paired").splitlines():
            if line.startswith("Device "):
                _, mac, name = line.split(" ", 2)
                rows.extend(
                    [
                        (v + " " + name, ["bluetoothctl", v, mac])
                        for v in ["connect", "disconnect"]
                    ]
                )
        return rows
    if mode == "audio":
        sink = "@DEFAULT_AUDIO_SINK@"
        status = (
            output("wpctl", "status").partition("Sinks:")[2].partition("Sources:")[0]
        )
        devices = re.findall(r"(\d+)\. (.+?)\s+\[vol:", status)
        return [
            (output("wpctl", "get-volume", sink), None),
            ("Volume +5%", ["wpctl", "set-volume", "-l", "1", sink, "5%+"]),
            ("Volume −5%", ["wpctl", "set-volume", sink, "5%-"]),
            ("Toggle mute", ["wpctl", "set-mute", sink, "toggle"]),
            (
                "Toggle microphone",
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
            ),
        ] + [(name, ["wpctl", "set-default", index]) for index, name in devices]
    if mode == "power":
        b = psutil.sensors_battery()
        rows = [
            (
                f"{b.percent:.0f}%  " + ("AC" if b.power_plugged else "BAT")
                if b
                else "AC",
                None,
            )
        ]
        if Path("/run/current-system/sw/bin/powerprofilesctl").exists():
            rows.extend(
                [
                    (v, ["powerprofilesctl", "set", v])
                    for v in ["performance", "balanced", "power-saver"]
                ]
            )
        return rows
    if mode == "proxy":
        if not os.access(proxy, os.X_OK):
            return [("Proxy unavailable", None)]
        return [(output(proxy, "status"), None)] + [
            (v, [proxy, v]) for v in ["on", "off"]
        ]
    if mode == "stats":
        net = psutil.net_io_counters()
        rows = [
            (f"CPU     {psutil.cpu_percent(0.2)}%", None),
            (f"RAM     {psutil.virtual_memory().percent}%", None),
            (
                f"RX / TX    {net.bytes_recv / 2**20:.1f} / {net.bytes_sent / 2**20:.1f} MiB",
                None,
            ),
        ]
        for path in Path("/sys/class/drm").glob("card*/device/gpu_busy_percent"):
            rows.append(("GPU     " + path.read_text().strip() + "%", None))
        if shutil.which("nvidia-smi"):
            try:
                usage = output(
                    "nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader"
                )
                rows.append(("NVIDIA     " + usage, None))
            except (OSError, sp.SubprocessError):
                pass
        return rows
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
        return [("Lock", ["swaylock", "-c", "101010"])] + [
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


# Sample only when opening the control panel. A missing host service must not
# prevent the other groups from rendering.
def indicators():
    def read(*args):
        try:
            return output(*args, timeout=0.65)
        except (OSError, sp.SubprocessError):
            return ""

    status = {}
    volume = read("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    if match := re.search(r"Volume: ([0-9.]+)", volume):
        status["volume"] = min(100, round(float(match[1]) * 100))
        status["audio"] = "Muted" if "MUTED" in volume else "Default"
    mic = read("wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@")
    if mic:
        status["mic"] = "Muted" if "MUTED" in mic else "On"
    connections = read(
        "nmcli", "-t", "-f", "TYPE,NAME", "connection", "show", "--active"
    )
    status["network"] = next(
        (
            s.partition(":")[2]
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
