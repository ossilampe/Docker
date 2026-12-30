"""Alle Einträge (Links, Listen, ToDo, Termine, Notizen), Kategorien, Übersicht und das Archiv."""
import json
import logging
import re
import secrets
import time
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field

from . import abteilungen, auth, db, kalender, symbole

log = logging.getLogger("notizen")
router = APIRouter()
ARCHIVE_DAYS = 30  # Vorgabe, je Benutzer änderbar; 0 = nie von selbst löschen
ARCHIVE_CHOICES = (0, 7, 30, 90, 365)
EXCERPT = 400
User = Depends(auth.current)

_md = MarkdownIt("js-default", {"html": False, "linkify": False, "breaks": True})


def _open_outside(self, tokens, idx, options, env):
    tokens[idx].attrSet("target", "_blank")
    tokens[idx].attrSet("rel", "noopener noreferrer")
    return self.renderToken(tokens, idx, options, env)


_md.add_render_rule("link_open", _open_outside)
Writer = kalender.Writer
Kind = Literal["notiz", "liste", "todo", "link", "termin"]
# Jedes Tool hat eigene Kategorien. Termine haben keine, sie sind über Kalender und Terminlisten geordnet
Tool = Literal["links", "listen", "todo", "notizen"]
TOOL = {"link": "links", "liste": "listen", "todo": "todo", "notiz": "notizen"}
PREVIEW = 4  # Zeilen je Kachel auf der Übersicht
# Nur Webadressen: javascript: und Ähnliches darf nie anklickbar werden
URL = re.compile(r"https?://[^\s/\"'<>\\]+[^\s\"<>\\]*", re.I)


def fold(text):
    return " ".join(text.casefold().split())


def archive_days(prefs):
    days = prefs.get("archiveDays", ARCHIVE_DAYS)
    return days if days in ARCHIVE_CHOICES else ARCHIVE_DAYS


def purge(now=None):
    """Löscht endgültig, was länger als eingestellt im Archiv liegt."""
    now, count = now or int(time.time()), 0
    for u in db.all_("SELECT id,prefs FROM users"):
        days = archive_days(json.loads(u["prefs"]))
        if days:
            count += db.run("DELETE FROM notes WHERE user_id=? AND archived<?", u["id"], now - days * 86400).rowcount
    if count:
        log.info("%d Einträge aus dem Archiv endgültig gelöscht", count)
    return count


