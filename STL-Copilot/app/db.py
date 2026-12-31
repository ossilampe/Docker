import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR", "/data"))
_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE, pw TEXT NOT NULL,
  role TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, prefs TEXT NOT NULL DEFAULT '{}', created INTEGER NOT NULL,
  must_change INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
  hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS tokens(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, hash TEXT NOT NULL UNIQUE, hint TEXT NOT NULL, scope TEXT NOT NULL,
  created INTEGER NOT NULL, expires INTEGER, last_used INTEGER);
CREATE TABLE IF NOT EXISTS libraries(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, path TEXT NOT NULL UNIQUE,
  excludes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'neu', scanned INTEGER);
CREATE TABLE IF NOT EXISTS entries(
  id INTEGER PRIMARY KEY AUTOINCREMENT, lib INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
  parent INTEGER REFERENCES entries(id) ON DELETE CASCADE, rel TEXT NOT NULL, name TEXT NOT NULL,
  skey TEXT NOT NULL, search TEXT NOT NULL, is_dir INTEGER NOT NULL, kind TEXT NOT NULL, ext TEXT NOT NULL,
  size INTEGER NOT NULL DEFAULT 0, mtime INTEGER NOT NULL DEFAULT 0, stamp INTEGER NOT NULL DEFAULT 0,
  files INTEGER NOT NULL DEFAULT 0, models INTEGER NOT NULL DEFAULT 0, project INTEGER NOT NULL DEFAULT 0,
  cover INTEGER, desc_id INTEGER, desc_mtime INTEGER, descr TEXT NOT NULL DEFAULT '', UNIQUE(lib, rel));
CREATE INDEX IF NOT EXISTS entries_parent ON entries(parent);
CREATE INDEX IF NOT EXISTS entries_kind ON entries(kind);
CREATE TABLE IF NOT EXISTS stars(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  lib INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE, rel TEXT NOT NULL, PRIMARY KEY(user_id, lib, rel));
CREATE TABLE IF NOT EXISTS favorites(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE, PRIMARY KEY(user_id, entry_id));
CREATE TABLE IF NOT EXISTS print_info(
  entry_id INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE, mtime INTEGER NOT NULL, size INTEGER NOT NULL,
  v INTEGER NOT NULL, data TEXT NOT NULL, short TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS origin_notes(
  lib INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE, rel TEXT NOT NULL,
  author TEXT NOT NULL, license TEXT NOT NULL, source TEXT NOT NULL, PRIMARY KEY(lib, rel));
CREATE TABLE IF NOT EXISTS mw_models(
  id INTEGER PRIMARY KEY, stamp TEXT NOT NULL, title TEXT NOT NULL, license TEXT NOT NULL, created INTEGER,
  downloads INTEGER NOT NULL, summary TEXT NOT NULL, files TEXT NOT NULL, pictures TEXT NOT NULL, tags TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mw_links(
  lib INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE, rel TEXT NOT NULL, model INTEGER NOT NULL,
  state TEXT NOT NULL, written INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(lib, rel, model));
CREATE TABLE IF NOT EXISTS tags(
  lib INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE, rel TEXT NOT NULL, key TEXT NOT NULL, tag TEXT NOT NULL,
  PRIMARY KEY(lib, rel, key));
CREATE INDEX IF NOT EXISTS tags_key ON tags(key);
CREATE TABLE IF NOT EXISTS printed(
  lib INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE, rel TEXT NOT NULL,
  day TEXT NOT NULL, note TEXT NOT NULL, PRIMARY KEY(lib, rel));
CREATE TABLE IF NOT EXISTS hashes(
  entry_id INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE, size INTEGER NOT NULL, stamp INTEGER NOT NULL,
  sum TEXT NOT NULL, node TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS hashes_sum ON hashes(sum);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

DEFAULTS = {
    "scan_minutes": 15,
    "excludes": "*.tmp\n*.part\n~$*\n@eaDir\n#recycle\n$RECYCLE.BIN\nThumbs.db\ndesktop.ini\n__MACOSX",
    "max_model_mb": 500,
    "public_url": "",
    "desc_name": "Beschreibung.md",
}


def conn():
    c = getattr(_local, "c", None)
    if c is None or _local.path != DATA:
        c = sqlite3.connect(DATA / "stl-copilot.db", timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA synchronous=NORMAL")
        _local.c, _local.path = c, DATA
    return c


def init():
    DATA.mkdir(parents=True, exist_ok=True)
    conn().executescript(SCHEMA)
    # Datenbanken aus Versionen vor 1.5.1 ergänzen
    if not any(r["name"] == "must_change" for r in all_("PRAGMA table_info(users)")):
        run("ALTER TABLE users ADD COLUMN must_change INTEGER NOT NULL DEFAULT 0")
    # Vor 1.8.0: Zeitstempel nur in ganzen Sekunden, Favoriten hingen an der Nummer des Eintrags statt am Pfad
    if not any(r["name"] == "stamp" for r in all_("PRAGMA table_info(entries)")):
        run("ALTER TABLE entries ADD COLUMN stamp INTEGER NOT NULL DEFAULT 0")
    with transaction() as c:
        c.execute("INSERT OR IGNORE INTO stars SELECT f.user_id,e.lib,e.rel FROM favorites f JOIN entries e ON e.id=f.entry_id")
        c.execute("DELETE FROM favorites")
        # Neuer Name seit 1.12.0: Den Hinweis bekommt nur, wer beim ersten Start mit dieser Zeile schon Benutzer war
        c.execute("INSERT OR IGNORE INTO settings VALUES('renamed_at',?)", (int(time.time()),))


def all_(sql, *args):
    return [dict(r) for r in conn().execute(sql, args)]


def one(sql, *args):
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def run(sql, *args):
    return conn().execute(sql, args)


@contextmanager
def transaction():
    c = conn()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
    except BaseException:
        c.execute("ROLLBACK")
        raise
    c.execute("COMMIT")


def settings():
    out = dict(DEFAULTS)
    out.update({r["key"]: json.loads(r["value"]) for r in all_("SELECT * FROM settings") if r["key"] in DEFAULTS})
    return out


def put_setting(key, value):
    run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))
