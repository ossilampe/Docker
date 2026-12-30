"""Was Google (google.py), eigene Server (caldav.py) und abonnierte Kalender (abo.py) gemeinsam haben.

Verbundene Kalender werden gespiegelt: Ihre Termine liegen als normale Einträge in notes.
  gid, gcal   Nummer des Termins und Kalender auf der Gegenseite
  grev        Stand (rev), der zuletzt abgeglichen wurde; weicht rev ab, muss der Eintrag noch hinaus
  gmaster     bei einzeln geänderten Terminen einer Serie: Nummer der Serie
  dates       Beginn aller Wiederholungen, wenn die Regel mehr kann als unsere Felder
Bei eigenen Servern beginnen calendars.google_id und notes.gcal mit "dav:", dahinter steht der Pfad des Kalenders,
bei abonnierten mit "abo:".
"""
import logging
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from . import db

log = logging.getLogger("abgleich")
PULL_EVERY, LOOK_EVERY, DATES_DAYS = 300, 10, 30


class SyncError(Exception):
    """code ist der Text-Schlüssel für die Oberfläche; wait: später noch einmal versuchen"""
    def __init__(self, code, status=0, wait=False):
        super().__init__(code)
        self.code, self.status, self.wait = code, status, wait


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


@dataclass
class Service:
    name: str
    accounts: str  # Tabelle mit den Zugängen
    prefix: str  # so beginnt google_id bei diesen Kalendern; leer bei Google
    pull: Callable  # (Kalender) holt alles Neue
    push_one: Callable  # (Benutzer, Eintrag) -> gid
    remove: Callable  # (Benutzer, gcal, gid) löscht auf der Gegenseite
    fatal: tuple  # Fehler, bei denen alles Weitere zwecklos ist
    every: int = PULL_EVERY  # Abstand zwischen zwei Abrufen in Sekunden
    lock: threading.Lock = field(default_factory=threading.Lock)

    def mine(self, column):
        return f"{column} LIKE '{self.prefix}%'" if self.prefix else f"({column} NOT LIKE 'dav:%' AND {column} NOT LIKE 'abo:%')"

    def outgoing(self):
        return ("SELECT n.*,c.google_id,c.tz FROM notes n JOIN calendars c ON c.id=n.calendar "
                f"WHERE n.user_id=? AND c.google_id IS NOT NULL AND {self.mine('c.google_id')} AND c.readonly=0 AND n.grev IS NOT n.rev")

    def moved(self):
        return ("SELECT n.id FROM notes n LEFT JOIN calendars c ON c.id=n.calendar WHERE n.user_id=? AND n.gid IS NOT NULL "
                "AND c.google_id IS NOT n.gcal")

    def push(self, user_id):
        """Bringt eigene Änderungen hinaus. Liefert je Kalender den ersten Fehler."""
        problems = {}
        with db.transaction():
            for n in db.all_(self.moved(), user_id):  # in einen anderen Kalender verschoben: dort neu, hier weg
                db.run("INSERT INTO google_gone(user_id,gcal,gid) SELECT user_id,gcal,gid FROM notes WHERE id=?", n["id"])
                db.run("UPDATE notes SET gid=NULL,gcal=NULL,grev=NULL,gmaster=NULL WHERE id=?", n["id"])
        for g in db.all_(f"SELECT * FROM google_gone WHERE user_id=? AND {self.mine('gcal')}", user_id):
            try:
                self.remove(user_id, g["gcal"], g["gid"])
            except SyncError as err:
                if err.wait or err.code in self.fatal:
                    raise
            db.run("DELETE FROM google_gone WHERE id=?", g["id"])
        for n in db.all_(self.outgoing(), user_id):
            try:
                gid = self.push_one(user_id, n)
            except SyncError as err:
                if err.wait or err.code in self.fatal:
                    raise
                problems.setdefault(n["calendar"], err.code)
                gid = n["gid"]  # nicht endlos wiederholen; nach der nächsten Änderung wird es neu versucht
            db.run("UPDATE notes SET gid=?,gcal=?,grev=? WHERE id=?", gid, n["google_id"] if gid else None, n["rev"], n["id"])
        return problems

    def sync(self, user_id, fetch=True, only=None):
        """Erst senden, dann holen. Fehler stehen danach am Kalender und werden in der Oberfläche gezeigt."""
        with self.lock:
            cals = db.all_(f"SELECT * FROM calendars WHERE user_id=? AND google_id IS NOT NULL AND {self.mine('google_id')}", user_id)
            try:
                problems = self.push(user_id)
            except SyncError as err:
                db.run(f"UPDATE calendars SET sync_error=? WHERE user_id=? AND google_id IS NOT NULL AND {self.mine('google_id')}", err.code, user_id)
                return
            for c in cals if fetch else ():
                if only and c["id"] != only:
                    continue
                try:
                    self.pull(c)
                    db.run("UPDATE calendars SET synced=?,sync_error=? WHERE id=?", int(time.time()), problems.get(c["id"]), c["id"])
                except SyncError as err:
                    db.run("UPDATE calendars SET sync_error=? WHERE id=?", err.code, c["id"])
            if not fetch:
                for cid, code in problems.items():
                    db.run("UPDATE calendars SET sync_error=? WHERE id=?", code, cid)

    def waiting(self, user_id):
        return bool(db.one(self.outgoing() + " LIMIT 1", user_id) or db.one(self.moved() + f" AND {self.mine('n.gcal')} LIMIT 1", user_id)
                    or db.one(f"SELECT 1 FROM google_gone WHERE user_id=? AND {self.mine('gcal')}", user_id))

    def worker(self, stop):
        """Eigene Änderungen gehen nach wenigen Sekunden hinaus, fremde kommen alle fünf Minuten herein."""
        pulled, pause = {}, {}
        while not stop.wait(LOOK_EVERY):
            try:
                for k in db.all_(f"SELECT DISTINCT user_id FROM {self.accounts}"):
                    uid, now = k["user_id"], time.time()
                    fetch = now - pulled.get(uid, 0) > self.every
                    if fetch or (self.waiting(uid) and now > pause.get(uid, 0)):
                        self.sync(uid, fetch)
                        if fetch:
                            failed = db.one(f"SELECT 1 FROM calendars WHERE user_id=? AND sync_error IS NOT NULL AND {self.mine('google_id')}", uid)
                            pulled[uid] = now - (self.every - 1800 if failed and self.every > 1800 else 0)  # nach einem Fehler schon in einer halben Stunde
                        if self.waiting(uid):
                            pause[uid] = now + 60
            except Exception:
                log.exception("Abgleich mit %s fehlgeschlagen", self.name)

    def disconnect(self, user_id):
        """Trennt alles. Die Termine bleiben hier und drüben stehen, nur der Abgleich endet."""
        with self.lock, db.transaction():
            db.run(f"UPDATE notes SET gid=NULL,gcal=NULL,grev=NULL,gmaster=NULL,dates_at=NULL,detag=NULL,draw=NULL WHERE user_id=? AND {self.mine('gcal')}", user_id)
            db.run(f"DELETE FROM google_gone WHERE user_id=? AND {self.mine('gcal')}", user_id)
            db.run("UPDATE calendars SET google_id=NULL,sync_token=NULL,sync_error=NULL,readonly=0 "
                   f"WHERE user_id=? AND google_id IS NOT NULL AND {self.mine('google_id')}", user_id)
            db.run(f"DELETE FROM {self.accounts} WHERE user_id=?", user_id)


