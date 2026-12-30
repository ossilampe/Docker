"""Abgleich mit Google Kalender über ein Dienstkonto.

Der Benutzer gibt einzelne Kalender für die Adresse des Dienstkontos frei; nur diese sind erreichbar.
Wie die Termine gespiegelt werden, steht in abgleich.py.
"""
import base64
import json
import logging
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import abgleich, auth, db, kalender
from .abgleich import NoRedirect, SyncError as GoogleError

log = logging.getLogger("google")
router = APIRouter(tags=["Google Kalender"])
# Feste Adressen: aus der Schlüsseldatei wird bewusst keine übernommen
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3/calendars/"
SCOPE = "https://www.googleapis.com/auth/calendar.events"
MAX_REPLY = 30_000_000
DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
FREQ = {"DAILY": "tag", "WEEKLY": "woche", "MONTHLY": "monat", "YEARLY": "jahr"}
_tokens = {}


# ---------------------------------------------------------------- Verbindung
def send(method, url, headers, data=None):
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
            text = r.read(MAX_REPLY + 1)
    except urllib.error.HTTPError as err:
        return err.code, err.read(20_000).decode("utf-8", "replace")
    except OSError as err:
        log.warning("Google nicht erreichbar: %s", err)
        raise GoogleError("google_netz", wait=True) from None
    if len(text) > MAX_REPLY:
        raise GoogleError("google_netz", wait=True)
    return 200, text.decode("utf-8")


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=")


def access_token(user_id):
    """Kurzlebiger Zugang (eine Stunde), unterschrieben mit dem Schlüssel des Dienstkontos."""
    k = db.one("SELECT email,key FROM google_keys WHERE user_id=?", user_id)
    if not k:
        raise GoogleError("google_schluessel")
    cached = _tokens.get(user_id)
    if cached and cached[0] == k["key"] and cached[2] > time.time() + 60:
        return cached[1]
    token, seconds = request_token(k["email"], k["key"])
    _tokens[user_id] = (k["key"], token, time.time() + seconds)
    return token


def request_token(email, pem):
    now = int(time.time())
    text = b64(b'{"alg":"RS256","typ":"JWT"}') + b"." + b64(json.dumps(
        {"iss": email, "scope": SCOPE, "aud": TOKEN_URL, "iat": now, "exp": now + 3600}).encode())
    key = serialization.load_pem_private_key(pem.encode(), None)
    jwt = text + b"." + b64(key.sign(text, padding.PKCS1v15(), hashes.SHA256()))
    status, reply = send("POST", TOKEN_URL, {"content-type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode(
        {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt.decode()}).encode())
    if status in (400, 401, 403):
        raise GoogleError("google_schluessel")
    if status != 200:
        raise GoogleError("google_netz", status, wait=True)
    found = json.loads(reply)
    return found["access_token"], int(found.get("expires_in", 3600))


def call(user_id, method, gcal, path="", params=None, body=None):
    url = API + urllib.parse.quote(gcal, safe="") + "/events" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"authorization": "Bearer " + access_token(user_id), "accept": "application/json"}
    if body is not None:
        headers["content-type"] = "application/json"
    status, text = send(method, url, headers, None if body is None else json.dumps(body).encode())
    if status == 200:
        return json.loads(text) if text else {}
    if status == 401:
        _tokens.pop(user_id, None)
        raise GoogleError("google_schluessel", status)
    if status == 429 or status >= 500 or "ateLimitExceeded" in text or "quotaExceeded" in text:
        raise GoogleError("google_spaeter", status, wait=True)
    if "accessNotConfigured" in text or "SERVICE_DISABLED" in text:
        raise GoogleError("google_api_aus", status)
    raise GoogleError({403: "google_rechte", 404: "google_fehlt"}.get(status, "google_abgelehnt"), status)


def pages(user_id, gcal, path="", params=None):
    """Alle Seiten einer Abfrage; liefert (Einträge, letzte Seite)."""
    out, params = [], {**(params or {}), "maxResults": 2500}
    for _ in range(40):
        page = call(user_id, "GET", gcal, path, params)
        out += page.get("items", [])
        if not page.get("nextPageToken"):
            return out, page
        params["pageToken"] = page["nextPageToken"]
    raise GoogleError("google_abgelehnt")


def quoted(gid):
    return "/" + urllib.parse.quote(gid, safe="")


