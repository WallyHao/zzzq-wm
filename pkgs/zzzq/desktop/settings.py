import json
import os
import shutil
from pathlib import Path

preview = os.getenv("ZZZQ_PREVIEW") == "1"
path = (
    Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / "zzzq/settings.json"
)
settings = json.loads(path.read_text()) if path.exists() else {}
terminal = settings.get("terminal") or shutil.which("kitty") or shutil.which("foot")
monitor = settings.get("monitorEnabled", bool(shutil.which("kitty") and shutil.which("btop")))
ime_enabled = settings.get("fcitx5Enabled", bool(shutil.which("fcitx5-remote")))
# Base16 00..0F, matching the web prototype.
palette = json.loads(Path(__file__).with_name("palette.json").read_text())
ink, muted, white, lime = (palette[i] for i in (0, 4, 6, 11))
