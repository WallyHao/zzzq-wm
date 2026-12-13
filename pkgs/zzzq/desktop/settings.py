import json
import os
from pathlib import Path

preview = os.getenv("ZZZQ_PREVIEW") == "1"
path = (
    Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / "zzzq/settings.json"
)
settings = json.loads(path.read_text()) if path.exists() else {}
terminal = settings.get("terminal", "foot")
# Base16 00..0F, matching the web prototype.
palette = [
    "101010",
    "1c1c1c",
    "343434",
    "676767",
    "ababaa",
    "dededb",
    "f4f4ef",
    "ffffff",
    "ff6168",
    "ff994d",
    "ffda52",
    "cde31c",
    "56dec6",
    "78baff",
    "c199ff",
    "de987b",
]
ink, muted, white, lime = (palette[i] for i in (0, 4, 6, 11))
