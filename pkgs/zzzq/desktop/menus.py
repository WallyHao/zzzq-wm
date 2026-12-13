"""Static desktop entries and on-demand providers. Never evaluate labels as commands."""

import configparser
import datetime
import os
import re
import shutil
import signal
import subprocess as sp
import time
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
    "t": "data",
    "p": "session",
    "s": "capture",
}
sections = {
    "find": ("apps", "windows", "overview", "clipboard", "keys"),
    "devices": ("ime", "volume", "brightness", "cpu", "memory"),
    "control": ("devices", "network", "bluetooth", "audio", "power", "proxy", "capture", "session"),
}
hints = {
    "apps": "Launch an application",
    "windows": "Switch to an open window",
    "overview": "Browse all workspaces",
    "clipboard": "Search copied text",
    "keys": "Look up keyboard shortcuts",
    "devices": "Input, volume, backlight and processes",
    "ime": "Current input method and language",
    "volume": "Output volume and mute",
    "brightness": "Display backlight",
    "cpu": "Usage, load and top processes",
    "memory": "RAM, swap and top processes",
    "network": "Wi-Fi and saved connections",
    "bluetooth": "Paired devices",
    "audio": "Output devices and microphone",
    "power": "Battery and power profiles",
    "proxy": "Proxy status and routing",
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
    "data": "System monitor",
    "devices": "Devices",
    "ime": "Input",
    "volume": "Volume",
    "brightness": "Brightness",
    "cpu": "CPU",
    "memory": "Memory",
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
    "date": "Calendar",
    "confirm": "Confirm",
}
watcher = recorder = None
proxy = "/etc/yggdrasil/proxy-panel"