# ---------------------------------------------------------------- Kategorien
class Category(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^\S(.*\S)?$")
    color: str = Field("#9aa5b1", pattern=r"^#[0-9a-fA-F]{6}$")


class NewCategory(Category):
    tool: Tool = "notizen"


class Order(BaseModel):
    ids: list[int] = Field(max_length=1000)


def own_category(cid, user, tool=None):
    c = db.one("SELECT tool FROM categories WHERE id=? AND user_id=?", cid, user["id"])
    if not c or tool not in (None, c["tool"]):
        raise HTTPException(404, "kategorie_fehlt")
    return c["tool"]


def free_name(name, user, tool, but=0):
    if db.one("SELECT 1 FROM categories WHERE user_id=? AND tool=? AND key=? AND id<>?", user["id"], tool, fold(name), but):
        raise HTTPException(409, "kategorie_vergeben")


def add_category(user_id, tool, name, color):
    pos = db.one("SELECT COALESCE(MAX(pos),0)+1 AS p FROM categories WHERE user_id=?", user_id)["p"]
    return db.run("INSERT INTO categories(user_id,tool,name,key,color,pos) VALUES(?,?,?,?,?,?)",
                  user_id, tool, name, fold(name), color, pos).lastrowid


def open_tasks(rows):
    """Offene Aufgaben aus allen ToDo-Listen: zuerst nach Termin, dann wichtige."""
    out = [{"note": n["id"], "list": n["title"], "id": i["id"], "text": i["text"], "star": i.get("star", False),
            "due": i.get("due") or n["due"]} for n in rows for i in n["items"] if not i["done"]]
    return sorted(out, key=lambda t: (t["due"] or "9999", not t["star"]))


@router.get("/overview", tags=["Übersicht"])
def overview(now: str | None = Query(None, max_length=16), user=User):
    """Alles für Menü und Startseite: Kategorien, Kalender, Zahlen und je Tool eine kurze Vorschau.
    now ist die Ortszeit des Geräts (2027-01-31T18:30), denn der Server läuft oft in UTC."""
    now = kalender.text(kalender.parse(now, False) if now else datetime.now(), False)
    counts = {r["kind"]: r["n"] for r in db.all_(
        "SELECT kind,COUNT(*) AS n FROM notes WHERE user_id=? AND archived IS NULL GROUP BY kind", user["id"])}
    rest = db.one("SELECT COUNT(*) AS archiv FROM notes WHERE user_id=? AND archived IS NOT NULL", user["id"])
    cats = db.all_("SELECT c.id,c.tool,c.name,c.color,(SELECT COUNT(*) FROM notes n WHERE n.category=c.id AND n.archived IS NULL)"
                   " AS count FROM categories c WHERE c.user_id=? ORDER BY c.pos,c.id", user["id"])
    cals = kalender.listing(user)

    def newest(kind, limit):
        return [shape(n, user, True) for n in db.all_(
            "SELECT * FROM notes WHERE user_id=? AND archived IS NULL AND kind=? ORDER BY pinned DESC,updated DESC,id DESC "
            "LIMIT ?", user["id"], kind, limit)]

    tasks, today = open_tasks(newest("todo", -1)), now[:10]
    tools = {
        "links": {"count": counts.get("link", 0), "items": newest("link", PREVIEW)},
        "listen": {"count": counts.get("liste", 0), "items": newest("liste", PREVIEW)},
        "todo": {"count": len(tasks), "late": sum(1 for t in tasks if t["due"] and t["due"] < today), "items": tasks[:PREVIEW]},
        "notizen": {"count": counts.get("notiz", 0), "items": newest("notiz", PREVIEW)},
    }
    for tool in kalender.TOOLS:
        tools[tool] = {"count": sum(c["count"] for c in cals if c["tool"] == tool),
                       "items": kalender.upcoming(user, tool, PREVIEW, now)}
    tools["termine"]["count"] += kalender.listed(user)
    return {"categories": cats, "calendars": cals, "tools": tools, "totals": rest}


@router.post("/categories", tags=["Kategorien"])
def create_category(body: NewCategory, user=Writer):
    with db.transaction():
        free_name(body.name, user, body.tool)
        return {"id": add_category(user["id"], body.tool, body.name, body.color)}


@router.put("/categories/order", tags=["Kategorien"])
def order_categories(body: Order, user=Writer):
    with db.transaction():
        for pos, cid in enumerate(body.ids, 1):
            db.run("UPDATE categories SET pos=? WHERE id=? AND user_id=?", pos, cid, user["id"])
    return {"ok": True}


@router.put("/categories/{cid}", tags=["Kategorien"])
def change_category(cid: int, body: Category, user=Writer):
    with db.transaction():
        free_name(body.name, user, own_category(cid, user), cid)
        db.run("UPDATE categories SET name=?,key=?,color=? WHERE id=?", body.name, fold(body.name), body.color, cid)
    return {"ok": True}


@router.delete("/categories/{cid}", tags=["Kategorien"])
def delete_category(cid: int, user=Writer):
    """Die Einträge bleiben erhalten und stehen danach unter „Ohne Kategorie“."""
    own_category(cid, user)
    db.run("DELETE FROM categories WHERE id=?", cid)
    return {"ok": True}


# ---------------------------------------------------------------- Notizen
class Item(BaseModel):
    id: str = Field("", max_length=40)
    text: str = Field(max_length=2000)
    done: bool = False
    due: date | None = Field(None, description="Nur bei ToDo-Listen")
    star: bool = Field(False, description="Wichtig, nur bei ToDo-Listen")
    qty: str = Field("", max_length=40, description="Menge, nur bei Einkaufslisten")
    area: str = Field("", max_length=20, description="Abteilung, nur bei Einkaufslisten; leer: vorschlagen")


class NoteIn(BaseModel):
    kind: Kind = "notiz"
    title: str = Field("", max_length=300)
    body: str = Field("", max_length=200_000)
    items: list[Item] = Field([], max_length=1000)
    category: int | None = None
    due: date | None = None
    pinned: bool = False
    url: str = Field("", max_length=2000, description="Nur bei Links, http oder https")
    icon: str = Field("", pattern=r"^([0-9a-f]{64})?$", description="Nur bei Links: Kennung aus POST /icons")
    icon_name: str = Field("", max_length=100, description="Name des Icons für den Export")
    calendar: int | None = Field(None, description="Nur bei Terminen: Kalender oder Terminliste")
    starts: str | None = Field(None, max_length=16, description="2027-01-31T18:30, ganztägig 2027-01-31")
    ends: str | None = Field(None, max_length=16)
    all_day: bool = False
    freq: Literal["", "tag", "woche", "monat", "jahr"] = Field("", description="Wiederholung")
    every: int = Field(1, ge=1, le=99, description="Jede so vielte Woche, jeder so vielte Monat …")
    until: date | None = Field(None, description="Letzter Tag der Wiederholung")
    place: str = Field("", max_length=300)
    shop: bool = Field(False, description="Nur bei Listen: Einkaufsliste. Fehlt die Angabe beim Ändern, bleibt es, wie es ist")


class NotePut(NoteIn):
    rev: int = Field(description="Stand, auf dem die Änderung beruht. Passt er nicht mehr, kommt 409 veraltet")


class Check(BaseModel):
    done: bool


class Pin(BaseModel):
    pinned: bool


class Listed(BaseModel):
    listed: bool


class Text(BaseModel):
    text: str = Field(max_length=200_000)


HIDDEN = ("user_id", "search", "uid", "gid", "gcal", "grev", "dates_at", "detag", "draw", "pos")


def shape(n, user, short=False):
    n = {k: v for k, v in n.items() if k not in HIDDEN}
    # Serie, deren Regel nur die Gegenseite kennt; einzeln geänderter Termin einer solchen Serie
    n["series"], n["single"] = n.pop("dates") is not None, n.pop("gmaster") is not None
    n["items"] = json.loads(n["items"])
    for k in ("pinned", "all_day", "listed", "shop"):
        n[k] = bool(n[k])
    if short:
        n["body"] = n["body"][:EXCERPT]
    days = archive_days(user["prefs"])
    n["delete_at"] = n["archived"] + days * 86400 if n["archived"] and days else None
    return n


def own_note(nid, user):
    n = db.one("SELECT * FROM notes WHERE id=? AND user_id=?", nid, user["id"])
    if not n:
        raise HTTPException(404, "notiz_fehlt")
    return n


def open_note(nid, user):
    n = own_note(nid, user)
    if n["archived"]:
        raise HTTPException(409, "im_archiv")
    return n


def values(body, user):
    if body.kind == "termin":
        body.category = None
    if body.category is not None:
        own_category(body.category, user, TOOL[body.kind])
    seen, items, shop = set(), [], body.shop and body.kind == "liste"
    for i in body.items:
        iid = i.id if i.id and i.id not in seen else secrets.token_hex(6)
        seen.add(iid)
        items.append({"id": iid, "text": i.text, "done": i.done})
        if body.kind == "todo":
            items[-1].update(due=i.due.isoformat() if i.due else None, star=i.star)
        elif shop:
            qty, text = (i.qty.strip(), i.text) if i.qty or i.area else abteilungen.split(i.text)
            items[-1].update(text=text, qty=qty, area=i.area if i.area in abteilungen.AREAS else abteilungen.guess(user["id"], text))
        elif i.qty:  # aus der Einkaufsliste wurde eine normale Liste
            items[-1]["text"] = f"{i.qty} {i.text}"
    url, icon, when = "", ("", ""), (None, None, None, 0, "", 1, None, "")
    if body.kind == "link":
        url = body.url.strip()
        if not URL.fullmatch(url):
            raise HTTPException(400, "link_ungueltig")
        if body.icon and symbole.exists(body.icon):
            icon = (body.icon, body.icon_name.strip())
    if body.kind == "termin":
        if body.calendar is None:
            raise HTTPException(404, "kalender_fehlt")
        kalender.writable(body.calendar, user)
        starts, ends = kalender.checked(body)
        when = (body.calendar, starts, ends, int(body.all_day), body.freq, body.every if body.freq else 1,
                body.until.isoformat() if body.freq and body.until else None, body.place.strip())
    return (body.category, body.kind, body.title.strip(), body.body, json.dumps(items, ensure_ascii=False),
            fold("\n".join([body.title, body.body, url, when[-1], *(i["text"] for i in items)])),
            body.due.isoformat() if body.due else None, int(body.pinned), url, *icon, *when, int(shop))


FIELDS = ("category", "kind", "title", "body", "items", "search", "due", "pinned", "url", "icon", "icon_name",
          "calendar", "starts", "ends", "all_day", "freq", "every", "until", "place", "shop")


@router.get("/notes", tags=["Notizen"])
def list_notes(q: str = "", archive: bool = False, kind: list[Kind] = Query([]),
               category: int | None = None, uncategorized: bool = False, due: bool = False,
               sort: Literal["eigene", "geaendert", "erstellt", "titel", "termin"] = "geaendert", user=User):
    """Alle Wörter der Suche müssen vorkommen: in Titel, Text, Listenpunkten oder im Namen der Kategorie.
    Der Text ist auf 400 Zeichen gekürzt, vollständig liefert ihn der Abruf der einzelnen Notiz."""
    where, args = ["n.user_id=?", "n.archived IS " + ("NOT NULL" if archive else "NULL")], [user["id"]]
    for word in fold(q).split():
        where.append("(instr(n.search,?) OR instr(COALESCE(c.key,''),?))")
        args += [word, word]
    if kind:
        where.append(f"n.kind IN ({','.join('?' * len(kind))})")
        args += kind
    if category is not None:
        where.append("n.category=?")
        args.append(category)
    if uncategorized:
        where.append("n.category IS NULL")
    if due:
        where.append("n.due IS NOT NULL")
    order = {"eigene": "n.pos", "geaendert": "n.updated DESC", "erstellt": "n.created DESC", "titel": "n.search",
             "termin": "n.due IS NULL, n.due"}[sort]
    order = "n.archived DESC" if archive else "n.pinned DESC, " + order
    return [shape(n, user, True) for n in db.all_(
        f"SELECT n.* FROM notes n LEFT JOIN categories c ON c.id=n.category WHERE {' AND '.join(where)} "
        f"ORDER BY {order}, n.id {'' if sort == 'eigene' else 'DESC'}", *args)]


def insert(body, user):
    now = int(time.time())
    names = (*FIELDS, "user_id", "created", "updated", "uid")
    nid = db.run(f"INSERT INTO notes({','.join(names)}) VALUES({','.join('?' * len(names))})",
                 *values(body, user), user["id"], now, now, secrets.token_hex(16)).lastrowid
    db.run("UPDATE notes SET pos=id WHERE id=?", nid)  # Neues steht in der eigenen Reihenfolge hinten
    return nid


@router.post("/notes", tags=["Notizen"])
def create_note(body: NoteIn, user=Writer):
    with db.transaction():
        nid = insert(body, user)
    return shape(own_note(nid, user), user)


@router.get("/notes/{nid}", tags=["Notizen"])
def get_note(nid: int, user=User):
    return shape(own_note(nid, user), user)


def google_limits(n, body, user):
    """Nur lesbare Kalender bleiben unverändert; Zeiten einer umfangreichen Serie ändert man auf der Gegenseite."""
    if n["calendar"]:
        kalender.writable(n["calendar"], user)
    if n["dates"] is not None or n["gmaster"]:
        if body.kind != "termin" or body.calendar != n["calendar"]:
            raise HTTPException(409, "google_serie")
        fixed = ("starts", "ends", "freq", "every") if n["dates"] is not None else ("freq", "every")
        for k in fixed:
            setattr(body, k, n[k])
        if n["dates"] is not None:
            body.all_day = bool(n["all_day"])
        body.until = None


@router.put("/notes/{nid}", tags=["Notizen"])
def change_note(nid: int, body: NotePut, user=Writer):
    with db.transaction():
        n = open_note(nid, user)
        if n["rev"] != body.rev:
            raise HTTPException(409, "veraltet")
        google_limits(n, body, user)
        if "shop" not in body.model_fields_set:  # Programme, die Einkaufslisten noch nicht kennen, sollen nichts davon verlieren
            body.shop = bool(n["shop"])
        before = {i["id"]: i for i in json.loads(n["items"])} if body.shop else {}
        for i in body.items:
            if i.id in before and not {"qty", "area"} & i.model_fields_set:
                i.qty, i.area = before[i.id].get("qty", ""), before[i.id].get("area", "")
        db.run(f"UPDATE notes SET {','.join(f + '=?' for f in FIELDS)},updated=?,rev=rev+1 WHERE id=?",
               *values(body, user), int(time.time()), nid)
    return shape(own_note(nid, user), user)


@router.patch("/notes/{nid}/pin", tags=["Notizen"])
def pin_note(nid: int, body: Pin, user=Writer):
    open_note(nid, user)
    db.run("UPDATE notes SET pinned=?,rev=rev+1 WHERE id=?", int(body.pinned), nid)
    return {"ok": True}


@router.patch("/notes/{nid}/listed", tags=["Kalender"])
def list_note(nid: int, body: Listed, user=Writer):
    """Zeigt einen Kalendereintrag auch unter Termine. Das gilt nur hier, deshalb geht es auch bei Kalendern nur zum Lesen."""
    if open_note(nid, user)["kind"] != "termin":
        raise HTTPException(400, "eingabe")
    db.run("UPDATE notes SET listed=? WHERE id=?", int(body.listed), nid)  # ohne rev: für die Gegenseite ändert sich nichts
    return {"ok": True}


@router.patch("/notes/{nid}/items/{iid}", tags=["Notizen"])
def check_item(nid: int, iid: str, body: Check, user=Writer):
    """Hakt einen Punkt ab, ohne die ganze Liste zu senden."""
    with db.transaction():
        n = open_note(nid, user)
        items = json.loads(n["items"])
        hit = next((i for i in items if i["id"] == iid), None)
        if not hit:
            raise HTTPException(404, "punkt_fehlt")
        if n["shop"] and body.done and not hit["done"]:
            abteilungen.learn(user["id"], hit, 1)
        hit["done"] = body.done
        db.run("UPDATE notes SET items=?,updated=?,rev=rev+1 WHERE id=?",
               json.dumps(items, ensure_ascii=False), int(time.time()), nid)
    return shape(own_note(nid, user), user, True)


@router.post("/render", tags=["Notizen"])
def render(body: Text, user=User):
    """Markdown zu HTML; HTML im Text wird nur als Text angezeigt."""
    return {"html": _md.render(body.text)}


# ---------------------------------------------------------------- Archiv
@router.delete("/notes/{nid}", tags=["Archiv"])
def archive_note(nid: int, user=Writer):
    """Löschen heißt zuerst: ins Archiv. Endgültig löscht nur DELETE /archive/…"""
    n = own_note(nid, user)
    if not n["archived"]:
        if n["calendar"]:
            kalender.writable(n["calendar"], user)
        db.run("UPDATE notes SET archived=?,pinned=0,rev=rev+1 WHERE id=?", int(time.time()), nid)
    return {"ok": True}


@router.post("/archive/{nid}/restore", tags=["Archiv"])
def restore_note(nid: int, user=Writer):
    n = own_note(nid, user)
    if n["kind"] == "termin" and n["calendar"] is None:  # sein Kalender wurde inzwischen gelöscht
        kalender.defaults(user["id"])
        free = [c for c in kalender.listing(user) if c["tool"] == "kalender" and not c["readonly"]]
        n["calendar"] = min(free, key=lambda c: c["google_id"] is not None)["id"]  # lieber ein eigener als einer bei Google
    if n["calendar"]:
        kalender.writable(n["calendar"], user)
    db.run("UPDATE notes SET archived=NULL,calendar=?,rev=rev+1 WHERE id=?", n["calendar"], nid)
    return {"ok": True}


@router.delete("/archive/{nid}", tags=["Archiv"])
def delete_note(nid: int, user=Writer):
    if not own_note(nid, user)["archived"]:
        raise HTTPException(409, "nicht_im_archiv")
    db.run("DELETE FROM notes WHERE id=?", nid)
    return {"ok": True}


@router.delete("/archive", tags=["Archiv"])
def empty_archive(user=Writer):
    return {"deleted": db.run("DELETE FROM notes WHERE user_id=? AND archived IS NOT NULL", user["id"]).rowcount}