def store(cal, gid, new, hard, changed, uid, now):
    """Übernimmt einen Termin der Gegenseite. hard: umfangreiche Serie; changed: dortiger Zeitpunkt der Änderung.
    Liefert die Nummer des Eintrags oder None, wenn die eigene, jüngere Änderung gilt."""
    from .notes import fold
    old = db.one("SELECT * FROM notes WHERE user_id=? AND gcal=? AND gid=?", cal["user_id"], cal["google_id"], gid)
    search = fold("\n".join([new["title"], new["body"], new["place"]]))
    if old and old["rev"] != old["grev"] and old["updated"] > changed:
        return None  # beide Seiten geändert: die jüngere Änderung gilt
    if old and (hard or old["dates"] is not None):
        # Bleibt eine umfangreiche Serie; ihre Wiederholungen werden gleich neu geholt
        new.update(freq="", every=1, until=None)
        db.run("UPDATE notes SET dates=COALESCE(dates,'[]'),dates_at=0 WHERE id=?", old["id"])
    if old:
        if old["archived"] or any(old[k] != v for k, v in new.items()):
            db.run(f"UPDATE notes SET {','.join(k + '=?' for k in new)},search=?,archived=NULL,updated=?,rev=rev+1,grev=rev+1 WHERE id=?",
                   *new.values(), search, now, old["id"])
        else:
            db.run("UPDATE notes SET grev=rev WHERE id=?", old["id"])
        return old["id"]
    row = {**new, "user_id": cal["user_id"], "kind": "termin", "items": "[]", "calendar": cal["id"], "created": now, "updated": now,
           "search": search, "uid": uid, "gid": gid, "gcal": cal["google_id"],
           "grev": 1, "dates": "[]" if hard else None, "dates_at": 0 if hard else None}
    return db.run(f"INSERT INTO notes({','.join(row)}) VALUES({','.join('?' * len(row))})", *row.values()).lastrowid


def loosen(nid, now):
    """Drüben verschwunden: ins Archiv und lösen, damit das Leeren des Archivs dort nie etwas löscht."""
    db.run("UPDATE notes SET archived=COALESCE(archived,?),pinned=0,rev=rev+1,grev=rev+1,gid=NULL,gcal=NULL,gmaster=NULL,detag=NULL WHERE id=?", now, nid)
