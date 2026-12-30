"""Kalender per Link abonnieren (iCalendar-Datei im Netz), zum Beispiel Abfallkalender, Feiertage oder Spielpläne.

Die Datei wird alle paar Stunden geholt und hier nur zum Lesen gespiegelt: Was dort verschwindet, verschwindet auch hier.
Der Link kann geheim sein. Er steht deshalb nur in der Tabelle abos; calendars.google_id ist "abo:" und seine Prüfsumme.
"""
import hashlib
import json
import logging
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from typing import Literal
from urllib.parse import parse_qs, urljoin, urlsplit
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import abgleich, auth, caldav, db, ical, kalender
from .abgleich import NoRedirect, SyncError

log = logging.getLogger("abo")
router = APIRouter(tags=["Kalender per Link"])
MAX_FILE, MAX_EVENTS, MAX_ABOS, WORK = 10_000_000, 10_000, 50, 20


# ---------------------------------------------------------------- Holen
def address(text):
    """Link in der Form, in der er abgerufen wird. Aus „Zu Google hinzufügen“-Links wird der Kalender dahinter."""
    text = text.strip()
    try:
        inner = parse_qs(urlsplit(text).query)
        inner = next((v for k in ("cid", "url") for v in inner.get(k, ()) if v.lower().startswith(("webcal://", "webcals://", "http://", "https://"))), None)
        text = inner or text
        scheme, sep, rest = text.partition("://")
        text = {"webcal": "https", "webcals": "https"}.get(scheme.lower(), scheme.lower()) + sep + rest if sep else "https://" + text
        x = urlsplit(text)
        good = x.scheme in ("http", "https") and x.hostname and not x.username and (x.port or 1)
    except ValueError:
        good = False
    if not good or len(text) > 2000 or not text.isprintable() or " " in text:
        raise SyncError("abo_adresse")
    return urllib.request.quote(text.partition("#")[0], safe="%/:=&?~#+!$,;'@()*[]")


def get(url):
    """Eine einzelne Anfrage: (Status, Ziel einer Weiterleitung, Inhalt)."""
    try:
        caldav.reachable(url)
    except SyncError as err:
        raise SyncError("abo_netz" if err.wait else "abo_adresse", wait=err.wait) from None
    try:
        with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, headers={"user-agent": "One-Copilot", "accept": "text/calendar, */*;q=0.5"}), timeout=30) as r:
            return r.status, "", r.read(MAX_FILE + 1)
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("location") or "", b""
    except (OSError, ValueError) as err:
        log.warning("Ein abonnierter Kalender ist nicht erreichbar: %s", type(err).__name__)
        raise SyncError("abo_netz", wait=True) from None


def load(url):
    """Holt den Kalender; Weiterleitungen werden einzeln geprüft und führen nie von https zu http."""
    for _ in range(6):
        status, to, raw = get(url)
        if status in (301, 302, 303, 307, 308) and to:
            to = urljoin(url, to)
            if urlsplit(to).scheme not in ("http", "https") or (url.startswith("https:") and not to.startswith("https:")):
                raise SyncError("abo_adresse")
            url = to
            continue
        if status == 200 and len(raw) <= MAX_FILE:
            try:
                return ical.read(raw.decode("utf-8-sig", "replace"))
            except (ValueError, IndexError):
                pass
        elif status in (429, 500, 502, 503, 504):
            raise SyncError("abo_netz", status, wait=True)
        break
    raise SyncError("abo_ungueltig")


def read(root, tz):
    """Alle Termine der Datei als [(gid, Felder, dates oder None)]. Vergangenes fehlt nach einem Jahr."""
    first, last, out, series = date.today() - timedelta(365), date.today() + timedelta(730), {}, {}
    end = time.monotonic() + WORK
    events = root.parts("VEVENT")
    if len(events) > MAX_EVENTS:
        raise SyncError("abo_ungueltig")
    for ev in events:
        try:
            k = ical.event_key(ev, tz)
            uid = ev.value("UID") or hashlib.sha256(f"{ev.value('SUMMARY')}|{ev.value('DTSTART')}".encode()).hexdigest()
            series.setdefault(uid[:900], []).append((k, ev))
        except (ValueError, IndexError):
            log.warning("Ein Termin ließ sich nicht lesen und fehlt hier")
    for uid, found in series.items():
        single = {k for k, _ in found if k}
        for k, ev in found:
            if (ev.value("STATUS") or "").upper() == "CANCELLED":
                continue
            if time.monotonic() > end:
                raise SyncError("abo_ungueltig")
            try:
                new, hard = ical.fields(ev, tz, not k and bool(single))
                kalender.parse(new["starts"], new["all_day"]), kalender.parse(new["ends"], new["all_day"])
                dates = None
                if hard:
                    dates = sorted({ical.local(d, tz) for d in ical.repeats(ev, tz, first, last) if ical.key(d) not in single})
                    new.update(freq="", every=1, until=None)
            except (ValueError, IndexError, OverflowError, HTTPException):
                log.warning("Ein Termin ließ sich nicht lesen und fehlt hier")
                continue
            if (dates == []) or (dates is None and not new["freq"] and new["ends"][:10] < first.isoformat()):
                continue
            new["gmaster"] = uid if k and len(single) < len(found) else None
            gid = uid + ("#" + k if k else "")
            if gid in out:  # manche Anbieter vergeben eine Nummer mehrfach
                gid += "@" + new["starts"]
            out[gid] = (new, dates)
    return out


