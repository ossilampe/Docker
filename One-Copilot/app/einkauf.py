"""Einkaufslisten: einzelne Artikel ändern, ohne die ganze Liste zu senden. So stören sich zwei Geräte nicht."""
import json
import secrets
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import abteilungen, db, notes

router = APIRouter(tags=["Einkaufsliste"])
MAX_ITEMS = 1000


class Add(BaseModel):
    text: str = Field(min_length=1, max_length=2000, description="„2 l Milch, Brot“ ergibt zwei Artikel")


class Article(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    qty: str = Field("", max_length=40)
    area: str = Field("", max_length=20, description="Abteilung, leer: vorschlagen")


def change(nid, user, work):
    """work(items) ändert die Liste und gibt die neue Fassung zurück."""
    with db.transaction():
        n = notes.open_note(nid, user)
        if not n["shop"]:
            raise HTTPException(400, "eingabe")
        items = work(json.loads(n["items"]))
        if len(items) > MAX_ITEMS:
            raise HTTPException(400, "zu_gross")
        search = notes.fold("\n".join([n["title"], n["body"], *(i["text"] for i in items)]))
        db.run("UPDATE notes SET items=?,search=?,updated=?,rev=rev+1 WHERE id=?",
               json.dumps(items, ensure_ascii=False), search, int(time.time()), nid)
    return notes.shape(notes.own_note(nid, user), user)


def find(items, iid):
    hit = next((i for i in items if i["id"] == iid), None)
    if not hit:
        raise HTTPException(404, "punkt_fehlt")
    return hit


@router.get("/shopping/known")
def known(user=notes.User):
    """Schon gekaufte Artikel als Vorschläge, häufige zuerst."""
    return [r["name"] for r in db.all_("SELECT name FROM shop_known WHERE user_id=? AND used>0 ORDER BY used DESC,name LIMIT 300", user["id"])]


@router.post("/notes/{nid}/items")
def add(nid: int, body: Add, user=notes.Writer):
    """Was schon auf der Liste steht, kommt nicht doppelt dazu, sondern wird wieder offen."""
    def work(items):
        for piece in abteilungen.pieces(body.text):
            qty, text = abteilungen.split(piece)
            hit = next((i for i in items if notes.fold(i["text"]) == notes.fold(text)), None)
            if hit:
                hit.update(done=False, qty=qty or ("" if hit["done"] else hit["qty"]))
            else:
                items.append({"id": secrets.token_hex(6), "text": text, "done": False, "qty": qty, "area": abteilungen.guess(user["id"], text)})
        return items
    return change(nid, user, work)


@router.put("/notes/{nid}/items/{iid}")
def edit(nid: int, iid: str, body: Article, user=notes.Writer):
    if not body.text.strip() or body.area not in ("", *abteilungen.AREAS):
        raise HTTPException(400, "eingabe")

    def work(items):
        text = body.text.strip()
        hit = find(items, iid)
        hit.update(text=text, qty=body.qty.strip(), area=body.area or abteilungen.guess(user["id"], text))
        if body.area:
            abteilungen.learn(user["id"], hit)
        return items
    return change(nid, user, work)


@router.delete("/notes/{nid}/items/{iid}")
def remove(nid: int, iid: str, user=notes.Writer):
    def work(items):
        items.remove(find(items, iid))
        return items
    return change(nid, user, work)


@router.post("/notes/{nid}/bought")
def bought(nid: int, user=notes.Writer):
    """Einkauf abschließen: Alles Abgehakte verschwindet von der Liste."""
    return change(nid, user, lambda items: [i for i in items if not i["done"]])
