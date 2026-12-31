import os
import sqlite3
import threading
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
CREATE TABLE IF NOT EXISTS categories(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, key TEXT NOT NULL, color TEXT NOT NULL, pos INTEGER NOT NULL, UNIQUE(user_id, key));
-- (seit 1.5.0 ersetzt durch CATEGORIES)
-- items: JSON-Liste mit {id, text, done}; search: Titel, Text und Punkte in Kleinschreibung
-- rev zählt bei jeder Änderung hoch, damit zwei Geräte sich nicht gegenseitig überschreiben
CREATE TABLE IF NOT EXISTS notes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  category INTEGER REFERENCES categories(id) ON DELETE SET NULL, kind TEXT NOT NULL,
  title TEXT NOT NULL, body TEXT NOT NULL, items TEXT NOT NULL, search TEXT NOT NULL, due TEXT,
  pinned INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL, updated INTEGER NOT NULL,
  archived INTEGER, rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX IF NOT EXISTS notes_user ON notes(user_id, archived);
CREATE INDEX IF NOT EXISTS notes_category ON notes(category);
-- tool: termine (Terminliste) oder kalender
CREATE TABLE IF NOT EXISTS calendars(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  tool TEXT NOT NULL, name TEXT NOT NULL, color TEXT NOT NULL, pos INTEGER NOT NULL);
-- Schlüssel des Google-Dienstkontos; verlässt die Datenbank nur zum Unterschreiben
CREATE TABLE IF NOT EXISTS google_keys(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, email TEXT NOT NULL, key TEXT NOT NULL);
-- hier endgültig gelöscht oder verschoben, bei Google noch zu löschen
CREATE TABLE IF NOT EXISTS google_gone(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  gcal TEXT NOT NULL, gid TEXT NOT NULL);
-- Zugang zum eigenen Kalenderserver (siehe caldav.py); das Passwort wird nie wieder ausgegeben
CREATE TABLE IF NOT EXISTS dav_accounts(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, url TEXT NOT NULL, home TEXT NOT NULL,
  username TEXT NOT NULL, password TEXT NOT NULL);
-- Links abonnierter Kalender (siehe abo.py); key steht auch in calendars.google_id
CREATE TABLE IF NOT EXISTS abos(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, key TEXT NOT NULL, url TEXT NOT NULL, PRIMARY KEY(user_id, key));
-- Einkaufslisten: schon gekaufte oder selbst einsortierte Artikel (siehe abteilungen.py)
CREATE TABLE IF NOT EXISTS shop_known(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, key TEXT NOT NULL, name TEXT NOT NULL,
  area TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id, key));