def whole_days(new, dates):
    """Ganztägig statt mit Uhrzeit. Nur was mindestens 24 Stunden dauert, bleibt mehrtägig."""
    if new["all_day"]:
        return new, dates
    a, b = kalender.parse(new["starts"], False), kalender.parse(new["ends"], False)
    last = max(a, b - timedelta(minutes=1)) if b - a >= timedelta(1) else a
    return {**new, "all_day": 1, "starts": kalender.text(a, True), "ends": kalender.text(last, True)}, dates and sorted({d[:10] for d in dates})


def keep(cal, found):
    now = int(time.time())
    if cal["all_day"]:
        found = {gid: whole_days(*x) for gid, x in found.items()}
    with db.transaction():
        if not caldav.linked(cal):
            return
        for gid, (new, dates) in found.items():
            nid = abgleich.store(cal, gid, dict(new), dates is not None, now, f"{cal['google_id'][:20]}:{gid}"[:1000], now)
            if nid:  # war es früher eine umfangreiche Serie, bleibt der Beginn in dates stehen
                db.run("UPDATE notes SET dates=CASE WHEN dates IS NULL THEN NULL ELSE ? END WHERE id=?", json.dumps(dates or [new["starts"]]), nid)
        for n in db.all_("SELECT id,gid FROM notes WHERE user_id=? AND gcal=?", cal["user_id"], cal["google_id"]):
            if n["gid"] not in found:
                db.run("UPDATE notes SET gid=NULL WHERE id=?", n["id"])
                db.run("DELETE FROM notes WHERE id=?", n["id"])


def pull(cal):
    abo = db.one("SELECT url FROM abos WHERE user_id=? AND key=?", cal["user_id"], cal["google_id"])
    if not abo:
        raise SyncError("abo_ungueltig")
    keep(cal, read(load(abo["url"]), cal["tz"] or "UTC"))


# Zum Anbieter geht nie etwas hinaus
service = abgleich.Service("abonnierten Kalendern", "abos", "abo:", pull, lambda _user, n: n["gid"], lambda *_: None, (), every=3 * 3600)


# ---------------------------------------------------------------- Schnittstelle
class Abo(BaseModel):
    url: str = Field(min_length=4, max_length=4000, description="Link zu einer Kalenderdatei (.ics), auch webcal://")
    tool: Literal["termine", "kalender"] = "kalender"
    color: str = Field("#3b8eea", pattern=r"^#[0-9a-fA-F]{6}$")
    tz: str = Field("Europe/Berlin", max_length=60, description="Zeitzone, in der die Termine hier stehen")


Owner = Depends(auth.session_only)


@router.post("/abos")
def subscribe(body: Abo, user=Owner):
    """Legt einen Kalender nur zum Lesen an, der sich alle drei Stunden aktualisiert. Beenden: DELETE /calendars/{id}."""
    try:
        ZoneInfo(body.tz)
    except (ValueError, OSError, KeyError):
        raise HTTPException(400, "eingabe") from None
    try:
        url = address(body.url)
        key = "abo:" + hashlib.sha256(url.encode()).hexdigest()
        if db.one("SELECT 1 FROM calendars WHERE user_id=? AND google_id=?", user["id"], key):
            raise HTTPException(409, "abo_doppelt")
        if db.one("SELECT COUNT(*) AS n FROM abos WHERE user_id=?", user["id"])["n"] >= MAX_ABOS:
            raise HTTPException(400, "eingabe")
        root = load(url)
        found = read(root, body.tz)
    except SyncError as err:
        raise HTTPException(502 if err.wait else 400, err.code) from None
    name = " ".join(ical.plain(root.value("X-WR-CALNAME") or root.value("NAME")).split())[:60].strip() or urlsplit(url).hostname[:60]
    with service.lock, db.transaction():
        if db.one("SELECT 1 FROM calendars WHERE user_id=? AND google_id=?", user["id"], key):
            raise HTTPException(409, "abo_doppelt")
        cid = kalender.create(kalender.NewCalendar(tool=body.tool, name=name, color=body.color), user)["id"]
        db.run("INSERT INTO abos(user_id,key,url) VALUES(?,?,?) ON CONFLICT DO UPDATE SET url=excluded.url", user["id"], key, url)
        db.run("UPDATE calendars SET google_id=?,tz=?,readonly=1,synced=? WHERE id=?", key, body.tz, int(time.time()), cid)
    keep(db.one("SELECT * FROM calendars WHERE id=?", cid), found)
    return next(c for c in kalender.listing(user) if c["id"] == cid)


@router.post("/abos/sync")
def sync_now(user=Owner):
    service.sync(user["id"])
    return kalender.listing(user)
