"""Abgleich mit einem eigenen Kalenderserver über CalDAV (RFC 4791), zum Beispiel Baikal, Nextcloud oder Radicale.

Jeder Termin ist dort eine Datei. Beim Ändern wird sie frisch geholt, nur das Geänderte ersetzt und mit ihrem Stand (ETag)
zurückgeschrieben; Teilnehmer, Erinnerungen und Unbekanntes bleiben so erhalten. In notes stehen dazu:
  gid    Pfad der Datei, bei einzeln geänderten Terminen einer Serie mit "#Zeitpunkt" dahinter
  detag  zuletzt gesehener Stand der Datei; leer heißt: neu holen
  draw   Inhalt der Datei, damit beim Wiederherstellen aus dem Archiv nichts fehlt
"""
import base64
import hashlib
import ipaddress
import json
import logging
import posixpath
import re
import socket
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urljoin, urlsplit
from xml.sax.saxutils import escape as xml
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import abgleich, auth, db, ical, kalender
from .abgleich import NoRedirect, SyncError

log = logging.getLogger("caldav")
router = APIRouter(tags=["Eigener Kalenderserver"])
MAX_REPLY, BATCH = 60_000_000, 50
D, C, S = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}", "{http://calendarserver.org/ns/}"
SPACES = 'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:s="http://calendarserver.org/ns/"'
PLACES = ("dav.php/", "remote.php/dav/", ".well-known/caldav")


# ---------------------------------------------------------------- Verbindung
def reachable(url):
    """Der Server darf im Heimnetz stehen, aber nicht der eigene Rechner oder eine Sonderadresse sein."""
    x = urlsplit(url)
    try:
        found = {ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(x.hostname, x.port or 80, type=socket.SOCK_STREAM)}
    except (OSError, ValueError):
        raise SyncError("caldav_netz", wait=True) from None
    for ip in found:
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            raise SyncError("caldav_adresse")


def send(method, url, headers, data=None):
    """Liefert (Status, Kopfzeilen in Kleinschreibung, Text)."""
    reachable(url)
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as r:
            text = r.read(MAX_REPLY + 1)
            status, head = r.status, r.headers
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, ""
    except (OSError, ValueError) as err:
        log.warning("Kalenderserver nicht erreichbar: %s", type(err).__name__)
        raise SyncError("caldav_netz", wait=True) from None
    if len(text) > MAX_REPLY:
        raise SyncError("caldav_abgelehnt")
    return status, {k.lower(): v for k, v in head.items()}, text.decode("utf-8", "replace")


def call(acc, method, path, body=None, good=(200, 201, 204, 207), **headers):
    """Der Zugang geht nur an den Server, den der Benutzer eingetragen hat: Aus Antworten werden immer nur Pfade übernommen."""
    head = {"authorization": "Basic " + base64.b64encode(f"{acc['username']}:{acc['password']}".encode()).decode(),
            "user-agent": "One-Copilot", **{k.replace("_", "-"): v for k, v in headers.items()}}
    if body is not None:
        head.setdefault("content-type", "application/xml; charset=utf-8")
    status, got, text = send(method, acc["url"] + path, head, None if body is None else body.encode())
    if status in good:
        return status, got, text
    if status == 401:
        raise SyncError("caldav_anmeldung", status)
    if status in (429, 502, 503, 504):
        raise SyncError("caldav_netz", status, wait=True)
    raise SyncError({403: "caldav_rechte", 404: "caldav_fehlt"}.get(status, "caldav_abgelehnt"), status)


def answers(text):
    """Antwort 207 als Liste von (Pfad, {Eigenschaft: Element})."""
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise SyncError("caldav_abgelehnt")
    try:
        root = ET.fromstring(text.encode())
    except ET.ParseError:
        raise SyncError("caldav_abgelehnt") from None
    out = []
    for r in root.findall(D + "response"):
        props = {p.tag: p for s in r.findall(D + "propstat") if " 200" in (s.findtext(D + "status") or "") for p in s.iterfind(D + "prop/*")}
        out.append((urlsplit((r.findtext(D + "href") or "").strip()).path, props))
    return out


def find(acc, path, props, depth="0"):
    _, _, text = call(acc, "PROPFIND", path, f'<?xml version="1.0"?><d:propfind {SPACES}><d:prop>{props}</d:prop></d:propfind>', good=(207,), depth=depth)
    return answers(text)


def report(acc, path, kind, inner):
    _, _, text = call(acc, "REPORT", path, f'<?xml version="1.0"?><c:{kind} {SPACES}>{inner}</c:{kind}>', good=(207,), depth="1")
    return answers(text)


def etag(value):
    return re.sub(r"^W/", "", (value or "").strip())


def address(text):
    """Eingetippte Adresse als (Ursprung, Pfad)."""
    text = text.strip()
    if "://" not in text:
        host = re.split(r"[/:]", text)[0]
        text = ("http://" if "." not in host or re.fullmatch(r"[\d.]+", host) or host.endswith((".local", ".lan", ".home", ".box")) else "https://") + text
    try:
        x = urlsplit(text)
        good = x.scheme in ("http", "https") and x.hostname and not x.username and (x.port or 1)
    except ValueError:
        good = False
    if not good or not re.fullmatch(r"[\x21-\x7e]+", text):
        raise SyncError("caldav_adresse")
    return f"{x.scheme}://{x.netloc}", x.path or "/"


def discover(url, username, password):
    """Sucht vom eingetippten Ort aus den Bereich mit den Kalendern des Benutzers."""
    origin, path = address(url)
    base = path if path.endswith("/") else path + "/"
    for start in (path, *(urljoin(base, p) for p in PLACES)):
        acc = {"url": origin, "username": username, "password": password}
        try:
            for _ in range(4):
                status, head, text = call(acc, "PROPFIND", start, f'<?xml version="1.0"?><d:propfind {SPACES}><d:prop><d:current-user-principal/>'
                                          '</d:prop></d:propfind>', good=(207, 301, 302, 307, 308), depth="0")
                if status == 207:
                    break
                to = urlsplit(urljoin(acc["url"] + start, head.get("location", "")))
                here = urlsplit(acc["url"])
                if to.hostname != here.hostname or (here.scheme, to.scheme) == ("https", "http"):
                    raise SyncError("caldav_adresse")
                acc["url"], start = f"{to.scheme}://{to.netloc}", to.path
            else:
                raise SyncError("caldav_adresse")
            who = next((urlsplit(p[D + "current-user-principal"].findtext(D + "href") or "").path for _, p in answers(text) if D + "current-user-principal" in p), "")
            if not who:
                continue
            for _, p in find(acc, who, "<c:calendar-home-set/>"):
                home = p.get(C + "calendar-home-set")
                if home is not None and home.findtext(D + "href"):
                    return {**acc, "home": urlsplit(home.findtext(D + "href").strip()).path}
        except SyncError as err:
            if err.wait or err.code == "caldav_anmeldung":
                raise
    raise SyncError("caldav_adresse")


def calendars(acc):
    """Alle Kalender mit Terminen; Aufgabenlisten und abonnierte Kalender nicht."""
    out = []
    for path, p in find(acc, acc["home"], "<d:resourcetype/><d:displayname/><d:current-user-privilege-set/><c:supported-calendar-component-set/>", "1"):
        kind, parts, may = p.get(D + "resourcetype"), p.get(C + "supported-calendar-component-set"), p.get(D + "current-user-privilege-set")
        if kind is None or kind.find(C + "calendar") is None or (parts is not None and not any(x.get("name") == "VEVENT" for x in parts)):
            continue
        name = p[D + "displayname"].text if D + "displayname" in p else None
        write = may is None or any(x.tag in (D + "write", D + "write-content", D + "all") for x in may.iter())
        out.append({"id": path, "name": " ".join((name or posixpath.basename(path.rstrip("/"))).split())[:60] or "Kalender", "writable": write})
    return out


def account(user_id):
    acc = db.one("SELECT * FROM dav_accounts WHERE user_id=?", user_id)
    if not acc:
        raise SyncError("caldav_anmeldung")
    return acc


# ---------------------------------------------------------------- Holen
def pull(cal):
    acc, path, tz = account(cal["user_id"]), cal["google_id"][4:], cal["tz"] or "UTC"
    head = next((p for _, p in find(acc, path, "<s:getctag/><d:sync-token/>")), {})
    mark = next((head[k].text for k in (S + "getctag", D + "sync-token") if k in head and head[k].text), None)
    if not mark or mark != cal["sync_token"]:
        there = {p: etag(x[D + "getetag"].text) for p, x in report(
            acc, path, "calendar-query", '<d:prop><d:getetag/></d:prop><c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"/>'
            "</c:comp-filter></c:filter>") if D + "getetag" in x}
        here = {}
        for n in db.all_("SELECT gid,detag FROM notes WHERE user_id=? AND gcal=? AND gid IS NOT NULL", cal["user_id"], cal["google_id"]):
            here.setdefault(n["gid"].partition("#")[0], n["detag"])
        todo = [h for h, e in there.items() if not e or here.get(h) != e]
        for i in range(0, len(todo), BATCH):
            files = report(acc, path, "calendar-multiget", "<d:prop><d:getetag/><c:calendar-data/></d:prop>"
                           + "".join(f"<d:href>{xml(h)}</d:href>" for h in todo[i:i + BATCH]))
            with db.transaction():
                if not linked(cal):
                    return
                for h, p in files:
                    if C + "calendar-data" in p:
                        keep(cal, h, etag(p[D + "getetag"].text if D + "getetag" in p else ""), p[C + "calendar-data"].text or "", tz)
        with db.transaction():
            if not linked(cal):
                return
            for n in db.all_("SELECT id,gid FROM notes WHERE user_id=? AND gcal=? AND gid IS NOT NULL AND detag IS NOT NULL AND rev=grev",
                             cal["user_id"], cal["google_id"]):
                if n["gid"].partition("#")[0] not in there:
                    abgleich.loosen(n["id"], int(time.time()))
            db.run("UPDATE calendars SET sync_token=? WHERE id=?", mark, cal["id"])
    refresh_dates(acc, cal, path, tz)


def linked(cal):
    return db.one("SELECT 1 FROM calendars WHERE id=? AND google_id=?", cal["id"], cal["google_id"])


def same_file(href):
    """Bedingung für alle Einträge aus einer Datei."""
    return "(gid=? OR substr(gid,1,?)=?)", (href, len(href) + 1, href + "#")


def keep(cal, href, tag, raw, tz):
    """Übernimmt eine Datei: den Termin oder die Serie und jede einzeln geänderte Wiederholung."""
    now, seen = int(time.time()), set()
    where, args = same_file(href)
    try:
        events = ical.read(raw).parts("VEVENT")
        keys = [ical.event_key(e, tz) for e in events]
    except (ValueError, IndexError):
        log.warning("Eine Kalenderdatei ließ sich nicht lesen und fehlt hier")
        events, keys, seen = [], [], {n["gid"] for n in db.all_(f"SELECT gid FROM notes WHERE gcal=? AND {where}", cal["google_id"], *args)}
    name = re.fullmatch(r"([0-9a-f]{32})\.ics", posixpath.basename(href))
    for ev, k in zip(events, keys, strict=True):
        gid = href + ("#" + k if k else "")
        if gid in seen or (ev.value("STATUS") or "").upper() == "CANCELLED":
            continue
        try:
            new, hard = ical.fields(ev, tz, not k and any(keys))
            kalender.parse(new["starts"], new["all_day"]), kalender.parse(new["ends"], new["all_day"])
        except (ValueError, OverflowError, HTTPException):
            log.warning("Ein Termin ließ sich nicht lesen und fehlt hier")
            seen.add(gid)
            continue
        seen.add(gid)
        new["gmaster"] = href if k and None in keys else None
        nid = abgleich.store(cal, gid, new, hard, ical.changed(ev), name[1] if name and not k else ("d:" + gid)[:1000], now)
        if nid:
            db.run("UPDATE notes SET detag=?,draw=? WHERE id=?", tag, None if k else raw, nid)
    for n in db.all_(f"SELECT id,gid FROM notes WHERE user_id=? AND gcal=? AND rev=grev AND {where}", cal["user_id"], cal["google_id"], *args):
        if n["gid"] not in seen:
            abgleich.loosen(n["id"], now)


def refresh_dates(acc, cal, path, tz):
    """Lässt den Server die Wiederholungen umfangreicher Serien ausrechnen: ein Jahr zurück, zwei voraus."""
    now = int(time.time())
    zone = lambda d: (datetime.now(UTC) + timedelta(d)).strftime("%Y%m%dT000000Z")
    for n in db.all_("SELECT id,gid,starts,draw FROM notes WHERE calendar=? AND gcal=? AND archived IS NULL AND dates_at<?",
                     cal["id"], cal["google_id"], now - abgleich.DATES_DAYS * 86400):
        dates = set()
        try:
            single = {ical.event_key(e, tz) for e in ical.read(n["draw"] or "").parts("VEVENT")} - {None}
            for _, p in report(acc, path, "calendar-multiget", f'<d:prop><c:calendar-data><c:expand start="{zone(-365)}" end="{zone(730)}"/>'
                               f'</c:calendar-data></d:prop><d:href>{xml(n["gid"])}</d:href>'):
                for ev in ical.read(p[C + "calendar-data"].text or "").parts("VEVENT") if C + "calendar-data" in p else ():
                    if ev.lines("RRULE"):
                        raise ValueError("Server rechnet Wiederholungen nicht aus")
                    at = ical.when(ev, "DTSTART", tz)
                    if (ical.event_key(ev, tz) or ical.key(at)) not in single:
                        dates.add(ical.local(at, tz))
        except (SyncError, ValueError, IndexError) as err:
            if getattr(err, "wait", False) or getattr(err, "code", "") == "caldav_anmeldung":
                raise
            log.warning("Wiederholungen einer Serie fehlen: %s", err)
            dates = {n["starts"]}
        db.run("UPDATE notes SET dates=?,dates_at=?,freq='',every=1,until=NULL WHERE id=?", json.dumps(sorted(dates)), now, n["id"])


# ---------------------------------------------------------------- Senden
def fetch(acc, href):
    """(Stand, Inhalt) einer Datei oder (None, None), wenn es sie nicht gibt."""
    status, head, text = call(acc, "GET", href, good=(200, 404, 410))
    return (etag(head.get("etag")), text) if status == 200 else (None, None)


def write(acc, href, text, tag):
    """Schreibt nur, wenn die Datei noch den Stand tag hat (None: noch nicht da). Liefert den neuen Stand oder None bei Zwischenruf."""
    guard = {"if_none_match": "*"} if tag is None else {"if_match": tag} if tag else {}
    status, head, _ = call(acc, "PUT", href, text, good=(200, 201, 204, 412), content_type="text/calendar; charset=utf-8", **guard)
    return None if status == 412 else etag(head.get("etag"))


def remove(user_id, gcal, gid):
    """Löscht einen Termin oder nimmt eine Wiederholung aus ihrer Serie. Liefert den letzten Inhalt der Datei."""
    acc, (href, _, one) = account(user_id), gid.partition("#")
    tz = (db.one("SELECT tz FROM calendars WHERE user_id=? AND google_id=?", user_id, gcal) or {}).get("tz") or "UTC"
    for _ in range(3):
        tag, raw = fetch(acc, href)
        if raw is None:
            return None
        if one:
            root = parsed(raw)
            left = ical.drop(root, one, tz)
            if left is False:
                return raw
            if left:
                if write(acc, href, root.text(), tag) is not None:
                    return raw
                continue
        if call(acc, "DELETE", href, good=(200, 204, 404, 410, 412), **({"if_match": tag} if tag else {}))[0] != 412:
            return raw
    raise SyncError("caldav_abgelehnt")


def parsed(raw):
    try:
        root = ical.read(raw)
        if root.parts("VEVENT"):
            return root
    except ValueError:
        pass
    raise SyncError("caldav_abgelehnt")


def push_one(user_id, n):
    acc, tz = account(user_id), n["tz"] or "UTC"
    href, _, one = (n["gid"] or "").partition("#")
    if n["archived"]:
        if n["gid"]:
            raw = remove(user_id, n["google_id"], n["gid"])
            db.run("UPDATE notes SET detag=NULL,draw=COALESCE(?,draw) WHERE id=?", None if one else raw, n["id"])
        return n["gid"]
    try:
        return save(acc, n, href, one, tz)
    except (ValueError, IndexError):
        raise SyncError("caldav_abgelehnt") from None


def save(acc, n, href, one, tz):
    uid = n["uid"] if re.fullmatch(r"[0-9a-f]{32}", n["uid"] or "") else hashlib.sha256(f"{n['uid']}|{n['google_id']}".encode()).hexdigest()[:32]
    fresh = n["google_id"][4:].rstrip("/") + f"/{uid}.ics"
    href = href or fresh
    pick = lambda root: next((e for e in root.parts("VEVENT") if ical.event_key(e, tz) == (one or None)), None)
    base = None
    if n["draw"] and not one:
        saved = pick(parsed(n["draw"]))
        base = saved and ical.fields(saved, tz)[0]
    for _ in range(3):
        tag, raw = fetch(acc, href)
        mine = {**n}
        merged = False
        if raw is None:
            if one and n["gmaster"]:
                raise SyncError("caldav_abgelehnt")  # die ganze Serie ist weg
            if one:
                href, one = fresh, ""
            root = parsed(n["draw"]) if base else None
            ev = root and pick(root)
            old = base
            if not ev:
                (root, ev), old = ical.new(uid), ical.EMPTY
            ical.apply(root, ev, mine, tz, old)
        else:
            root = parsed(raw)
            ev = pick(root)
            if ev is not None and tag != n["detag"]:
                if ical.changed(ev) > n["updated"]:
                    mark(n, href, "")
                    return n["gid"] or href  # dort zuletzt geändert: das Holen gleich danach übernimmt es
                if base:  # beide Seiten geändert: hier nur das, was hier wirklich anders ist
                    there = ical.fields(ev, tz)[0]
                    merged = there != base
                    group = ("starts", "ends", "all_day", "freq", "every", "until")
                    for part in (("title",), ("body",), ("place",), group):
                        if all(n[k] == base[k] for k in part):
                            mine.update({k: there[k] for k in part})
            if ev is None:
                if not one:
                    raise SyncError("caldav_abgelehnt")
                ev, old = ical.add_exception(root, one, tz), ical.EMPTY
            else:
                old = ical.fields(ev, tz)[0]
            if not ical.apply(root, ev, mine, tz, old):
                mark(n, href, "" if merged else tag)
                return href + ("#" + one if one else "")
        text = root.text()
        new = write(acc, href, text, tag)
        if new is None:
            continue  # gerade kam jemand dazwischen: frisch holen und noch einmal
        mark(n, href, "" if merged else new, None if one else text)
        return href + ("#" + one if one else "")
    raise SyncError("caldav_netz", wait=True)


def mark(n, href, tag, raw=None):
    """Merkt sich den neuen Stand bei allen Einträgen aus dieser Datei."""
    where, args = same_file(href)
    db.run(f"UPDATE notes SET detag=? WHERE user_id=? AND (id=? OR (gcal=? AND {where} AND detag IS NOT NULL))", tag, n["user_id"], n["id"], n["google_id"], *args)
    if raw is not None:
        db.run("UPDATE notes SET draw=? WHERE id=?", raw, n["id"])


service = abgleich.Service("dem eigenen Kalenderserver", "dav_accounts", "dav:", pull, push_one, remove, ("caldav_anmeldung", "caldav_adresse"))


# ---------------------------------------------------------------- Schnittstelle
def owner(user=Depends(auth.session_only)):
    """Den Zugang verwaltet man nur angemeldet im Browser, nicht mit einem API-Token."""
    return user


Owner = Depends(owner)


class Account(BaseModel):
    url: str = Field(min_length=3, max_length=500, description="Adresse des Servers, zum Beispiel http://192.168.1.10:6769/dav.php")
    username: str = Field(min_length=1, max_length=200, pattern=r"^[^:\x00-\x1f]+$")
    password: str = Field(min_length=1, max_length=500, pattern=r"^[^\x00-\x1f]+$")


class DavCalendar(BaseModel):
    id: str = Field(min_length=1, max_length=900, description="id aus GET /caldav/calendars")
    tool: Literal["termine", "kalender"] = "kalender"
    color: str = Field("#3b8eea", pattern=r"^#[0-9a-fA-F]{6}$")
    readonly: bool = Field(False, description="Hier nur anzeigen, nie auf dem Server ändern")
    tz: str = Field("Europe/Berlin", max_length=60, description="Zeitzone, in der die Termine hier stehen")


def refuse(err):
    return HTTPException(502 if err.wait else 400, err.code)


@router.get("/caldav")
def status(user=Owner):
    acc = db.one("SELECT url,username FROM dav_accounts WHERE user_id=?", user["id"])
    return acc or {"url": None, "username": None}


@router.put("/caldav")
def connect(body: Account, user=Owner):
    """Prüft den Zugang und speichert ihn. Das Passwort wird nie wieder ausgegeben."""
    try:
        acc = discover(body.url, body.username, body.password)
        there = {"dav:" + c["id"] for c in calendars(acc)}
    except SyncError as err:
        raise refuse(err) from None
    with service.lock, db.transaction():
        used = {c["google_id"] for c in db.all_("SELECT google_id FROM calendars WHERE user_id=? AND google_id LIKE 'dav:%'", user["id"])}
        if used - there:
            raise HTTPException(409, "caldav_anders")
        db.run("INSERT INTO dav_accounts(user_id,url,home,username,password) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
               "url=excluded.url,home=excluded.home,username=excluded.username,password=excluded.password",
               user["id"], acc["url"], acc["home"], acc["username"], acc["password"])
    return {"url": acc["url"], "username": acc["username"]}


@router.delete("/caldav")
def disconnect(user=Owner):
    """Trennt alles. Die Termine bleiben hier und auf dem Server stehen, nur der Abgleich endet."""
    service.disconnect(user["id"])
    return {"ok": True}


@router.get("/caldav/calendars")
def list_calendars(user=Owner):
    """Kalender auf dem Server; linked: hier schon verbunden."""
    used = {c["google_id"] for c in db.all_("SELECT google_id FROM calendars WHERE user_id=? AND google_id LIKE 'dav:%'", user["id"])}
    try:
        return [{**c, "linked": "dav:" + c["id"] in used} for c in calendars(account(user["id"]))]
    except SyncError as err:
        raise refuse(err) from None


@router.post("/caldav/calendars")
def add_calendar(body: DavCalendar, user=Owner):
    """Legt einen neuen, verbundenen Kalender an. Vorhandene Kalender werden nie zum Server geschickt."""
    try:
        ZoneInfo(body.tz)
    except (ValueError, OSError, KeyError):
        raise HTTPException(400, "eingabe") from None
    found = next((c for c in list_calendars(user) if c["id"] == body.id), None)
    if not found:
        raise HTTPException(400, "caldav_fehlt")
    if found["linked"]:
        raise HTTPException(409, "caldav_doppelt")
    cid = kalender.create(kalender.NewCalendar(tool=body.tool, name=found["name"], color=body.color), user)["id"]
    db.run("UPDATE calendars SET google_id=?,tz=?,readonly=? WHERE id=?", "dav:" + body.id, body.tz, int(body.readonly or not found["writable"]), cid)
    service.sync(user["id"])
    return next(c for c in kalender.listing(user) if c["id"] == cid)


@router.post("/caldav/sync")
def sync_now(user=Owner):
    service.sync(user["id"])
    return kalender.listing(user)