# ---------------------------------------------------------------- Umrechnen
def local(when, tz):
    """Google-Zeit als Ortszeit des Kalenders: (Text, ganztägig)"""
    if when.get("date"):
        return date.fromisoformat(when["date"]).isoformat(), True
    d = datetime.fromisoformat(when["dateTime"])
    if d.tzinfo is None:
        d = d.replace(tzinfo=ZoneInfo(when.get("timeZone") or tz))
    return d.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%dT%H:%M"), False


def simple_rule(lines, starts, tz):
    """(freq, every, until), wenn unsere Felder die Wiederholung genau abbilden, sonst None."""
    if not lines:
        return "", 1, None
    if len(lines) != 1 or not lines[0].startswith("RRULE:"):
        return None
    p = dict(x.split("=", 1) for x in lines[0][6:].split(";") if "=" in x)
    day, freq = date.fromisoformat(starts[:10]), FREQ.get(p.pop("FREQ", ""))
    every, until = p.pop("INTERVAL", "1"), p.pop("UNTIL", None)
    p.pop("WKST", None)
    same = {"woche": {"BYDAY": DAYS[day.weekday()]}, "monat": {"BYMONTHDAY": str(day.day)},
            "jahr": {"BYMONTHDAY": str(day.day), "BYMONTH": str(day.month)}}.get(freq, {})
    if not freq or not every.isdigit() or not 1 <= int(every) <= 99 or any(same.get(k) != v for k, v in p.items()):
        return None
    if freq == "jahr" and len(p) == 1:
        return None
    if until and "T" in until:
        end = datetime.strptime(until.rstrip("Z"), "%Y%m%dT%H%M%S")
        end = end.replace(tzinfo=UTC).astimezone(ZoneInfo(tz)) if until.endswith("Z") else end
        last = end.date() - timedelta(len(starts) > 10 and end.strftime("%H:%M") < starts[11:])
    else:
        last = datetime.strptime(until, "%Y%m%d").date() if until else None
    return freq, int(every), last.isoformat() if last else None


def from_google(e, tz):
    """Unsere Felder für einen Google-Termin; dates_at=0 heißt: Wiederholungen noch bei Google abrufen."""
    starts, all_day = local(e["start"], tz)
    ends, _ = local(e.get("end") or e["start"], tz)
    if all_day:
        ends = (date.fromisoformat(ends) - timedelta(1)).isoformat()  # Google nennt den Tag danach
    out = {"title": (e.get("summary") or "")[:300], "body": (e.get("description") or "")[:200_000], "place": (e.get("location") or "")[:300],
           "starts": starts, "ends": max(starts, ends), "all_day": int(all_day), "gmaster": e.get("recurringEventId")}
    kalender.parse(out["starts"], all_day), kalender.parse(out["ends"], all_day)
    rule = simple_rule(e.get("recurrence"), starts, tz)
    out["freq"], out["every"], out["until"] = rule or ("", 1, None)
    return out, rule is None


