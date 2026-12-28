"""Abgleich mit MakerWorld: Welche Projekte sind im eigenen Profil schon veröffentlicht?

Gelesen werden nur öffentliche Angaben, ohne Anmeldung und ohne Passwort. Zugeordnet wird über Dateinamen und
genaue Dateigrößen, die MakerWorld zu jedem Modell nennt. Übertragen wird nur die Nummer des Profils oder Modells.
"""
import json
import logging
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher

from lxml import html as lxml_html

from . import VERSION, db
from .scanner import PART_DIRS, fold

log = logging.getLogger("stl-copilot.makerworld")
API = "https://makerworld.com/api/v1/design-service"
SITE = "https://makerworld.com/en"
PAUSE = 1.0  # Sekunden zwischen zwei Abfragen, damit MakerWorld nicht belastet wird
DAY = 86400
SURE = 6
LINKED = "('auto','hand')"
state = {"running": False, "done": 0, "total": 0, "error": None, "finished": None, "written": 0}
_start = threading.Lock()


class Refused(Exception):
    """Text ist der Schlüssel der Fehlermeldung."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def fetch(path):
    head = {"User-Agent": f"stl-copilot/{VERSION} (+https://github.com/ossilampe/Docker)", "Accept": "application/json"}
    try:
        with _opener.open(urllib.request.Request(API + path, headers=head), timeout=20) as r:
            return json.loads(r.read(20_000_000))
    except urllib.error.HTTPError as err:
        log.warning("MakerWorld antwortet mit %s", err.code)
        raise Refused("mw_unbekannt" if err.code == 404 else "mw_abgelehnt")
    except (OSError, ValueError) as err:
        log.warning("MakerWorld nicht erreichbar: %r", err)
        raise Refused("mw_fehler")


# ---------------------------------------------------------------- Konto
def config():
    r = db.one("SELECT value FROM settings WHERE key='makerworld'")
    return {"uid": None, "name": None, "auto_md": False, **(json.loads(r["value"]) if r else {})}


def resolve(text):
    """Kontonummer, Profil-Link mit Nummer oder Link zu einem eigenen Modell."""
    text = text.strip()
    model = re.search(r"makerworld\.com(?:\.cn)?/(?:[a-z-]+/)?models/(\d{1,12})", text)
    if model:
        who = fetch(f"/design/{model[1]}").get("designCreator") or {}
        if not who.get("uid"):
            raise Refused("mw_unbekannt")
        return int(who["uid"]), who.get("name") or str(who["uid"])
    uid = re.fullmatch(r"\d{4,20}", text) or re.search(r"makerworld\.com/(?:[a-z-]+/)?u/(\d{4,20})", text)
    if not uid:
        # Einen Namen kann MakerWorld nicht nachschlagen, aber mit dem Konto aus den eigenen Projekten vergleichen
        name = re.search(r"makerworld\.com/(?:[a-z-]+/)?@([^/?#\s]+)", text) or re.fullmatch(r"@?([^/?#\s@]+)", text)
        own = guess_account()
        if name and own:
            hits = fetch(f"/published/{own}/design?limit=1&offset=0").get("hits") or [{}]
            who = hits[0].get("designCreator") or {}
            if fold(name[1]) in {fold(str(who.get(k) or "")) for k in ("name", "handle")}:
                return int(own), who["name"]
        raise Refused("mw_name")
    uid = int(uid[uid.lastindex or 0])
    hits = fetch(f"/published/{uid}/design?limit=1&offset=0").get("hits") or []
    if not hits:
        raise Refused("mw_leer")
    return uid, (hits[0].get("designCreator") or {}).get("name") or str(uid)


def set_account(uid, name, auto_md):
    if uid != config()["uid"]:
        with db.transaction() as c:
            c.execute("DELETE FROM mw_links")
            c.execute("DELETE FROM mw_models")
        state.update(done=0, total=0, error=None, finished=None, written=0)
    db.put_setting("makerworld", {"uid": uid, "name": name, "auto_md": auto_md})


def guess_account():
    """Bambu Studio schreibt die Kontonummer in jedes gespeicherte Projekt: die häufigste ist wohl die eigene."""
    from . import origin
    seen = Counter()
    for r in db.all_("SELECT l.path,e.rel FROM entries e JOIN libraries l ON l.id=e.lib WHERE e.ext='.3mf' AND e.size>0 "
                     "ORDER BY e.mtime DESC LIMIT 40"):
        try:
            seen[origin._from_3mf(f"{r['path']}/{r['rel']}").get("account")] += 1
        except Exception:
            continue
    seen.pop(None, None)
    top = seen.most_common(1)
    return top[0][0] if top and top[0][1] >= 2 else None


# ---------------------------------------------------------------- Abgleich
def _time(text):
    try:
        return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())
    except (ValueError, AttributeError):
        return None


def sync(write=None):
    """Modell-Liste laden, Einzelheiten nur für neue und geänderte Modelle, dann zuordnen."""
    if not _start.acquire(blocking=False):
        return
    try:
        conf = config()
        if not conf["uid"]:
            return
        state.update(running=True, done=0, total=0, error=None, written=0)
        items, total = {}, 1
        for offset in range(0, 3000, 100):
            page = fetch(f"/published/{conf['uid']}/design?limit=100&offset={offset}")
            total = int(page.get("total") or 0)
            hits = page.get("hits") or []
            items.update({int(h["id"]): h for h in hits})
            if len(items) >= total or not hits:
                break
            time.sleep(PAUSE)
        known = {r["id"]: r["stamp"] for r in db.all_("SELECT id,stamp FROM mw_models")}
        if len(items) >= total:
            for gone in set(known) - set(items):
                db.run("DELETE FROM mw_models WHERE id=?", gone)
        stamp = {i: f"{h.get('title')}|{h.get('license')}|{h.get('userLastUpdateTime')}" for i, h in items.items()}
        todo = [i for i in items if known.get(i) != stamp[i]]
        state["total"] = len(todo)
        for i in todo:
            if config()["uid"] != conf["uid"]:
                return
            d = fetch(f"/design/{i}")
            ext = d.get("designExtension") or {}
            files = [[m.get("modelName") or "", int(m.get("modelSize") or 0)] for m in ext.get("model_files") or []]
            pics = [p.get("name") or "" for k in ("design_pictures", "real_pictures") for p in ext.get(k) or []]
            db.run("INSERT OR REPLACE INTO mw_models(id,stamp,title,license,created,downloads,summary,files,pictures,tags) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?)", i, stamp[i], " ".join((d.get("title") or str(i)).split()),
                   d.get("license") or "", _time(d.get("createTime")), 0, d.get("summary") or "", json.dumps(files),
                   json.dumps(pics), json.dumps([x for x in d.get("tags") or [] if isinstance(x, str)]))
            state["done"] += 1
            if state["done"] % 10 == 0:
                match()  # schon Gefundenes gleich zeigen
            time.sleep(PAUSE)
        for i, h in items.items():
            db.run("UPDATE mw_models SET downloads=? WHERE id=?", int(h.get("downloadCount") or 0), i)
        match()
        if conf["auto_md"] and write:
            describe_all(write)
        state["finished"] = int(time.time())
    except Refused as err:
        state["error"] = str(err)
        match()
    except Exception:
        log.exception("Abgleich fehlgeschlagen")
        state["error"] = "mw_fehler"
    finally:
        state["running"] = False
        _start.release()


def start(write):
    if config()["uid"] and not state["running"]:
        state.update(running=True, error=None)
        threading.Thread(target=sync, args=(write,), daemon=True).start()


def daily(stop, write):
    """Einmal am Tag nachsehen, solange ein Konto eingetragen ist."""
    last = 0
    while not stop.wait(60):
        if config()["uid"] and time.time() - max(last, state["finished"] or 0) > DAY:
            last = time.time()
            sync(write)


# ---------------------------------------------------------------- Zuordnen
def _key(name):
    return unicodedata.normalize("NFC", name).casefold().strip()


def _words(text):
    text = fold(text.replace("ß", "ss"))
    for a, b in (("ae", "a"), ("oe", "o"), ("ue", "u")):
        text = text.replace(a, b)
    return [w for w in re.findall(r"[a-z]{3,}|\d+", text) if w not in ("fur", "for", "mit", "the", "und", "and", "meine", "mein")]


def similar(title, folder):
    """0 bis 1: wie gut ein Ordnername zu einem Titel passt."""
    want, best = _words(folder), 0
    for part in [title, *title.split("|")]:
        have = _words(part)
        if not want or not have:
            continue
        hits = [max(1.0 if (len(w) > 3 and (w in h or (len(h) > 3 and h in w))) else SequenceMatcher(None, w, h).ratio()
                    for h in have) for w in want]
        share = sum(x for x in hits if x >= 0.8) / len(want)
        best = max(best, SequenceMatcher(None, "".join(want), "".join(have)).ratio(), 0.9 * share)
    return best


def match():
    models = db.all_("SELECT id,title,files,pictures FROM mw_models")
    if not models:
        return
    dirs = {r["id"]: r for r in db.all_("SELECT id,lib,parent,rel,name,project FROM entries WHERE is_dir=1")}
    home = {}

    def project_of(i):
        """Projektordner zu einer Datei: über „STL“, „bilder“ und ähnliche hinweg."""
        if i not in home:
            d = dirs.get(i)
            while d and d["rel"] and not d["project"] and d["parent"] in dirs and dirs[d["parent"]]["rel"]:
                d = dirs[d["parent"]]
            while d and fold(d["name"]) in PART_DIRS and dirs.get(d["parent"], {}).get("rel"):
                d = dirs[d["parent"]]
            home[i] = d["id"] if d and d["rel"] else None
        return home[i]

    exact, by_size, pics = {}, {}, {}
    for r in db.all_("SELECT parent,name,ext,size,kind FROM entries WHERE is_dir=0 AND size>0"):
        where = project_of(r["parent"])
        if not where:
            continue
        exact.setdefault((_key(r["name"]), r["size"]), set()).add(where)
        if r["ext"] in (".f3d", ".f3z", ".3mf", ".step", ".stp") and r["size"] > 20_000:
            by_size.setdefault((r["ext"], r["size"]), set()).add(where)
        if r["kind"] == "image" and re.search(r"\d{8}", r["name"]):
            pics.setdefault(_key(r["name"]), set()).add(where)
    fixed = db.all_("SELECT lib,rel,model,state FROM mw_links WHERE state IN ('hand','nein')")
    no = {(r["lib"], r["rel"], r["model"]) for r in fixed if r["state"] == "nein"}
    by_hand = {r["model"] for r in fixed if r["state"] == "hand"}
    new, open_ = {}, []
    for m in models:
        if m["id"] in by_hand:
            continue
        votes = Counter()
        for name, size in {(_key(n), s) for n, s in json.loads(m["files"])}:
            hit = exact.get((name, size))
            for d in hit or by_size.get(("." + name.rsplit(".", 1)[-1], size), ()):
                votes[d] += 10 if hit else 6
        for name in {_key(re.sub(r"_[0-9a-f]{8}-[0-9a-f-]{27}(?=\.)", "", p)) for p in json.loads(m["pictures"])}:
            for d in pics.get(name, ()):
                votes[d] += 6
        ranked = sorted((d for d in votes if (dirs[d]["lib"], dirs[d]["rel"], m["id"]) not in no),
                        key=lambda d: (-votes[d], -similar(m["title"], dirs[d]["name"]), len(dirs[d]["rel"])))
        if ranked and votes[ranked[0]] >= SURE:
            new[(dirs[ranked[0]]["lib"], dirs[ranked[0]]["rel"], m["id"])] = "auto"
        else:
            open_.append(m)
    # Rest nur vorschlagen: allein der Name ist zu unsicher
    projects = [d for d in dirs.values() if d["rel"] and fold(d["name"]) not in PART_DIRS]
    for m in open_:
        rank = sorted(((similar(m["title"], d["name"]), d) for d in projects if (d["lib"], d["rel"], m["id"]) not in no),
                      key=lambda x: -x[0])[:1]
        if rank and rank[0][0] >= 0.62:
            new[(rank[0][1]["lib"], rank[0][1]["rel"], m["id"])] = "vielleicht"
    with db.transaction() as c:
        old = {(r["lib"], r["rel"], r["model"]) for r in
               c.execute("SELECT lib,rel,model FROM mw_links WHERE state IN ('auto','vielleicht')")}
        c.executemany("DELETE FROM mw_links WHERE lib=? AND rel=? AND model=?", old - set(new))
        c.executemany("INSERT INTO mw_links(lib,rel,model,state) VALUES(?,?,?,?) ON CONFLICT(lib,rel,model) "
                      "DO UPDATE SET state=excluded.state WHERE state IN ('auto','vielleicht')", [(*k, v) for k, v in new.items()])


def link(entry, model, on):
    """Zuordnung von Hand; sie bleibt bei jedem Abgleich erhalten."""
    if not db.one("SELECT 1 FROM mw_models WHERE id=?", model):
        raise Refused("mw_unbekannt")
    if on:
        db.run("DELETE FROM mw_links WHERE model=? AND state IN ('auto','vielleicht')", model)
    db.run("INSERT INTO mw_links(lib,rel,model,state) VALUES(?,?,?,?) ON CONFLICT(lib,rel,model) DO UPDATE SET state=excluded.state",
           entry["lib"], entry["rel"], model, "hand" if on else "nein")
    if not on:
        match()


def _public(m):
    return {"id": m["id"], "title": m["title"], "url": f"{SITE}/models/{m['id']}", "license": m["license"],
            "created": m["created"], "downloads": m["downloads"]}


def of_folder(entry, states=LINKED):
    return [_public(m) for m in db.all_("SELECT m.* FROM mw_links l JOIN mw_models m ON m.id=l.model WHERE l.lib=? AND l.rel=? "
                                        f"AND l.state IN {states} ORDER BY m.created", entry["lib"], entry["rel"])]


def overview():
    links = {}
    for r in db.all_("SELECT l.model,l.state,e.id,e.rel FROM mw_links l JOIN entries e ON e.lib=l.lib AND e.rel=l.rel "
                     "WHERE l.state<>'nein' ORDER BY e.skey"):
        links.setdefault(r["model"], []).append({"id": r["id"], "rel": r["rel"], "sure": r["state"] != "vielleicht"})
    return [{**_public(m), "folders": links.get(m["id"], [])} for m in db.all_("SELECT * FROM mw_models ORDER BY created DESC")]


def origin_of(entry):
    """Urheber und Lizenz für zugeordnete Ordner."""
    models = of_folder(entry)
    if not models:
        return {}
    conf = config()
    same = len({m["license"] for m in models}) == 1
    return {"author": conf["name"], "author_url": f"{SITE}/u/{conf['uid']}", "license": models[0]["license"] if same else None,
            "source": "MakerWorld", "source_url": models[0]["url"]}


# ---------------------------------------------------------------- Beschreibung
def _escape(text):
    return re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", re.sub(r"\s+", " ", text or ""))


def _href(url):
    return url.replace(" ", "%20").replace("(", "%28").replace(")", "%29") if re.match(r"https?://", url or "") else None


def to_markdown(source):
    """Das einfache HTML der MakerWorld-Beschreibungen als Markdown."""
    if not (source or "").strip():
        return ""

    def inline(node):
        out = _escape(node.text)
        for k in node:
            if isinstance(k.tag, str):
                inner = inline(k)
                bare = inner.strip()
                pad = (" " if inner[:1] == " " else "", " " if inner[-1:] == " " else "")
                if k.tag == "br":
                    inner = "  \n"
                elif k.tag == "img":
                    inner = f"[Bild]({_href(k.get('src'))})" if _href(k.get("src")) else ""
                elif k.tag in ("strong", "b") and bare:
                    inner = f"{pad[0]}**{bare}**{pad[1]}"
                elif k.tag in ("em", "i") and bare:
                    inner = f"{pad[0]}*{bare}*{pad[1]}"
                elif k.tag == "a" and bare and _href(k.get("href")):
                    inner = f"{pad[0]}[{bare}]({_href(k.get('href'))}){pad[1]}"
                out += inner
            out += _escape(k.tail)
        return out

    def blocks(node, depth=0):
        out = []
        if (node.text or "").strip():
            out.append(_escape(node.text).strip())
        for k in node:
            tag = k.tag if isinstance(k.tag, str) else None
            if tag in ("ul", "ol"):
                rows = []
                for n, li in enumerate((x for x in k if x.tag == "li"), 1):
                    subs = [x for x in li if x.tag in ("ul", "ol")]
                    nested = [b for s in subs for b in blocks(_wrap(s), depth + 1)]
                    text = " ".join(inline(li).split("\n")).strip()
                    rows.append("    " * depth + (f"{n}. " if tag == "ol" else "- ") + text)
                    rows += nested
                out.append("\n".join(rows))
            elif tag and re.fullmatch("h[1-6]", tag):
                text = inline(k).strip()
                if text:
                    out.append("#" * min(6, max(2, int(tag[1]))) + " " + text.replace("**", ""))
            elif tag in ("div", "blockquote", "figure", "section", "table", "tbody", "tr"):
                out += blocks(k, depth)
            elif tag:
                text = re.sub(r"^(\d+)\.(?= )", r"\1\\.", re.sub(r"^([-+])(?= )", r"\\\1", inline(k).strip()))
                if text:
                    out.append(text)
            if (k.tail or "").strip():
                out.append(_escape(k.tail).strip())
        return out

    def _wrap(node):
        box = lxml_html.Element("div")
        parent, tail = node.getparent(), node.tail
        if parent is not None:
            parent.remove(node)
        node.tail = None
        box.append(node)
        del tail
        return box
    return "\n\n".join(blocks(lxml_html.fragment_fromstring(source, create_parent="div")))


def _text(m):
    facts = [f"MakerWorld: <{SITE}/models/{m['id']}>"]
    if m.get("author"):
        facts.append("Urheber: " + _escape(m["author"]))
    if m["created"]:
        facts.append(time.strftime("Veröffentlicht: %d.%m.%Y", time.localtime(m["created"])))
    if m["license"]:
        facts.append("Lizenz: " + _escape(m["license"]))
    return "\n\n".join(x for x in (f"# {_escape(m['title'])}", to_markdown(m["summary"]), "\n".join("- " + f for f in facts)) if x)


def _search(ref):
    """Nummer zu einer 3MF-Datei: In der Modell-Liste des Urhebers steht zu jedem Modell auch dessen Druckprofil."""
    same_title = []
    for offset in range(0, 2000, 100):
        page = fetch(f"/published/{ref['uid']}/design?limit=100&offset={offset}")
        hits = page.get("hits") or []
        for h in hits:
            if ref["profile"] and any(i.get("profileId") == ref["profile"] for i in h.get("instances") or []):
                return fetch(f"/design/{int(h['id'])}")
            if _key(h.get("title") or "") == _key(ref["title"]):
                same_title.append(int(h["id"]))
        if not hits or offset + 100 >= int(page.get("total") or 0):
            break
        time.sleep(PAUSE)
    for i in same_title[:3]:
        d = fetch(f"/design/{i}")
        if d.get("modelId") == ref["key"]:
            return d
    raise Refused("mw_ohne_nummer")


def foreign_text(link, refs):
    """Beschreibung eines beliebigen öffentlichen Modells: aus dem Link oder aus den Verweisen in den Dateien."""
    if link.strip():
        hit = re.search(r"makerworld\.com(?:\.cn)?/(?:[a-z-]+/)?models/(\d{1,12})", link) or re.fullmatch(r"\s*(\d{1,12})\s*", link)
        if not hit:
            raise Refused("mw_link")
        d = fetch(f"/design/{hit[1]}")
    else:
        ids, keys = {r["id"] for r in refs if "id" in r}, {r["key"]: r for r in refs if "key" in r}
        if not ids and not keys:
            raise Refused("mw_ohne_nummer")
        if len(ids) > 1 or len(keys) > 1:
            raise Refused("mw_mehrere")
        d = fetch(f"/design/{ids.pop()}") if ids else _search(next(iter(keys.values())))
        if keys and d.get("modelId") not in keys:
            raise Refused("mw_mehrere")
    if not d.get("id"):
        raise Refused("mw_unbekannt")
    return _text({"id": int(d["id"]), "title": " ".join((d.get("title") or str(d["id"])).split()), "license": d.get("license") or "",
                  "created": _time(d.get("createTime")), "summary": d.get("summary") or "",
                  "author": (d.get("designCreator") or {}).get("name")}) + "\n"


def text_for(entry):
    parts = []
    for m in db.all_("SELECT m.* FROM mw_links l JOIN mw_models m ON m.id=l.model WHERE l.lib=? AND l.rel=? "
                     f"AND l.state IN {LINKED} ORDER BY m.created", entry["lib"], entry["rel"]):
        parts.append(_text(m))
    return "\n\n---\n\n".join(parts) + "\n" if parts else ""


def describe_all(write):
    """Beschreibungen für zugeordnete Projekte ohne eigene md-Datei, je Projekt nur einmal."""
    for e in db.all_("SELECT DISTINCT e.* FROM mw_links l JOIN entries e ON e.lib=l.lib AND e.rel=l.rel WHERE e.is_dir=1 "
                     f"AND e.desc_id IS NULL AND l.state IN {LINKED} AND NOT EXISTS(SELECT 1 FROM mw_links w "
                     "WHERE w.lib=l.lib AND w.rel=l.rel AND w.written=1)"):
        try:
            write(e["id"], text_for(e))
        except Exception as err:
            log.warning("Beschreibung für %s nicht angelegt: %s", e["rel"], getattr(err, "detail", err))
            continue
        db.run("UPDATE mw_links SET written=1 WHERE lib=? AND rel=?", e["lib"], e["rel"])
        state["written"] += 1
