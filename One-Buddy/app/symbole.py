"""Icons für Links: eigene Bilder, die mitgelieferten Icons der Copilot-Apps und die freie Sammlung „Dashboard Icons“.

Geladen wird nur von einer festen Adresse. Der gesuchte Name bleibt hier: Gesucht wird in einem Verzeichnis,
das der Server als Ganzes holt. Gespeichert werden nur echte Rasterbilder, kein SVG, denn das kann Skripte enthalten.
"""
import base64
import binascii
import difflib
import hashlib
import json
import logging
import re
import threading
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from . import auth, db, google, kalender

log = logging.getLogger("symbole")
router = APIRouter(tags=["Icons"])
NET = "https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/"
MAX_ICON, MAX_INDEX = 1_000_000, 20_000_000
FRESH, RETRY = 86400, 60  # Sekunden: Verzeichnis neu holen, nach einem Fehlschlag warten
RESULTS = 24
OWN_DIR = Path(__file__).parent / "eigene"
OWN = {  # mitgeliefert, auch ohne Netz da: Name -> weitere Namen
    "one-buddy": ["One Copilot", "Notiz-Copilot"],
    "stl-copilot": ["Druckarchiv", "3D-Druckarchiv", "Druckregal"],
    "copilot-for-partdb": ["PartDB Copilot"],
    "copilot-for-victron": ["Victron Copilot"],
    "copilot-for-kieser": ["Kieser Copilot"],
}
_index, _lock = {"names": {}, "time": 0, "tried": 0}, threading.Lock()


