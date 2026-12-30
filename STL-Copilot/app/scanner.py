"""Liest die Ordner ein. Schreibt nie in die Bibliothek und folgt keinen symbolischen Links."""
import fnmatch
import logging
import os
import re
import threading
import time
import unicodedata

from . import db, patience

log = logging.getLogger("stl-copilot.scan")
KINDS = {
    "mesh": ".stl .3mf .obj .step .stp .glb",
    "gcode": ".gcode .gco .g .bgcode",
    "image": ".jpg .jpeg .png .webp .gif .bmp .svg .avif",
    "pdf": ".pdf",
    "markdown": ".md .markdown",
    "text": ".txt .csv .json .yaml .yml .ini .cfg .log .xml .scad .py .ino .cpp .h .html .htm",
    "video": ".mp4 .webm .mov .m4v",
    "audio": ".mp3 .ogg .wav .m4a",
    "archive": ".zip",
    "cad": ".f3d .f3z .fcstd .blend .skp .dxf .dwg .iges .igs .sldprt .sldasm .ipt .shapr .amf .ply "
           ".sc .scprt .scasm .scdwg .scdwgt .solidcraft .slddrw .iam .3dm",
}
# CAD-Dateien, in denen meist ein fertiges Vorschaubild steckt
CAD_IMAGE = set(".f3d .f3z .fcstd .sc .scprt .scasm .scdwg .solidcraft".split())
BY_EXT = {e: k for k, exts in KINDS.items() for e in exts.split()}
DESC_ORDER = ["beschreibung.md", "readme.md", "description.md", "index.md"]
COVER_NAMES = ("cover", "titel", "title", "vorschau", "preview", "folder", "ordner")
# Unterordner mit solchen Namen gehören zum Projekt darüber
PART_DIRS = {"stl", "stls", "3mf", "obj", "step", "stp", "cad", "gcode", "g-code", "files", "dateien", "modelle",
             "models", "images", "image", "bilder", "fotos", "photos", "docs", "doku", "teile", "parts", "gehaeuse", "gehause", "case"}

lock = threading.RLock()
wake = threading.Event()
state = {"running": False, "library": "", "seen": 0, "finished": None, "skipped": 0, "warnings": []}
_noted = set()


def fold(s):
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c))


def sort_key(name):
    return re.sub(r"\d+", lambda m: m.group().lstrip("0").rjust(10, "0")[:40], fold(name))


def classify(name):
    low = name.lower()
    if low.endswith(".gcode.3mf"):
        return "gcode", ".gcode.3mf"
    ext = os.path.splitext(low)[1]
    return BY_EXT.get(ext, "other"), ext


def patterns(lib):
    lines = (db.settings()["excludes"] + "\n" + lib["excludes"]).splitlines()
    return [fold(x.strip()) for x in lines if x.strip()]


def excluded(rel, name, pats):
    if name.startswith("."):
        return True
    n, r = fold(name), fold(rel)
    return any(fnmatch.fnmatchcase(n, p) or fnmatch.fnmatchcase(r, p.strip("/")) for p in pats)


def stamp(st):
    """Änderungszeit in Mikrosekunden: genau genug für schnelle Änderungen und in JavaScript noch eine ganze Zahl."""
    return st.st_mtime_ns // 1000


def update_file(c, old, size, mtime, new):
    if not old["stamp"] and (old["size"], old["mtime"]) == (size, mtime):
        # Datenbank aus der Zeit vor 1.8.0: die Datei ist dieselbe, ihre Druckangaben gelten weiter
        c.execute("UPDATE print_info SET mtime=? WHERE entry_id=? AND mtime=?", (new, old["id"], mtime))
    c.execute("UPDATE entries SET size=?, mtime=?, stamp=? WHERE id=?", (size, mtime, new, old["id"]))


def sync(e, st):
    """Eintrag einer Datei auf den Stand der Festplatte bringen, auch zwischen zwei Durchläufen."""
    size, mtime, new = st.st_size, int(st.st_mtime), stamp(st)
    if (e["size"], e["stamp"]) == (size, new):
        return e
    with db.transaction() as c:
        update_file(c, e, size, mtime, new)
    return {**e, "size": size, "mtime": mtime, "stamp": new}


