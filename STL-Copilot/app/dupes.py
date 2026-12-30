"""Doppelte Dateien finden: gleicher Inhalt, egal wie die Datei heißt oder wo sie liegt. Es wird nur gelesen."""
import hashlib
import logging
import os

from . import db, desktop, patience
from .scanner import stamp

log = logging.getLogger("stl-copilot.doppelt")
KINDS = "('mesh','gcode','cad','archive')"
state = {"running": False, "done": 0, "total": 0}
VALID = "JOIN hashes h ON h.entry_id=e.id AND h.size=e.size AND h.stamp=e.stamp"


def _read(path, at=None):
    """Prüfsumme und Kennung auf der Festplatte; None, wenn die Datei sich währenddessen ändert."""
    with open(path, "rb") as f:
        a, h = os.fstat(f.fileno()), hashlib.sha256()
        while chunk := f.read(1 << 20):
            h.update(chunk)
            if at is not None:
                at["n"] = at.get("n", 0) + 1
        b = os.fstat(f.fileno())
    if (a.st_size, a.st_mtime_ns) != (b.st_size, b.st_mtime_ns):
        return None
    # Dieselbe Datei kann über zwei Bibliotheken sichtbar sein und ist dann keine Kopie
    return h.hexdigest(), f"{a.st_dev}:{a.st_ino}" if a.st_ino else path, a.st_size, stamp(a)


def prepare(stop):
    """Nur Dateien mit gleicher Größe können gleich sein, alle anderen werden gar nicht erst gelesen."""
    rows = db.all_(f"SELECT e.id,e.lib,e.rel,e.size,e.stamp,l.path FROM entries e JOIN libraries l ON l.id=e.lib "
                   f"WHERE e.is_dir=0 AND e.size>0 AND e.kind IN {KINDS} AND e.size IN (SELECT size FROM entries "
                   f"WHERE is_dir=0 AND size>0 AND kind IN {KINDS} GROUP BY size HAVING COUNT(*)>1) "
                   "AND NOT EXISTS(SELECT 1 FROM hashes h WHERE h.entry_id=e.id AND h.size=e.size AND h.stamp=e.stamp) ORDER BY e.size")
    state.update(running=True, done=0, total=len(rows))
    try:
        for r in rows:
            if stop.is_set():
                return
            path, at = os.path.join(r["path"], r["rel"]), {}
            if desktop.cloud_only(path):
                state["done"] += 1
                continue
            try:
                got = patience.call(patience.reads(r["lib"]), path, _read, path, at, moved=lambda: at.get("n"))
                if got and got[2:] == (r["size"], r["stamp"]):
                    db.run("INSERT OR REPLACE INTO hashes(entry_id,size,stamp,sum,node) SELECT id,?,?,?,? FROM entries WHERE id=?",
                           r["size"], r["stamp"], got[0], got[1], r["id"])
            except OSError as err:
                log.info("Nicht lesbar: %s (%r)", r["rel"], err)
            state["done"] += 1
    finally:
        state["running"] = False


def groups(page=1, per_page=25):
    """Gruppen gleicher Dateien, die mit dem meisten doppelt belegten Platz zuerst."""
    base = (f"SELECT h.sum AS sum, MAX(e.size) AS size, COUNT(DISTINCT h.node) AS n FROM entries e {VALID} "
            "GROUP BY h.sum HAVING COUNT(DISTINCT h.node)>1")
    all_ = db.one(f"SELECT COUNT(*) AS groups, COALESCE(SUM((n-1)*size),0) AS bytes, COALESCE(SUM(n-1),0) AS files FROM ({base})")
    rows = db.all_(f"{base} ORDER BY (COUNT(DISTINCT h.node)-1)*MAX(e.size) DESC, h.sum LIMIT ? OFFSET ?", per_page, (page - 1) * per_page)
    return {**all_, "items": [{"size": r["size"], "ids": _ids(r["sum"])} for r in rows]}


def _ids(sum_):
    return [r["id"] for r in db.all_(f"SELECT MIN(e.id) AS id FROM entries e {VALID} WHERE h.sum=? GROUP BY h.node "
                                     "ORDER BY MIN(e.mtime), MIN(e.skey)", sum_)]


def others(entry):
    """Weitere Dateien mit demselben Inhalt."""
    own = db.one(f"SELECT h.sum,h.node FROM entries e {VALID} WHERE e.id=?", entry["id"])
    if not own:
        return []
    return [r["id"] for r in db.all_(f"SELECT MIN(e.id) AS id FROM entries e {VALID} WHERE h.sum=? AND h.node<>? GROUP BY h.node "
                                     "ORDER BY MIN(e.skey)", own["sum"], own["node"])]