def startup(q):
    global watcher
    if preview:
        return
    sp.run(
        [
            "dbus-update-activation-environment",
            "--systemd",
            "WAYLAND_DISPLAY",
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


def ime_state():
    state = read("fcitx5-remote", "--check")
    if not state:
        return {
            "ime": "EN",
            "ime_active": False,
            "ime_name": "",
            "ime_group": "",
            "ime_available": False,
        }
    name = read("fcitx5-remote", "-n")
    group = read("fcitx5-remote", "-q")
    active = state == "2"
    label = (name or "IME").upper().replace("KEYBOARD-", "")[:6] if active else "EN"
    return {
        "ime": label,
        "ime_active": active,
        "ime_name": name,
        "ime_group": group,
        "ime_available": True,
    }


def brightness_state():
    for path in Path("/sys/class/backlight").glob("*/brightness"):
        try:
            current = int(path.read_text())
            maximum = int(path.with_name("max_brightness").read_text())
            if maximum > 0:
                return round(100 * current / maximum), path.parent.name
        except (OSError, ValueError):
            continue
    raw = read("brightnessctl", "-m")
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
    status = ime_state()
    volume = read("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    status.update(volume=None, brightness=None, audio=None, brightness_device="")
    if match := re.search(r"Volume: ([0-9.]+)", volume):
        status["volume"] = min(100, round(float(match[1]) * 100))
        status["audio"] = "Muted" if "MUTED" in volume else "Default"
    level, device = brightness_state()
    if level is not None:
        status["brightness"] = level
        status["brightness_device"] = device
    status["cpu"] = round(psutil.cpu_percent(None))
    memory = psutil.virtual_memory()
    status["memory"] = round(memory.percent)
    status["memory_used"] = memory.used / 2 ** 30
    status["memory_total"] = memory.total / 2 ** 30
    status["memory_available"] = memory.available / 2 ** 30
    swap = psutil.swap_memory()
    status["swap_used"] = swap.used / 2 ** 30
    status["swap_total"] = swap.total / 2 ** 30
    status["cores"] = psutil.cpu_count() or 1
    try:
        status["load"] = " ".join(f"{value:.2f}" for value in os.getloadavg())
    except OSError:
        status["load"] = ""
    if frequency := psutil.cpu_freq():
        status["freq"] = frequency.current / 1000
    return status


def process_rows(kind):
    processes = []
    self_pid = os.getpid()
    for process in psutil.process_iter(["pid", "name", "create_time"]):
        try:
            if process.pid == self_pid:
                continue
            process.create_time()
            processes.append(process)
        except psutil.Error:
            continue
    scored = []
    if kind == "cpu":
        for process in processes:
            try:
                process.cpu_percent(None)
            except psutil.Error:
                pass
        time.sleep(0.12)
        for process in processes:
            try:
                scored.append((process.cpu_percent(None), process))
            except psutil.Error:
                pass

        def suffix(value):
            return f"{value:.0f}%"

    else:
        for process in processes:
            try:
                scored.append((process.memory_info().rss, process))
            except psutil.Error:
                pass

        def suffix(value):
            return f"{value / 2**20:.0f} MiB"
    scored.sort(key=lambda item: item[0], reverse=True)
    rows = []
    for value, process in scored[:5]:
        try:
            name = (process.name() or "?")[:24]
            rows.append(
                (
                    f"{name}   {suffix(value)}",
                    ("confirm_kill", (process.pid, name, process.create_time())),
                )
            )
        except psutil.Error:
            continue
    return [("Processes", None)] + rows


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
            "Space   Search",
            "Shift + T   Calendar",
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
    if mode == "ime":
        state = ime_state()
        if not state["ime_available"]:
            return [("Fcitx5 is not running", None)]
        return [
            ("Input method   " + (state["ime_name"] or "—"), None),
            ("Group   " + (state["ime_group"] or "—"), None),
            ("Active   " + ("Yes" if state["ime_active"] else "No"), None),
            ("Toggle input method", ["fcitx5-remote", "-t"]),
            ("Activate", ["fcitx5-remote", "-o"]),
            ("Deactivate", ["fcitx5-remote", "-c"]),
            ("Reload configuration", ["fcitx5-remote", "-r"]),
        ]
    if mode == "volume":
        sink = "@DEFAULT_AUDIO_SINK@"
        status = (
            read("wpctl", "status").partition("Sinks:")[2].partition("Sources:")[0]
        )
        rows = [
            (read("wpctl", "get-volume", sink) or "Volume unavailable", None),
            ("Volume +5%", ["wpctl", "set-volume", "-l", "1", sink, "5%+"]),
            ("Volume −5%", ["wpctl", "set-volume", sink, "5%-"]),
            ("Toggle mute", ["wpctl", "set-mute", sink, "toggle"]),
            (
                "Toggle microphone",
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
            ),
        ]
        rows.extend(
            (name, ["wpctl", "set-default", index])
            for index, name in re.findall(r"(\d+)\. (.+?)\s+\[vol:", status)
        )
        rows.append(("Audio devices", "audio"))
        return rows
    if mode == "brightness":
        level, device = brightness_state()
        if level is None:
            return [("Brightness unavailable", None)]
        return [
            (f"{device}   {level}%", None),
            ("Brightness +10%", ["brightnessctl", "set", "10%+"]),
            ("Brightness −10%", ["brightnessctl", "set", "10%-"]),
            ("Maximum", ["brightnessctl", "set", "100%"]),
            ("Minimum", ["brightnessctl", "set", "1%"]),
        ]
    if mode == "cpu":
        status = metrics()
        rows = [
            (f"CPU      {psutil.cpu_percent(0.12):.0f}%", None),
            (f"Load     {status['load'] or '—'}", None),
            (
                f"Cores    {status['cores']}"
                + (f"  ·  {status['freq']:.2f} GHz" if "freq" in status else ""),
                None,
            ),
        ]
        if shutil.which("powerprofilesctl"):
            if current := read("powerprofilesctl", "get"):
                rows.append((f"Profile  {current}", None))
            rows.extend(
                (f"Set {profile}", ["powerprofilesctl", "set", profile])
                for profile in ("performance", "balanced", "power-saver")
            )
        return rows + process_rows("cpu")
    if mode == "memory":
        status = metrics()
        return [
            (
                f"RAM      {status['memory_used']:.1f} / {status['memory_total']:.1f} GiB",
                None,
            ),
            (f"Available {status['memory_available']:.1f} GiB", None),
            (
                f"Swap     {status['swap_used']:.1f} / {status['swap_total']:.1f} GiB",
                None,
            ),
        ] + process_rows("memory")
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
            read("wpctl", "status").partition("Sinks:")[2].partition("Sources:")[0]
        )
        devices = re.findall(r"(\d+)\. (.+?)\s+\[vol:", status)
        return [
            (read("wpctl", "get-volume", sink) or "Volume unavailable", None),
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


# Sample host services only when opening the control panel. A missing service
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
