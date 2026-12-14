"""Only desktop IDs and launcher counts belong in local state."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from settings import preview

database = Path(os.getenv("XDG_STATE_HOME", Path.home() / ".local/state")) / "zzzq/launches.sqlite"


def identity(action):
    kind, value = action
    return Path(value[0]).name if kind == "app" else kind


def record(action):
    if preview:
        return
    try:
        database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS launches (app TEXT PRIMARY KEY, hits INTEGER)")
            db.execute("INSERT INTO launches VALUES (?, 1) ON CONFLICT(app) DO UPDATE SET hits=hits+1",
                       (identity(action),))
    except (OSError, sqlite3.Error):
        pass


def ranked(entries):
    if not preview and database.is_file():
        try:
            with closing(sqlite3.connect(database, timeout=.2)) as db:
                counts = dict(db.execute("SELECT app, hits FROM launches"))
            # Stable sort preserves the default ordering for ties.
            entries.sort(key=lambda row: -counts.get(identity(row[1]), 0))
        except sqlite3.Error:
            pass
    return entries
