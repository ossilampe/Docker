"""Schlagwörter und „Schon gedruckt“. Beides steht nur in der Datenbank, die Druckdateien bleiben unverändert."""
from . import db
from .scanner import fold

MAX = 40


def clean(names):
    """Eingaben mit Komma trennen, Leerraum und # entfernen, gleiche Wörter zusammenfassen."""
    out = {}
    for part in ",".join(names).split(","):
        word = " ".join(part.replace("\x1f", " ").split()).lstrip("#").strip()[:MAX].strip()
        if word:
            out.setdefault(fold(word), word)
    return out


def all_tags():
    return db.all_("SELECT MIN(t.tag) AS tag, COUNT(*) AS n FROM tags t JOIN entries e ON e.lib=t.lib AND e.rel=t.rel "
                   "GROUP BY t.key ORDER BY t.key")


def change_tags(entries, add, remove):
    add, remove = clean(add), clean(remove)
    # „bad“ und „Bad“ sind dasselbe Schlagwort: die vorhandene Schreibweise gilt
    for key in add:
        known = db.one("SELECT tag FROM tags WHERE key=? LIMIT 1", key)
        add[key] = known["tag"] if known else add[key]
    with db.transaction() as c:
        for e in entries:
            c.executemany("DELETE FROM tags WHERE lib=? AND rel=? AND key=?", [(e["lib"], e["rel"], k) for k in remove])
            c.executemany("INSERT OR IGNORE INTO tags(lib,rel,key,tag) VALUES(?,?,?,?)",
                          [(e["lib"], e["rel"], k, v) for k, v in add.items()])


def set_printed(entries, on, day, note):
    with db.transaction() as c:
        for e in entries:
            c.execute("DELETE FROM printed WHERE lib=? AND rel=?", (e["lib"], e["rel"]))
            if on:
                c.execute("INSERT INTO printed(lib,rel,day,note) VALUES(?,?,?,?)", (e["lib"], e["rel"], day, " ".join(note.split())))