-- Bilder für Links, je Inhalt nur einmal gespeichert
CREATE TABLE IF NOT EXISTS icons(hash TEXT PRIMARY KEY, type TEXT NOT NULL, data BLOB NOT NULL, created INTEGER NOT NULL);
"""

# Seit 0.3.0: Links und Termine sind weitere Arten von Einträgen
COLUMNS = {
    "url": "TEXT NOT NULL DEFAULT ''", "place": "TEXT NOT NULL DEFAULT ''",
    "calendar": "INTEGER REFERENCES calendars(id) ON DELETE SET NULL",
    "starts": "TEXT", "ends": "TEXT", "all_day": "INTEGER NOT NULL DEFAULT 0",
    "freq": "TEXT NOT NULL DEFAULT ''", "every": "INTEGER NOT NULL DEFAULT 1", "until": "TEXT",
}
# Seit 0.4.0: Abgleich mit Google Kalender (siehe google.py) und Sicherung (uid)
GOOGLE = {"uid": "TEXT", "gid": "TEXT", "gcal": "TEXT", "grev": "INTEGER", "gmaster": "TEXT", "dates": "TEXT", "dates_at": "INTEGER"}
GOOGLE_CALENDAR = {"google_id": "TEXT", "sync_token": "TEXT", "tz": "TEXT", "synced": "INTEGER", "sync_error": "TEXT",
                   "readonly": "INTEGER NOT NULL DEFAULT 0"}

# Seit 1.7.0: Abgleich mit eigenen Servern: Stand (ETag) und Inhalt der Datei auf dem Server
CALDAV = {"detag": "TEXT", "draw": "TEXT"}

# Seit 1.5.0: Links haben eigene Kategorien (tool='links'), ein Icon und eine eigene Reihenfolge
LINKS = {"icon": "TEXT NOT NULL DEFAULT ''", "icon_name": "TEXT NOT NULL DEFAULT ''", "pos": "INTEGER NOT NULL DEFAULT 0"}
CATEGORIES = """CREATE TABLE categories_neu(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  tool TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, key TEXT NOT NULL, color TEXT NOT NULL, pos INTEGER NOT NULL,
  UNIQUE(user_id, tool, key))"""


def split_categories(c):
    """Die Regel für eindeutige Namen lässt sich in SQLite nur durch Neuanlegen der Tabelle ändern."""
    c.execute(CATEGORIES)
    c.execute("INSERT INTO categories_neu(id,user_id,name,key,color,pos) SELECT id,user_id,name,key,color,pos FROM categories")
    c.execute("DROP TABLE categories")
    c.execute("ALTER TABLE categories_neu RENAME TO categories")
    used = "SELECT DISTINCT category FROM notes WHERE kind='link' AND category IS NOT NULL"
    for old in c.execute(f"SELECT * FROM categories WHERE id IN ({used}) ORDER BY pos,id").fetchall():
        new = c.execute("INSERT INTO categories(user_id,tool,name,key,color,pos) VALUES(?,'links',?,?,?,?)",
                        (old["user_id"], old["name"], old["key"], old["color"], old["pos"])).lastrowid
        c.execute("UPDATE notes SET category=? WHERE kind='link' AND category=?", (new, old["id"]))


def categories_per_tool(c):
    """Seit 1.6.0 hat jedes Tool eigene Kategorien. Gemeinsame gehen an jedes Tool, das sie benutzt, unbenutzte an die Notizen."""
    c.execute("UPDATE notes SET category=NULL WHERE kind='termin'")
    for old in c.execute("SELECT * FROM categories WHERE tool='' ORDER BY pos,id").fetchall():
        used = {r["kind"] for r in c.execute("SELECT DISTINCT kind FROM notes WHERE category=?", (old["id"],))}
        for kind, tool in (("liste", "listen"), ("todo", "todo"), ("notiz", "notizen")):
            if kind in used or (kind == "notiz" and not used):
                new = c.execute("INSERT INTO categories(user_id,tool,name,key,color,pos) VALUES(?,?,?,?,?,?)",
                                (old["user_id"], tool, old["name"], old["key"], old["color"], old["pos"])).lastrowid
                c.execute("UPDATE notes SET category=? WHERE kind=? AND category=?", (new, kind, old["id"]))
        c.execute("DELETE FROM categories WHERE id=?", (old["id"],))


def conn():
    c = getattr(_local, "c", None)
    if c is None or _local.path != DATA:
        c = sqlite3.connect(DATA / "notiz-copilot.db", timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA synchronous=NORMAL")
        _local.c, _local.path = c, DATA
    return c


def init():
    DATA.mkdir(parents=True, exist_ok=True)
    conn().executescript(SCHEMA)
    # Solange eine Tabelle neu angelegt wird, darf das Löschen der alten keine Verweise leeren
    conn().execute("PRAGMA foreign_keys=OFF")
    try:
        migrate()
    finally:
        conn().execute("PRAGMA foreign_keys=ON")


def migrate():
    with transaction() as c:
        if c.execute("PRAGMA user_version").fetchone()[0] < 1:
            for name, kind in COLUMNS.items():
                c.execute(f"ALTER TABLE notes ADD COLUMN {name} {kind}")
            c.execute("CREATE INDEX notes_calendar ON notes(calendar)")
            # Bis 0.2.0 hießen die Listen in der Oberfläche "ToDo-Listen"
            c.execute("UPDATE notes SET kind='todo' WHERE kind='liste'")
            c.execute("PRAGMA user_version=1")
        if c.execute("PRAGMA user_version").fetchone()[0] < 2:
            for table, columns in (("notes", GOOGLE), ("calendars", GOOGLE_CALENDAR)):
                for name, kind in columns.items():
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            c.execute("UPDATE notes SET uid=lower(hex(randomblob(16)))")
            c.execute("CREATE INDEX notes_uid ON notes(user_id,uid)")
            c.execute("CREATE INDEX notes_gid ON notes(gid) WHERE gid IS NOT NULL")
            # Beim Löschen eines ganzen Benutzers bleibt bei Google alles stehen
            c.execute("CREATE TRIGGER notes_gone AFTER DELETE ON notes WHEN old.gid IS NOT NULL AND "
                      "EXISTS(SELECT 1 FROM users WHERE id=old.user_id) BEGIN "
                      "INSERT INTO google_gone(user_id,gcal,gid) VALUES(old.user_id,old.gcal,old.gid); END")
            c.execute("PRAGMA user_version=2")
        if c.execute("PRAGMA user_version").fetchone()[0] < 3:
            for name, kind in LINKS.items():
                c.execute(f"ALTER TABLE notes ADD COLUMN {name} {kind}")
            c.execute("UPDATE notes SET pos=id WHERE kind='link'")
            split_categories(c)
            if c.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Umstellung der Kategorien fehlgeschlagen")
            c.execute("PRAGMA user_version=3")
        if c.execute("PRAGMA user_version").fetchone()[0] < 4:
            categories_per_tool(c)
            if c.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Umstellung der Kategorien fehlgeschlagen")
            c.execute("PRAGMA user_version=4")
        if c.execute("PRAGMA user_version").fetchone()[0] < 5:
            there = {r["name"] for r in c.execute("PRAGMA table_info(notes)")}
            for name, kind in ((k, v) for k, v in CALDAV.items() if k not in there):
                c.execute(f"ALTER TABLE notes ADD COLUMN {name} {kind}")
            c.execute("PRAGMA user_version=5")
        if c.execute("PRAGMA user_version").fetchone()[0] < 6:  # Seit 1.7.1: Kalendereintrag auch unter Termine zeigen
            if not any(r["name"] == "listed" for r in c.execute("PRAGMA table_info(notes)")):
                c.execute("ALTER TABLE notes ADD COLUMN listed INTEGER NOT NULL DEFAULT 0")
            c.execute("PRAGMA user_version=6")
        if c.execute("PRAGMA user_version").fetchone()[0] < 7:  # Seit 1.9.0: Kalender immer unter Termine und Abos immer ganztägig zeigen
            there = {r["name"] for r in c.execute("PRAGMA table_info(calendars)")}
            for name in {"listed", "all_day"} - there:
                c.execute(f"ALTER TABLE calendars ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")
            c.execute("PRAGMA user_version=7")
        if c.execute("PRAGMA user_version").fetchone()[0] < 8:  # Seit 1.12.0: Listen können Einkaufslisten sein
            if not any(r["name"] == "shop" for r in c.execute("PRAGMA table_info(notes)")):
                c.execute("ALTER TABLE notes ADD COLUMN shop INTEGER NOT NULL DEFAULT 0")
            c.execute("PRAGMA user_version=8")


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
