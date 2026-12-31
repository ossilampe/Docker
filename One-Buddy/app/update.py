"""Update-Seite: neue Version finden, Paket prüfen und für den Neustart bereitlegen (siehe starter.py)."""
import logging
import os
import signal
import sqlite3
import threading
import time
import urllib.request
from contextlib import closing
from json import loads

import starter
from fastapi import APIRouter, Depends, HTTPException

from . import VERSION, auth, db

log = logging.getLogger("update")
router = APIRouter()
Admin = Depends(auth.admin)
# Ordner im Container oder https-Adresse; steht bewusst nur in der Compose-Datei und nicht in der Oberfläche
SOURCE = os.environ.get("UPDATE_SOURCE", "")
KEEP_BACKUPS = 3
_seen = {"latest": None, "fits": False, "checked": 0, "error": None}
_lock = threading.Lock()


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise OSError("Weiterleitung ohne https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch():
    if SOURCE.startswith("https://"):
        with urllib.request.build_opener(HttpsOnly).open(SOURCE, timeout=20) as r:
            return r.read(starter.MAX_PACKAGE + 1)
    if "://" in SOURCE:
        raise OSError("Nur https oder ein Ordner ist erlaubt")
    return starter.read_file(os.path.join(SOURCE, "notiz-copilot.paket"))


def look():
    """Holt das Paket, prüft es und merkt sich das Ergebnis; liefert die geprüften Bytes."""
    data, result = None, {"latest": None, "fits": False, "error": None}
    try:
        raw = fetch()
        info = starter.open_package(raw)[0]
        result.update(latest=info["version"], fits=info["base"] == starter.base())
        data = raw
    except FileNotFoundError:
        pass  # noch kein Paket hinterlegt
    except starter.BadPackage as err:
        log.warning("Update-Paket abgelehnt: %s", err)
        result["error"] = "ungueltig"
    except Exception as err:
        log.warning("Update-Quelle nicht erreichbar: %r", err)
        result["error"] = "nicht_erreichbar"
    _seen.update(result, checked=int(time.time()))
    return data


def is_newer(version):
    return bool(version) and starter.number(version) > starter.number(VERSION)


def last_result():
    try:
        return loads((db.DATA / "update" / "ergebnis.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


@router.get("/update", tags=["Verwaltung"])
def update_info(force: bool = False, user=Admin):
    with _lock:
        # Ein Ordner kostet nichts, eine Internetadresse wird von selbst nur einmal am Tag abgefragt
        pause = 86400 if "://" in SOURCE and not force else 3
        if SOURCE and time.time() - _seen["checked"] > pause:
            look()
        return {"version": VERSION, **_seen, "newer": is_newer(_seen["latest"]), "source": bool(SOURCE),
                "ready": os.environ.get("NOTIZ_STARTER") == "1", "last": last_result()}


def backup():
    """Vollständige Kopie der Datenbank vor jedem Update, die letzten drei bleiben."""
    folder = db.DATA / "sicherung"
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / f"vor-update-{time.strftime('%Y%m%d-%H%M%S')}-{VERSION}.db"
    with closing(sqlite3.connect(target)) as copy:
        db.conn().backup(copy)
    for old in sorted(folder.glob("vor-update-*.db"))[:-KEEP_BACKUPS]:
        old.unlink()


def restart():
    time.sleep(0.7)  # erst die Antwort ausliefern
    os.kill(os.getpid(), signal.SIGTERM)


@router.post("/update", tags=["Verwaltung"])
def update_start(user=Admin):
    """Sichert die Datenbank, legt das geprüfte Paket bereit und startet nur die App neu, nicht den Container."""
    if os.environ.get("NOTIZ_STARTER") != "1" or not SOURCE:
        raise HTTPException(409, "update_aus")
    with _lock:
        data = look()
        if not data:
            raise HTTPException(409, "update_" + (_seen["error"] or "keins"))
        if not is_newer(_seen["latest"]):
            raise HTTPException(409, "update_keins")
        if not _seen["fits"]:
            raise HTTPException(409, "update_image")
        backup()
        folder = db.DATA / "update"
        folder.mkdir(mode=0o700, exist_ok=True)
        part = folder / "neu.teil"
        with open(part, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(part, folder / "neu.paket")
        log.info("Update auf %s bereitgelegt, Neustart", _seen["latest"])
        threading.Thread(target=restart, daemon=True).start()
        return {"version": _seen["latest"]}