# ---------------------------------------------------------------- Speicher
def kind_of(data):
    """Bildart anhand der ersten Bytes, sonst None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/x-icon" if data[:4] == b"\0\0\1\0" else None


def store(data):
    kind = kind_of(data)
    if not kind or len(data) > MAX_ICON:
        raise HTTPException(400, "icon_ungueltig")
    key = hashlib.sha256(data).hexdigest()
    db.run("INSERT INTO icons(hash,type,data,created) VALUES(?,?,?,?) ON CONFLICT(hash) DO UPDATE SET created=excluded.created",
           key, kind, data, int(time.time()))
    return key


def exists(key):
    return bool(db.one("SELECT 1 FROM icons WHERE hash=?", key))


def purge():
    """Entfernt Icons, die seit einem Tag kein Eintrag mehr benutzt."""
    db.run("DELETE FROM icons WHERE created<? AND hash NOT IN (SELECT icon FROM notes WHERE icon<>'')", int(time.time()) - 86400)


def pack(keys):
    return {k: base64.b64encode(r["data"]).decode() for k in keys if (r := db.one("SELECT data FROM icons WHERE hash=?", k))}


def unpack(icons):
    for text in icons.values():
        try:
            store(base64.b64decode(text, validate=True))
        except binascii.Error:
            raise HTTPException(400, "icon_ungueltig") from None


# ---------------------------------------------------------------- Sammlung im Netz
def fetch(path, limit):
    try:
        with urllib.request.build_opener(google.NoRedirect).open(NET + path, timeout=15) as r:
            data = r.read(limit + 1)
    except OSError as err:
        log.warning("Icon-Sammlung nicht erreichbar: %s", err)
        raise HTTPException(502, "icon_netz") from None
    if len(data) > limit:
        raise HTTPException(502, "icon_netz")
    return data


def names():
    """Verzeichnis der Sammlung: Name -> weitere Namen. Einmal am Tag frisch, bei Ausfall gilt das alte."""
    with _lock:
        now = time.time()
        if now - _index["time"] > FRESH and now - _index["tried"] > RETRY:
            _index["tried"] = now
            try:
                files = json.loads(fetch("tree.json", MAX_INDEX))["png"]
                more = json.loads(fetch("metadata.json", MAX_INDEX))
                _index["names"] = {f[:-4]: [str(a) for a in (more.get(f[:-4]) or {}).get("aliases") or []]
                                   for f in files if re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,99}\.png", f)}
                _index["time"] = now
            except HTTPException:
                pass
            except (ValueError, KeyError, TypeError, AttributeError):
                log.warning("Verzeichnis der Icon-Sammlung ist nicht lesbar")
        if not _index["names"]:
            raise HTTPException(502, "icon_netz")
        return _index["names"]


def slug(text):
    text = text.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def tight(text):
    return slug(text).replace("-", "")


def exact(text):
    """Das Icon, das genau so heißt, sonst None. Mitgelieferte zuerst."""
    want = tight(text)
    same = lambda found: next((n for n, more in found.items() if want and (tight(n) == want or any(tight(a) == want for a in more))), None)
    if hit := same(OWN):
        return hit
    found = names()
    return slug(text) if slug(text) in found else same(found)


def search(text):
    """Durchsucht alles. Ist die Sammlung nicht erreichbar, zählen die mitgelieferten Icons, wenn eines passt."""
    try:
        return match(text, {**names(), **OWN})
    except HTTPException:
        if hits := match(text, OWN):
            return hits
        raise


def match(text, found):
    want, words = tight(text), [w for w in slug(text).split("-") if len(w) > 1]
    if not want:
        return []
    hits = {}
    for n, more in found.items():
        best = 0
        for x in (n, *more):
            x = tight(x)
            part = sum(w in x for w in words) / len(words) if words else 0
            best = max(best, 100 if x == want else 80 if x.startswith(want) else 60 if want in x else
                       55 if len(x) > 3 and x in want else 40 * part)
        if best >= 20:
            hits[n] = best
    if max(hits.values(), default=0) < 60:  # Tippfehler
        for x in difflib.get_close_matches(want, list({tight(n) for n in found}), 6, 0.78):
            hits.update({n: 70 for n in found if tight(n) == x})
    return sorted(hits, key=lambda n: (-hits[n], n not in OWN, len(n), n))[:RESULTS]


def download(name):
    if name in OWN:
        return (OWN_DIR / f"{name}.png").read_bytes()
    if name not in names():
        raise HTTPException(404, "icon_ungueltig")
    data = fetch(f"png/{name}.png", MAX_ICON)
    if not kind_of(data):
        raise HTTPException(502, "icon_netz")
    return data


def load_many(wanted):
    """Holt mehrere Icons gleichzeitig und speichert sie: Name -> Kennung. Was fehlschlägt, fehlt im Ergebnis."""
    def one(name):
        try:
            return name, download(name)
        except HTTPException:
            return name, None
    with ThreadPoolExecutor(8) as pool:
        return {n: store(d) for n, d in pool.map(one, wanted) if d}


# ---------------------------------------------------------------- Schnittstelle
def image(data, kind):
    return Response(data, media_type=kind, headers={"Cache-Control": "private, max-age=604800"})


@router.get("/icons/search")
def find(q: str = "", user=Depends(auth.current)):
    """Namen passender Icons, die besten zuerst."""
    return search(q[:200])


@router.get("/icons/net/{name}")
def preview(name: str, user=Depends(auth.current)):
    data = download(name)
    return image(data, kind_of(data))


@router.post("/icons/net/{name}")
def choose(name: str, user=kalender.Writer):
    """Speichert ein Icon der Sammlung hier; danach wird das Netz dafür nicht mehr gebraucht."""
    return {"icon": store(download(name)), "icon_name": name + ".png"}


@router.get("/icons/{key}")
def show(key: str, user=Depends(auth.current)):
    r = db.one("SELECT type,data FROM icons WHERE hash=?", key)
    if not r:
        raise HTTPException(404, "nicht_gefunden")
    return image(r["data"], r["type"])


@router.post("/icons")
async def upload(request: Request, user=kalender.Writer):
    """Eigenes Bild als Anfrage-Inhalt: PNG, JPEG, WebP, GIF oder ICO bis 1 MB."""
    raw = bytearray()
    async for part in request.stream():
        raw += part
        if len(raw) > MAX_ICON:
            raise HTTPException(413, "icon_ungueltig")
    return {"icon": store(bytes(raw))}