def rule_lines(n, tz):
    """Unsere Wiederholung als RRULE; leer bei einmaligen Terminen."""
    if not n["freq"]:
        return []
    text = f"RRULE:FREQ={next(k for k, v in FREQ.items() if v == n['freq'])}"
    if n["every"] > 1:
        text += f";INTERVAL={n['every']}"
    if n["until"]:
        last = datetime.fromisoformat(n["until"] + "T23:59:59").replace(tzinfo=ZoneInfo(tz))
        text += ";UNTIL=" + (n["until"].replace("-", "") if n["all_day"] else last.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ"))
    return [text]


def to_google(n, tz):
    out = {"summary": n["title"], "description": n["body"], "location": n["place"]}
    if n["dates"] is not None:
        return out  # Zeiten und Regel einer umfangreichen Serie bleiben, wie sie bei Google sind
    if n["all_day"]:
        after = (date.fromisoformat(n["ends"]) + timedelta(1)).isoformat()
        out["start"], out["end"] = ({"date": d, "dateTime": None, "timeZone": None} for d in (n["starts"], after))
    else:
        out["start"], out["end"] = ({"date": None, "dateTime": d + ":00", "timeZone": tz} for d in (n["starts"], n["ends"]))
    if not n["gmaster"]:
        rule = rule_lines(n, tz)
        out["recurrence"] = rule
    return out


def without_none(x):
    return {k: without_none(v) for k, v in x.items() if v is not None} if isinstance(x, dict) else x


# ---------------------------------------------------------------- Holen
def pull(cal):
    uid, gcal, now = cal["user_id"], cal["google_id"], int(time.time())
    border = datetime.now(UTC) - timedelta(365)
    full = not cal["sync_token"]
    try:
        items, last = pages(uid, gcal, params={"timeMin": border.strftime("%Y-%m-%dT%H:%M:%SZ")} if full else {"syncToken": cal["sync_token"]})
    except GoogleError as err:
        if err.status != 410 or full:
            raise
        db.run("UPDATE calendars SET sync_token=NULL WHERE id=?", cal["id"])  # Merkzettel abgelaufen: alles neu holen
        return pull({**cal, "sync_token": None})
    tz = last.get("timeZone") or cal["tz"] or "UTC"
    with db.transaction():
        if not db.one("SELECT 1 FROM calendars WHERE id=? AND google_id=?", cal["id"], gcal):
            return  # inzwischen getrennt
        seen, touched = set(), set()
        for e in items:
            seen.add(e["id"])
            old = db.one("SELECT * FROM notes WHERE user_id=? AND gcal=? AND gid=?", uid, gcal, e["id"])
            if e.get("recurringEventId"):
                touched.add(e["recurringEventId"])
            if e.get("status") == "cancelled":
                if old:
                    db.run("UPDATE notes SET archived=COALESCE(archived,?),pinned=0,rev=rev+1,grev=rev+1 WHERE id=?", now, old["id"])
                continue
            if e.get("eventType") == "workingLocation" or not e.get("start"):
                continue
            try:
                new, hard = from_google(e, tz)
            except (ValueError, KeyError, HTTPException):
                log.warning("Ein Termin ließ sich nicht lesen und fehlt hier")
                continue
            own = e["id"][2:] if re.fullmatch(r"nc[0-9a-f]{32}", e["id"]) else "g:" + e["id"]
            changed = datetime.fromisoformat(e.get("updated", "1970-01-01T00:00:00Z")).timestamp()
            abgleich.store(cal, e["id"], new, hard, changed, own, now)
        for master in touched:
            db.run("UPDATE notes SET dates_at=0 WHERE user_id=? AND gcal=? AND gid=?", uid, gcal, master)
        if full:  # Google nennt es nicht mehr
            edge = (border + timedelta(2)).date().isoformat()
            for n in db.all_("SELECT id,gid FROM notes WHERE calendar=? AND gcal=? AND archived IS NULL AND rev=grev AND "
                             "(ends>? OR (freq<>'' AND COALESCE(until,'9')>?))", cal["id"], gcal, edge, edge):
                if n["gid"] not in seen:
                    abgleich.loosen(n["id"], now)
        db.run("UPDATE calendars SET sync_token=?,tz=?,readonly=? WHERE id=?", last.get("nextSyncToken"), tz,
               int(last.get("accessRole") not in ("writer", "owner")), cal["id"])
        kalender.defaults(uid)  # falls Google gerade dem einzigen Kalender das Schreibrecht genommen hat
    refresh_dates(cal, tz)


def refresh_dates(cal, tz):
    """Lässt Google die Wiederholungen umfangreicher Serien ausrechnen: ein Jahr zurück, zwei voraus."""
    now = int(time.time())
    for n in db.all_("SELECT id,gid FROM notes WHERE calendar=? AND gcal=? AND archived IS NULL AND dates_at<?",
                     cal["id"], cal["google_id"], now - abgleich.DATES_DAYS * 86400):
        zone = lambda days: (datetime.now(UTC) + timedelta(days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        found, _ = pages(cal["user_id"], cal["google_id"], quoted(n["gid"]) + "/instances", {"timeMin": zone(-365), "timeMax": zone(730)})
        single = {x["gid"] for x in db.all_("SELECT gid FROM notes WHERE user_id=? AND gcal=? AND gmaster=?", cal["user_id"], cal["google_id"], n["gid"])}
        dates = sorted(local(e["start"], tz)[0] for e in found if e.get("status") != "cancelled" and e["id"] not in single and e.get("start"))
        db.run("UPDATE notes SET dates=?,dates_at=?,freq='',every=1,until=NULL WHERE id=?", json.dumps(dates), now, n["id"])


# ---------------------------------------------------------------- Senden
def push_one(user_id, n):
    gcal, gid, tz = n["google_id"], n["gid"], n["tz"] or "UTC"
    if n["archived"]:
        if gid:
            try:
                call(user_id, "DELETE", gcal, quoted(gid))
            except GoogleError as err:
                if err.status not in (404, 410):
                    raise
        return gid
    body = to_google(n, tz)
    if gid:
        try:
            call(user_id, "PATCH", gcal, quoted(gid), body={**body, "status": "confirmed"})
            return gid
        except GoogleError as err:
            if err.status not in (404, 410):
                raise
        gid = "nc" + secrets.token_hex(16)
    else:
        gid = "nc" + (n["uid"] if re.fullmatch(r"[0-9a-f]{32}", n["uid"] or "") else secrets.token_hex(16))
    try:
        call(user_id, "POST", gcal, body={**without_none(body), "id": gid})
    except GoogleError as err:
        if err.status != 409:
            raise
        call(user_id, "PATCH", gcal, quoted(gid), body={**body, "status": "confirmed"})  # war schon einmal dort
    return gid


def remove(user_id, gcal, gid):
    call(user_id, "DELETE", gcal, quoted(gid))


service = abgleich.Service("Google Kalender", "google_keys", "", pull, push_one, remove, ("google_schluessel", "google_api_aus"))


# ---------------------------------------------------------------- Schnittstelle
def owner(user=Depends(auth.session_only)):
    """Den Google-Zugang verwaltet man nur angemeldet im Browser, nicht mit einem API-Token."""
    return user


Owner = Depends(owner)


class KeyFile(BaseModel):
    key: str = Field(max_length=20_000, description="Inhalt der JSON-Datei des Dienstkontos")


class GoogleCalendar(BaseModel):
    google_id: str = Field(pattern=r"^[^\s@:]{1,200}@[a-zA-Z0-9.-]{3,60}$", description="Kalender-ID aus den Google-Einstellungen")
    tool: Literal["termine", "kalender"] = "kalender"
    color: str = Field("#3b8eea", pattern=r"^#[0-9a-fA-F]{6}$")


def refuse(err):
    return HTTPException(502 if err.wait else 400, err.code)


@router.get("/google")
def status(user=Owner):
    k = db.one("SELECT email FROM google_keys WHERE user_id=?", user["id"])
    return {"email": k["email"] if k else None}


@router.put("/google")
def connect(body: KeyFile, user=Owner):
    """Prüft den Schlüssel bei Google und speichert ihn. Er wird nie wieder ausgegeben."""
    try:
        found = json.loads(body.key)
        email, pem = found["client_email"], found["private_key"]
        good = found["type"] == "service_account" and re.fullmatch(r"[a-z0-9-]{1,100}@[a-z0-9.-]{1,150}\.gserviceaccount\.com", email)
        key = serialization.load_pem_private_key(pem.encode(), None)
        if not good or not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
            raise ValueError
    except Exception:
        raise HTTPException(400, "google_datei") from None
    try:
        request_token(email, pem)
    except GoogleError as err:
        raise refuse(err) from None
    with service.lock:
        db.run("INSERT INTO google_keys(user_id,email,key) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET email=excluded.email,key=excluded.key",
               user["id"], email, pem)
        _tokens.pop(user["id"], None)
    return {"email": email}


@router.delete("/google")
def disconnect(user=Owner):
    """Trennt alles. Die Termine bleiben hier und bei Google stehen, nur der Abgleich endet."""
    service.disconnect(user["id"])
    _tokens.pop(user["id"], None)
    return {"ok": True}


@router.post("/google/calendars")
def add_calendar(body: GoogleCalendar, user=Owner):
    """Legt einen neuen, verbundenen Kalender an. Vorhandene Kalender werden nie zu Google geschickt."""
    if db.one("SELECT 1 FROM calendars WHERE user_id=? AND google_id=?", user["id"], body.google_id):
        raise HTTPException(409, "google_doppelt")
    try:
        page = call(user["id"], "GET", body.google_id, params={"maxResults": 1})
    except GoogleError as err:
        raise refuse(err) from None
    name = " ".join((page.get("summary") or body.google_id).split())[:60]
    cid = kalender.create(kalender.NewCalendar(tool=body.tool, name=name, color=body.color), user)["id"]
    db.run("UPDATE calendars SET google_id=?,tz=?,readonly=? WHERE id=?", body.google_id, page.get("timeZone"),
           int(page.get("accessRole") not in ("writer", "owner")), cid)
    service.sync(user["id"])
    return next(c for c in kalender.listing(user) if c["id"] == cid)


@router.post("/google/sync")
def sync_now(user=Owner):
    service.sync(user["id"])
    return kalender.listing(user)