def note(lib, rel, err):
    """Hinweis für den Verwalter, je Stelle nur einmal pro Durchlauf."""
    if (lib["id"], rel) in _noted:
        return
    _noted.add((lib["id"], rel))
    log.warning("Übersprungen: %s/%s (%s)", lib["name"], rel, err)
    state["skipped"] += 1
    state["warnings"] = (state["warnings"] + [
        {"path": f"{lib['name']}/{rel}".rstrip("/"), "stuck": isinstance(err, patience.Stuck), "why": err.strerror or str(err)}])[-20:]


def children(path, rel, pats, skip=(), at=None):
    """(name, rel, is_dir, size, mtime, stamp) aller sichtbaren Einträge und (rel, Fehler) für alles, was gerade nicht
    lesbar ist. Steht der Ordner selbst darin, fehlt der Rest der Liste. `at` zeigt von außen, wo es gerade steht."""
    out, unread = [], []
    at = {} if at is None else at
    with os.scandir(path) as it:
        while True:
            at.update(rel=None, n=at.get("n", 0) + 1)
            try:
                e = next(it, None)
            except OSError as err:
                unread.append((rel, err))
                break
            if e is None:
                break
            crel = f"{rel}/{e.name}" if rel else e.name
            if crel in skip:
                continue
            at["rel"] = crel
            try:
                e.name.encode("utf-8")
                if e.is_symlink() or e.is_junction() or excluded(crel, e.name, pats):
                    continue
                if e.is_dir(follow_symlinks=False):
                    out.append((e.name, crel, 1, 0, 0, 0))
                elif e.is_file(follow_symlinks=False):
                    st = e.stat(follow_symlinks=False)
                    out.append((e.name, crel, 0, st.st_size, int(st.st_mtime), stamp(st)))
            except UnicodeEncodeError:
                log.warning("Name nicht lesbar, übersprungen: %r", crel)
            except OSError as err:
                unread.append((crel, err))
    return out, unread


def listing(lib, rel, pats):
    """Wie children, aber eine Datei, die nicht antwortet, hält nicht den ganzen Durchlauf auf."""
    path = os.path.join(lib["path"], rel) if rel else lib["path"]
    skip = {r: patience.Stuck() for r in patience.hanging(lib["id"])}
    if rel in skip:
        raise skip[rel]
    while True:
        at = {}
        try:
            out, unread = patience.call(lib["id"], lambda: at.get("rel") or rel, children, path, rel, pats, set(skip), at,
                                        moved=lambda: at.get("n"))
        except patience.Stuck as err:
            stuck = at.get("rel")
            if not stuck or stuck in skip or stuck not in patience.hanging(lib["id"]):
                raise
            skip[stuck] = err
            continue
        return out, unread + [(r, err) for r, err in skip.items() if r.rpartition("/")[0] == rel and r]


