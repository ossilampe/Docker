"""Notizen ein- und auslesen als .yaml.

- Kategorie:
  - title: Einkaufszettel
    text: |-
      Mehrzeiliger Text, Markdown ist möglich
    pinned: true
    created: 2027-01-31T18:30:00Z
    updated: 2027-01-31T18:30:00Z

Nötig ist nur title oder text. Einträge ohne Kategorie dürfen auch direkt in der obersten Liste stehen.
"""
import time
from datetime import date, datetime, timezone

import yaml
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from . import auth, db, kalender, notes
from .links import NONE, Loader, next_color

router = APIRouter(prefix="/notes/yaml", tags=["Notizen"])
MAX_NOTES, MAX_CHARS, MAX_BODY = 5000, 5_000_000, 200_000


class Dumper(yaml.SafeDumper):
    pass


def text_node(d, s):
    """Mehrzeilige Texte bleiben lesbar statt in einer langen Zeile zu stehen. Seltene Zeilenzeichen überstehen nur Anführungszeichen."""
    odd = any(x in s for x in "\x85\u2028\u2029")
    return d.represent_scalar("tag:yaml.org,2002:str", s, style='"' if odd else "|" if "\n" in s else None)


Dumper.add_representer(str, text_node)


class Yaml(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=10, description="Inhalt der .yaml-Dateien")


def stamp(text, latest):
    """Zeitpunkt als Sekunden, ohne Zeitzone gilt UTC. Unlesbares und Künftiges zählt nicht."""
    try:
        t = datetime.fromisoformat(text)
        t = int((t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp())
    except (ValueError, TypeError, OverflowError, OSError):
        return None
    return t if 0 <= t <= latest else None


def read(texts):
    """Liefert (Notizen, Anzahl unbrauchbarer Einträge)."""
    if sum(map(len, texts)) > MAX_CHARS:
        raise HTTPException(413, "zu_gross")
    out, bad, now = [], 0, int(time.time())

    def walk(group, items, depth=0):
        nonlocal bad
        for x in items:
            if not isinstance(x, dict):
                bad += 1
            elif any(isinstance(x.get(k), str) for k in ("title", "text")):
                text = lambda k: x[k] if isinstance(x.get(k), str) else ""
                title, body = " ".join(text("title").split()), text("text").replace("\r\n", "\n").replace("\r", "\n")
                if len(body) > MAX_BODY or not (title or body.strip()):
                    bad += 1
                    continue
                out.append({"group": group, "title": title[:300], "body": body, "pinned": text("pinned").lower() in ("true", "yes", "on"),
                            "created": stamp(text("created"), now), "updated": stamp(text("updated"), now)})
                if len(out) > MAX_NOTES:
                    raise HTTPException(413, "zu_gross")
            else:
                for name, inner in x.items():
                    if isinstance(name, str) and isinstance(inner, list) and depth < 5:
                        walk(f"{group} / {name}" if group else name, inner, depth + 1)
                    else:
                        bad += 1

    for text in texts:
        try:
            data = yaml.load(text, Loader)  # noqa: S506 - BaseLoader erzeugt nur Text, Listen und Zuordnungen
        except (yaml.YAMLError, RecursionError, ValueError, TypeError):
            raise HTTPException(400, "yaml_ungueltig") from None
        walk("", data if isinstance(data, list) else [data] if isinstance(data, dict) else [])
    if not out:
        raise HTTPException(400, "yaml_ohne_notizen")
    for x in out:
        x["group"] = " ".join(x["group"].split())[:60].strip()
        if notes.fold(x["group"]) in ("", notes.fold(NONE)):
            x["group"] = None
    return out, bad


@router.post("/check")
def check(body: Yaml, user=Depends(auth.current)):
    """Zeigt vor dem Einlesen, was in den Dateien steckt."""
    found, bad = read(body.texts)
    return {"notes": len(found), "groups": len({x["group"] for x in found if x["group"]}), "bad": bad}


@router.post("")
def load(body: Yaml, user=kalender.Writer):
    """Ergänzt die Notizen. Was mit Titel und Text schon in derselben Kategorie steht, bleibt unverändert."""
    found, bad = read(body.texts)
    uid, now, added, skipped = user["id"], int(time.time()), 0, 0
    with db.transaction():
        cats = {c["key"]: c["id"] for c in db.all_("SELECT id,key FROM categories WHERE user_id=? AND tool='notizen'", uid)}
        have = {(n["category"], n["title"], n["body"].strip()) for n in db.all_(
            "SELECT category,title,body FROM notes WHERE user_id=? AND kind='notiz' AND archived IS NULL", uid)}
        for x in found:
            cat = None
            if x["group"]:
                key = notes.fold(x["group"])
                if key not in cats:
                    cats[key] = notes.add_category(uid, "notizen", x["group"], next_color(uid, "notizen"))
                cat = cats[key]
            same = (cat, x["title"], x["body"].strip())
            if same in have:
                skipped += 1
                continue
            have.add(same)
            nid = notes.insert(notes.NoteIn(title=x["title"], body=x["body"], pinned=x["pinned"], category=cat), user)
            created = x["created"] or x["updated"] or now
            db.run("UPDATE notes SET created=?,updated=? WHERE id=?", created, max(x["updated"] or 0, created), nid)
            added += 1
    return {"added": added, "skipped": skipped, "bad": bad}


def dump(rows):
    """rows: (Kategorie oder None, Titel, Text, angeheftet, erstellt, geändert)"""
    groups = {}
    when = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for group, title, body, pinned, created, updated in rows:
        groups.setdefault(group or NONE, []).append(
            {"title": title, "text": body, **({"pinned": True} if pinned else {}), "created": when(created), "updated": when(updated)})
    text = yaml.dump([{name: items} for name, items in groups.items()], Dumper=Dumper, allow_unicode=True, sort_keys=False, width=1000)
    return f"---\n# Notizen aus One Copilot, {date.today()}\n{text}"


@router.get("")
def save(user=Depends(auth.current)):
    """Alle Notizen ohne Archiv als .yaml, passend zum Import hier."""
    rows = db.all_("SELECT c.name,n.title,n.body,n.pinned,n.created,n.updated FROM notes n LEFT JOIN categories c ON c.id=n.category "
                   "WHERE n.user_id=? AND n.kind='notiz' AND n.archived IS NULL ORDER BY c.pos IS NULL,c.pos,c.id,n.created,n.id", user["id"])
    return Response(dump(r.values() for r in rows), media_type="application/yaml",
                    headers={"Content-Disposition": f'attachment; filename="notizen-{date.today()}.yaml"'})
