"""Kalender und Terminlisten: beides sind Sammlungen von Terminen, je Benutzer beliebig viele.

Termine liegen als Einträge der Art "termin" in der Tabelle notes und nutzen so Archiv, Suche und rev mit.
Zeiten sind Ortszeiten ohne Zone ("2027-01-31T18:30", ganztägig "2027-01-31") und lassen sich als Text vergleichen.
"""
import json
from datetime import date, datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import auth, db

router = APIRouter(tags=["Kalender"])
User = Depends(auth.current)
MAX_DAYS = 800
TOOLS = ("termine", "kalender")
# Einträge aus Kalendern, die auch unter Termine stehen; bei einer Serie gilt das auch für einzeln geänderte Termine
LISTED = ("(c.tool='kalender' AND (c.listed=1 OR n.listed=1 OR EXISTS(SELECT 1 FROM notes m WHERE m.gid=n.gmaster AND m.gcal=n.gcal "
          "AND m.user_id=n.user_id AND m.listed=1)))")


def writer(user=User):
    if not user["can_write"]:
        raise HTTPException(403, "keine_schreibrechte")
    return user


Writer = Depends(writer)


class Calendar(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^\S(.*\S)?$")
    color: str = Field("#8b6be8", pattern=r"^#[0-9a-fA-F]{6}$")


class NewCalendar(Calendar):
    tool: Literal["termine", "kalender"] = Field("kalender", description="Terminliste oder Kalender")


class ChangeCalendar(Calendar):
    listed: bool | None = Field(None, description="Alle Einträge eines Kalenders auch unter Termine zeigen; fehlt es, bleibt es, wie es ist")
    all_day: bool | None = Field(None, description="Nur für abonnierte Kalender: Termine immer ganztägig zeigen")


class Order(BaseModel):
    ids: list[int] = Field(max_length=1000)


def defaults(user_id):
    """Jeder Benutzer hat mindestens eine Terminliste und einen Kalender, in die er schreiben darf."""
    for tool, name, color in (("termine", "Termine", "#e0567a"), ("kalender", "Kalender", "#8b6be8")):
        db.run("INSERT INTO calendars(user_id,tool,name,color,pos) SELECT ?,?,?,?,1 WHERE NOT EXISTS"
               "(SELECT 1 FROM calendars WHERE user_id=? AND tool=? AND readonly=0)", user_id, tool, name, color, user_id, tool)


def own(cid, user):
    c = db.one("SELECT * FROM calendars WHERE id=? AND user_id=?", cid, user["id"])
    if not c:
        raise HTTPException(404, "kalender_fehlt")
    return c


def writable(cid, user):
    c = own(cid, user)
    if c["readonly"]:
        raise HTTPException(403, "kalender_nur_lesen")
    return c


def listing(user):
    out = db.all_("SELECT c.id,c.tool,c.name,c.color,c.google_id,c.readonly,c.synced,c.sync_error,c.listed,c.all_day,"
                  "(SELECT url FROM abos a WHERE a.user_id=c.user_id AND a.key=c.google_id) AS host,(SELECT COUNT(*) FROM notes n WHERE n.calendar=c.id AND "
                   "n.archived IS NULL) AS count FROM calendars c WHERE c.user_id=? ORDER BY c.pos,c.id", user["id"])
    for c in out:  # vom Link eines abonnierten Kalenders nur der Anbieter, denn der Rest kann geheim sein
        c["host"] = urlsplit(c["host"]).hostname if c["host"] else None
    return out


@router.get("/calendars")
def calendars(user=User):
    return listing(user)


@router.post("/calendars")
def create(body: NewCalendar, user=Writer):
    pos = db.one("SELECT COALESCE(MAX(pos),0)+1 AS p FROM calendars WHERE user_id=?", user["id"])["p"]
    return {"id": db.run("INSERT INTO calendars(user_id,tool,name,color,pos) VALUES(?,?,?,?,?)",
                         user["id"], body.tool, body.name, body.color, pos).lastrowid}


@router.put("/calendars/order")
def order(body: Order, user=Writer):
    with db.transaction():
        for pos, cid in enumerate(body.ids, 1):
            db.run("UPDATE calendars SET pos=? WHERE id=? AND user_id=?", pos, cid, user["id"])
    return {"ok": True}


@router.put("/calendars/{cid}")
def change(cid: int, body: ChangeCalendar, user=Writer):
    c = own(cid, user)
    listed, all_day = (c[k] if v is None else int(v) for k, v in (("listed", body.listed), ("all_day", body.all_day)))
    if all_day and not (c["google_id"] or "").startswith("abo:"):
        raise HTTPException(400, "eingabe")
    db.run("UPDATE calendars SET name=?,color=?,listed=?,all_day=? WHERE id=?", body.name, body.color, listed, all_day, cid)
    if all_day != c["all_day"]:
        from . import abo
        abo.service.sync(user["id"], only=cid)  # die Uhrzeiten kennt nur der Anbieter
    return {"ok": True}


@router.delete("/calendars/{cid}")
def delete(cid: int, user=Writer):
    """Die Termine darin kommen ins Archiv. Der letzte beschreibbare Kalender und die letzte Terminliste bleiben."""
    with db.transaction():
        c = own(cid, user)
        tool = c["tool"]
        # Mindestens einer bleibt beschreibbar, damit neue und wiederhergestellte Termine immer einen Platz haben
        if not c["google_id"] and not db.one("SELECT 1 FROM calendars WHERE user_id=? AND tool=? AND id<>? AND readonly=0", user["id"], tool, cid):
            raise HTTPException(409, "letzter_kalender")
        if c["google_id"]:  # nur ein Spiegel: auf der Gegenseite bleibt alles stehen
            db.run("UPDATE notes SET gid=NULL,grev=-1 WHERE calendar=? AND gid IS NOT NULL", cid)
            db.run("DELETE FROM notes WHERE calendar=? AND grev=-1", cid)
        db.run("UPDATE notes SET archived=?,pinned=0,rev=rev+1 WHERE calendar=? AND archived IS NULL",
               int(datetime.now().timestamp()), cid)
        db.run("DELETE FROM abos WHERE user_id=? AND key=?", user["id"], c["google_id"] or "")
        db.run("DELETE FROM calendars WHERE id=?", cid)
        defaults(user["id"])
    return {"ok": True}


# ---------------------------------------------------------------- Zeiten
def parse(text, all_day):
    """Liest eine Zeit streng im erwarteten Format; liefert immer ein datetime."""
    try:
        d = datetime.strptime(text or "", "%Y-%m-%d" if all_day else "%Y-%m-%dT%H:%M")
    except ValueError:
        raise HTTPException(400, "zeit_ungueltig") from None
    if not 1900 <= d.year <= 2200:
        raise HTTPException(400, "zeit_ungueltig")
    return d


def text(d, all_day):
    return d.strftime("%Y-%m-%d" if all_day else "%Y-%m-%dT%H:%M")


def checked(body):
    """Beginn und Ende geprüft und einheitlich geschrieben."""
    a = parse(body.starts, body.all_day)
    b = parse(body.ends, body.all_day) if body.ends else a
    if b < a or (body.freq and body.until and body.until < a.date()):
        raise HTTPException(400, "zeit_ungueltig")
    return text(a, body.all_day), text(b, body.all_day)


def add_months(d, n):
    """Gleicher Tag n Monate später oder None, wenn es ihn dort nicht gibt (31. Februar)."""
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    try:
        return d.replace(year=y, month=m + 1)
    except ValueError:
        return None


def occurrences(e, first, last):
    """Alle Wiederholungen eines Termins, die den Zeitraum first <= Tag < last berühren, als (Beginn, Ende)."""
    begin, end = parse(e["starts"], e["all_day"]), parse(e["ends"], e["all_day"])
    length = end - begin
    if e["dates"]:  # von der Gegenseite ausgerechnet
        for d in json.loads(e["dates"]):
            a = parse(d, e["all_day"])
            if a.date() < last and (a + length).date() >= first:
                yield d, text(a + length, e["all_day"])
        return
    if not e["freq"]:
        if begin.date() < last and end.date() >= first:
            yield e["starts"], e["ends"]
        return
    every = max(1, e["every"])
    until = date.fromisoformat(e["until"]) if e["until"] else None
    days = {"tag": every, "woche": 7 * every}.get(e["freq"])
    months = every * (12 if e["freq"] == "jahr" else 1)
    gap = (first - begin.date()).days - length.days - 1  # Wiederholungen weit vor dem Zeitraum überspringen
    k = max(0, gap // days if days else gap // 31 // months)
    while True:
        a = begin + timedelta(days * k) if days else add_months(begin, months * k)
        k += 1
        if a is None:
            continue
        if a.date() >= last or (until and a.date() > until):
            return
        if (a + length).date() >= first:
            yield text(a, e["all_day"]), text(a + length, e["all_day"])


def events(user, first, last, tool=None):
    """Termine eines Zeitraums, jede Wiederholung einzeln, nach Beginn sortiert."""
    from .notes import shape
    rows = db.all_("SELECT n.*,c.tool FROM notes n JOIN calendars c ON c.id=n.calendar WHERE n.user_id=? AND n.kind='termin' "
                   "AND n.archived IS NULL AND n.starts<? AND (n.freq<>'' OR n.dates IS NOT NULL OR n.ends>=?)" + (f" AND (c.tool=?{' OR ' + LISTED if tool == 'termine' else ''})" if tool else ""),
                   user["id"], last.isoformat(), first.isoformat(), *([tool] if tool else []))
    out = []
    for e in rows:
        kind = e.pop("tool")
        s = shape(e, user, True)
        out += [{**s, "tool": kind, "at": a, "till": b} for a, b in occurrences(e, first, last)]
    return sorted(out, key=lambda x: (x["at"], x["title"].casefold(), x["id"]))


def upcoming(user, tool, limit, now):
    """Die nächsten Termine ab now (Ortszeit als Text), höchstens ein Jahr voraus."""
    today = parse(now, False).date()
    found = [e for e in events(user, today, today + timedelta(366), tool) if e["all_day"] or e["till"] >= now]
    return found[:limit]


def listed(user):
    """Anzahl der Kalendereinträge, die auch unter Termine stehen."""
    return db.one(f"SELECT COUNT(*) AS n FROM notes n JOIN calendars c ON c.id=n.calendar WHERE n.user_id=? AND n.archived IS NULL AND {LISTED}", user["id"])["n"]


@router.get("/events")
def list_events(start: date, end: date, tool: Literal["termine", "kalender"] | None = None, user=User):
    """Termine von start bis vor end, höchstens 800 Tage. at und till sind Beginn und Ende dieser Wiederholung.
    tool=termine nennt auch Kalendereinträge, bei denen „Auch unter Termine zeigen“ gesetzt ist."""
    if not 0 < (end - start).days <= MAX_DAYS:
        raise HTTPException(400, "zeit_ungueltig")
    return events(user, start, end, tool)