def _walk(lib, start, recursive):
    """Gleicht ab `start` (relativer Pfad) mit dem Index ab. True, wenn sich etwas geändert hat,
    None, wenn sich `start` selbst nicht lesen lässt."""
    pats = patterns(lib)
    known = {r["rel"]: r for r in db.all_(
        "SELECT id,rel,parent,is_dir,size,mtime,stamp FROM entries WHERE lib=?", lib["id"])}
    if "" not in known:
        cur = db.run("INSERT INTO entries(lib,rel,name,skey,search,is_dir,kind,ext) VALUES(?,?,?,?,?,1,'dir','')",
                     lib["id"], "", lib["name"], sort_key(lib["name"]), fold(lib["name"]))
        known[""] = {"id": cur.lastrowid, "rel": "", "is_dir": 1}
    seen, changed, failed = set(), False, []
    stack = [start]
    while stack:
        rel = stack.pop()
        parent = known[rel]["id"]
        try:
            kids, unread = listing(lib, rel, pats)
        except OSError as err:
            # Nicht lesbar heißt nicht gelöscht: vorhandene Einträge bleiben stehen
            failed.append(rel)
            note(lib, rel, err)
            if rel == start:
                return None
            continue
        for r, err in unread:
            note(lib, r, err)
        unread = [r for r, _ in unread]
        if rel == start and rel in unread and not kids:
            return None
        # Bricht die Verbindung mittendrin ab, bleiben die betroffenen Einträge ebenfalls stehen
        seen.update(unread)
        failed += unread
        with db.transaction() as c:
            for name, crel, is_dir, size, mtime, new in kids:
                seen.add(crel)
                old = known.get(crel)
                if old and old["is_dir"] != is_dir:
                    c.execute("DELETE FROM entries WHERE id=?", (old["id"],))
                    old = None
                if old is None:
                    kind, ext = ("dir", "") if is_dir else classify(name)
                    cur = c.execute(
                        "INSERT INTO entries(lib,parent,rel,name,skey,search,is_dir,kind,ext,size,mtime,stamp) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (lib["id"], parent, crel, name, sort_key(name), fold(crel), is_dir, kind, ext, size, mtime, new))
                    known[crel] = {"id": cur.lastrowid, "rel": crel, "is_dir": is_dir, "new": True}
                    changed = True
                elif not is_dir and (old["size"], old["stamp"]) != (size, new):
                    update_file(c, old, size, mtime, new)
                    changed = True
                if is_dir and (recursive or known[crel].get("new")):
                    stack.append(crel)
        state["seen"] += len(kids)
    prefix = start + "/" if start else ""
    gone = []
    for rel, r in known.items():
        if not rel or rel in seen or r.get("new") or not rel.startswith(prefix):
            continue
        if not recursive and "/" in rel[len(prefix):]:
            continue
        if any(not f or rel.startswith(f + "/") for f in failed):
            continue
        gone.append((r["id"],))
    if gone:
        with db.transaction() as c:
            c.executemany("DELETE FROM entries WHERE id=?", gone)
        changed = True
    return changed


def _cover_rank(r):
    if r["kind"] == "image":
        return 0 if fold(r["name"]).startswith(COVER_NAMES) else 2
    if r["kind"] == "cad" and r["ext"] in CAD_IMAGE and r["size"]:
        return 4
    return {"mesh": 1, "gcode": 3, "pdf": 5, "video": 6}.get(r["kind"], 99)


def _aggregate(lib):
    """Summen, Titelbild, Projekt-Erkennung und Beschreibung je Ordner."""
    rows = db.all_("SELECT id,parent,rel,name,skey,search,is_dir,kind,ext,size,mtime,files,models,project,cover,"
                   "desc_id,desc_mtime FROM entries WHERE lib=?", lib["id"])
    kids = {}
    for r in rows:
        kids.setdefault(r["parent"], []).append(r)
    dirs = [r for r in rows if r["is_dir"]]
    dirs.sort(key=lambda r: -(r["rel"].count("/") + 1 if r["rel"] else 0))
    agg, updates = {}, []
    for d in dirs:
        ch = sorted(kids.get(d["id"], []), key=lambda r: r["skey"])
        files, subs = [r for r in ch if not r["is_dir"]], [r for r in ch if r["is_dir"]]
        models = sum(r["kind"] in ("mesh", "gcode") for r in files)
        best = min(((_cover_rank(r), 0, i, r["id"]) for i, r in enumerate(files)), default=(99, 0, 0, None))
        for i, s in enumerate(subs):
            a = agg[s["id"]]
            # ein eigenes Titelbild gilt nur für den Ordner selbst, darüber zählt es als normales Bild
            best = min(best, (a["rank"] or 2, a["depth"] + 1, i, a["cover"]), key=lambda b: b[:3])
        mds = {r["name"].lower(): r for r in files if r["kind"] == "markdown"}
        desc = next((mds[n] for n in DESC_ORDER if n in mds), next(iter(mds.values()), None))
        is_part = fold(d["name"]) in PART_DIRS
        project = bool(d["rel"]) and not is_part and (
            models > 0 or any(fold(s["name"]) in PART_DIRS and agg[s["id"]]["models"] for s in subs))
        a = agg[d["id"]] = {
            "files": len(files) + sum(agg[s["id"]]["files"] for s in subs),
            "models": models + sum(agg[s["id"]]["models"] for s in subs),
            "size": sum(r["size"] for r in files) + sum(agg[s["id"]]["size"] for s in subs),
            "mtime": max([r["mtime"] for r in files] + [agg[s["id"]]["mtime"] for s in subs], default=0),
            "project": int(project), "cover": best[3] if best[0] < 99 else None, "rank": best[0], "depth": best[1],
            "desc_id": desc["id"] if desc else None, "desc_mtime": desc["mtime"] if desc else None}
        cols = ("files", "models", "size", "mtime", "project", "cover", "desc_id", "desc_mtime")
        if any(d[c] != a[c] for c in cols):
            text = None
            if (d["desc_id"], d["desc_mtime"]) != (a["desc_id"], a["desc_mtime"]):
                try:
                    text = patience.call(patience.reads(lib["id"]), desc["rel"], _read,
                                         os.path.join(lib["path"], desc["rel"]), 40_000) if desc else ""
                except OSError as err:
                    # Beim nächsten Durchlauf noch einmal versuchen, bis dahin gilt der alte Text
                    note(lib, desc["rel"], err)
                    text = None if d["desc_id"] == a["desc_id"] else ""
                    a["desc_mtime"] = None
            updates.append(([a[c] for c in cols], text, d))
    with db.transaction() as c:
        for vals, text, d in updates:
            c.execute("UPDATE entries SET files=?,models=?,size=?,mtime=?,project=?,cover=?,desc_id=?,desc_mtime=? "
                      "WHERE id=?", (*vals, d["id"]))
            if text is not None:
                base = fold(d["rel"] or d["name"])
                c.execute("UPDATE entries SET descr=?, search=? WHERE id=?", (text, base + "\n" + fold(text), d["id"]))


def read_text(path, limit=400_000):
    try:
        return _read(path, limit)
    except OSError:
        return ""


def _read(path, limit):
    with open(path, "rb") as f:
        raw = f.read(limit)
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        # abgeschnittenes letztes Zeichen ist noch UTF-8
        if err.start >= len(raw) - 4:
            return raw[:err.start].decode("utf-8-sig", "replace")
        return raw.decode("cp1252", "replace")


def reachable(lib):
    """Ein leerer Einhängepunkt (Laufwerk nicht da) darf den Index nicht löschen."""
    def anything():
        with os.scandir(lib["path"]) as it:
            return next(it, None) is not None
    try:
        if patience.call(lib["id"], "", anything):
            return True
    except OSError as err:
        note(lib, "", err)
        return False
    return not db.one("SELECT 1 FROM entries WHERE lib=? AND rel<>'' LIMIT 1", lib["id"])


def scan_library(lib):
    with lock:
        if not reachable(lib) or _walk(lib, "", True) is None:
            db.run("UPDATE libraries SET status='fehlt' WHERE id=?", lib["id"])
            return
        _aggregate(lib)
        db.run("UPDATE libraries SET status='ok', scanned=? WHERE id=?", int(time.time()), lib["id"])


def reclassify():
    """Schon eingelesene Dateien neu einordnen, wenn eine neue Version weitere Endungen kennt."""
    for ext in KINDS["cad"].split():
        db.run("UPDATE entries SET kind='cad' WHERE kind='other' AND ext=?", ext)


def scan_all():
    with lock:
        state.update(running=True, seen=0, skipped=0, warnings=[])
        _noted.clear()
        try:
            for lib in db.all_("SELECT * FROM libraries ORDER BY id"):
                state["library"] = lib["name"]
                scan_library(lib)
        finally:
            state.update(running=False, library="", finished=int(time.time()))


def refresh(entry):
    """Schneller Abgleich eines einzelnen Ordners beim Öffnen."""
    if not lock.acquire(timeout=0.2):
        return
    try:
        lib = db.one("SELECT * FROM libraries WHERE id=?", entry["lib"])
        if lib and reachable(lib) and _walk(lib, entry["rel"], False):
            _aggregate(lib)
    finally:
        lock.release()


def _background(stop):
    from . import dupes, previews
    try:
        dupes.prepare(stop)
    except Exception:
        log.exception("Suche nach doppelten Dateien fehlgeschlagen")
    previews.prepare(stop)


def loop(stop):
    from . import makerworld, previews
    worker = None
    while not stop.is_set():
        wake.clear()
        try:
            scan_all()
            makerworld.match()
            previews.cleanup()
            if not (worker and worker.is_alive()):
                worker = threading.Thread(target=_background, args=(stop,), daemon=True)
                worker.start()
        except Exception:
            log.exception("Einlesen fehlgeschlagen")
        minutes = db.settings()["scan_minutes"]
        wake.wait(minutes * 60 if minutes else None)
