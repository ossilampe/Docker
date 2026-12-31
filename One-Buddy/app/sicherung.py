"""Sicherung der eigenen Einträge als eine JSON-Datei und das Einspielen davon.

Nicht enthalten: Passwörter, API-Tokens und der Google-Schlüssel. Einspielen ergänzt nur, was fehlt
(erkannt an uid), und ändert oder löscht nichts Vorhandenes.
"""
import json
import secrets
import time
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError

from . import VERSION, auth, db, kalender, notes, symbole

router = APIRouter(tags=["Sicherung"])
FORMAT, MAX_FILE = 1, 60_000_000
KINDS = {tool: kind for kind, tool in notes.TOOL.items()}
KEEP = ("uid", "kind", "title", "body", "due", "pinned", "url", "icon", "icon_name", "starts", "ends", "all_day", "freq", "every", "until", "place", "shop", "listed", "created", "updated", "archived")


@router.get("/backup")
def download(tool: Literal["links", "listen", "todo", "termine", "notizen", "kalender"] | None = None, user=Depends(auth.current)):
    """Alle eigenen Einträge mit Archiv, Kategorien und Kalendern oder nur die eines Tools."""
    cats = db.all_("SELECT id,tool,name,color FROM categories WHERE user_id=? ORDER BY pos,id", user["id"])
    cals = db.all_("SELECT id,tool,name,color,google_id,listed FROM calendars WHERE user_id=? ORDER BY pos,id", user["id"])
    if tool:
        cals = [c for c in cals if c["tool"] == tool]
    ids, names = {c["id"] for c in cals}, {c["id"]: c["name"] for c in cats}
    entries = []
    for n in db.all_("SELECT * FROM notes WHERE user_id=? ORDER BY pos,id", user["id"]):
        if tool and (n["kind"] != KINDS[tool] if tool in KINDS else n["calendar"] not in ids):
            continue
        entries.append({**{k: n[k] for k in KEEP}, "items": json.loads(n["items"]), "category": names.get(n["category"]),
                        "calendar": n["calendar"], "dates": json.loads(n["dates"]) if n["dates"] else None})
    text = json.dumps({"app": "notiz-copilot", "format": FORMAT, "version": VERSION, "created": int(time.time()), "tool": tool,
                       "categories": [{k: c[k] for k in ("tool", "name", "color")} for c in cats if tool in (None, c["tool"])],
                       "calendars": cals, "entries": entries, "icons": symbole.pack({e["icon"] for e in entries if e["icon"]})},
                      ensure_ascii=False, indent=1)
    name = f"notiz-copilot-{tool + '-' if tool else ''}{date.today()}.json"
    return Response(text, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}"'})


class Entry(notes.NoteIn):
    uid: str = Field(min_length=3, max_length=1100)
    category: str | None = None
    created: int = Field(ge=0, le=2**40)
    updated: int = Field(ge=0, le=2**40)
    archived: int | None = Field(None, ge=0, le=2**40)
    dates: list[str] | None = Field(None, max_length=5000)
    listed: bool = False


class SavedCalendar(kalender.NewCalendar):
    id: int
    google_id: str | None = None
    listed: bool = False


class SavedCategory(notes.Category):
    tool: notes.Tool | None = Field(None, description="Fehlt in Sicherungen vor 1.6.0, dort galten Kategorien gemeinsam")


class File(BaseModel):
    app: Literal["notiz-copilot"]
    format: Literal[1]
    categories: list[SavedCategory] = Field(max_length=4000)
    link_categories: list[notes.Category] = Field([], max_length=1000, description="Nur in Sicherungen aus 1.5")
    calendars: list[SavedCalendar] = Field(max_length=1000)
    icons: dict[str, str] = Field({}, max_length=20_000)
    entries: list[Entry] = Field(max_length=100_000)


@router.post("/backup")
async def upload(request: Request, user=kalender.Writer):
    """Spielt eine Sicherung ein (Datei als Anfrage-Inhalt). Alles oder nichts."""
    raw = bytearray()
    async for part in request.stream():
        raw += part
        if len(raw) > MAX_FILE:
            raise HTTPException(413, "zu_gross")
    try:
        found = await run_in_threadpool(File.model_validate_json, bytes(raw))
    except (ValidationError, ValueError):
        raise HTTPException(400, "sicherung_ungueltig") from None
    return await run_in_threadpool(restore, found, user)


def restore(found, user):
    uid, added, skipped = user["id"], 0, 0
    with db.transaction():
        try:
            symbole.unpack(found.icons)
        except HTTPException:
            raise HTTPException(400, "sicherung_ungueltig") from None
        cats = {(c["tool"], c["key"]): c["id"] for c in db.all_("SELECT id,tool,key FROM categories WHERE user_id=?", uid)}
        which = lambda e: (notes.TOOL.get(e.kind), notes.fold(e.category or ""))
        wanted = {which(e) for e in found.entries if e.category}
        # Aus älteren Sicherungen bekommt jedes Tool die gemeinsamen Kategorien, die es braucht
        saved = [("links", c) for c in found.link_categories]
        saved += [(tool, c) for c in found.categories for tool in ([c.tool] if c.tool else KINDS)]
        for tool, c in saved:
            key = (tool, notes.fold(c.name))
            if key in wanted and key not in cats:
                cats[key] = notes.add_category(uid, tool, c.name, c.color)
        own = db.all_("SELECT id,tool,name,google_id FROM calendars WHERE user_id=?", uid)
        # Termine eines verbundenen Google-Kalenders kommen von dort und werden nicht doppelt angelegt
        linked = {c["google_id"] for c in own if c["google_id"]}
        cals, live = {}, {c.id for c in found.calendars if c.google_id and c.google_id in linked}
        have = {r["uid"] for r in db.all_("SELECT uid FROM notes WHERE user_id=?", uid)}
        plan = {c.id: c for c in found.calendars}
        for e in found.entries:
            if e.uid in have or e.calendar in live:
                skipped += 1
                continue
            have.add(e.uid)
            cal = None
            if e.kind == "termin":
                saved = plan.get(e.calendar) or kalender.NewCalendar(name="Kalender")
                key = (saved.tool, saved.name)
                if key not in cals:
                    hit = next((c["id"] for c in own if (c["tool"], c["name"]) == key and not c["google_id"]), None)
                    cals[key] = hit or kalender.create(kalender.NewCalendar(tool=saved.tool, name=saved.name, color=saved.color), user)["id"]
                    if not hit and getattr(saved, "listed", False):
                        db.run("UPDATE calendars SET listed=1 WHERE id=?", cals[key])
                cal = cals[key]
            try:
                body = notes.NoteIn(**{**e.model_dump(include=set(notes.NoteIn.model_fields)), "calendar": cal,
                                       "category": cats.get(which(e)) if e.category else None})
                row = dict(zip(notes.FIELDS, notes.values(body, user), strict=True))
                for d in e.dates or ():
                    kalender.parse(d, e.all_day)
            except HTTPException:
                raise HTTPException(400, "sicherung_ungueltig") from None
            row.update(listed=int(e.listed), user_id=uid, uid=e.uid if len(e.uid) < 1100 else secrets.token_hex(16), created=e.created, updated=e.updated,
                       archived=e.archived, dates=json.dumps(e.dates) if e.dates is not None and e.kind == "termin" else None)
            nid = db.run(f"INSERT INTO notes({','.join(row)}) VALUES({','.join('?' * len(row))})", *row.values()).lastrowid
            db.run("UPDATE notes SET pos=id WHERE id=?", nid)
            added += 1
    return {"added": added, "skipped": skipped}
