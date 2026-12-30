"""Links ein- und auslesen als .yaml, im Aufbau der Lesezeichen von Homepage (gethomepage.dev).

Gelesen werden bookmarks.yaml und services.yaml. Übernommen werden nur Gruppe, Name, Adresse, Beschreibung und Icon.
Alles andere, auch Zugangsdaten der Widgets, wird weder gespeichert noch protokolliert.
"""
import time
from datetime import date
from urllib.parse import urlsplit

import yaml
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from . import auth, db, kalender, notes, symbole

router = APIRouter(prefix="/links", tags=["Links"])
MAX_LINKS = 5000
NONE = "Ohne Kategorie"
COLORS = ("#f28c1e", "#f2c200", "#4caf6e", "#1fa3a3", "#3b8eea", "#8b6be8", "#e0567a", "#9aa5b1")


def next_color(uid, tool):
    """Die erste Farbe, die in diesem Tool noch keine Kategorie hat, sonst reihum."""
    used = [c["color"].lower() for c in db.all_("SELECT color FROM categories WHERE user_id=? AND tool=?", uid, tool)]
    return next((c for c in COLORS if c not in used), COLORS[len(used) % len(COLORS)])


class Loader(yaml.BaseLoader):
    """Liest alles als Text. Verweise sind gesperrt, weil sich kleine Dateien damit riesig aufblähen lassen."""
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("Verweise sind nicht erlaubt")
        return super().compose_node(parent, index)


class Yaml(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=10, description="Inhalt der .yaml-Dateien")


class YamlImport(Yaml):
    icons: dict[str, str] = Field({}, max_length=2000, description="Dateiname eines Icons -> Kennung aus POST /icons")


def stem(name):
    """„/icons/Docmost.png“ -> „docmost“"""
    name = name.strip().rsplit("/", 1)[-1].lower()
    return name.rsplit(".", 1)[0] if name.endswith((".png", ".svg", ".webp", ".jpg", ".jpeg", ".gif", ".ico")) else name


def read(texts):
    """Liefert (Links, Anzahl ohne brauchbare Adresse)."""
    if sum(map(len, texts)) > 1_000_000:
        raise HTTPException(413, "zu_gross")
    out, bad = [], 0

    def entry(group, name, v):
        nonlocal bad
        url = str(v.get("href") or "").strip()
        if not notes.URL.fullmatch(url) or len(url) > 2000:
            bad += 1
            return
        text = lambda k: v[k].strip() if isinstance(v.get(k), str) else ""
        out.append({"group": group, "title": name.strip()[:300], "url": url, "body": text("description")[:5000], "icon": text("icon")[:500]})
        if len(out) > MAX_LINKS:
            raise HTTPException(413, "zu_gross")

    def walk(group, items, depth=0):
        if depth > 5 or not isinstance(items, list):
            return
        for name, v in ((k, v) for x in items if isinstance(x, dict) for k, v in x.items() if isinstance(k, str)):
            if isinstance(v, dict):
                entry(group, name, v)
            elif isinstance(v, list):
                maps = [x for x in v if isinstance(x, dict)]
                if any(isinstance(x.get(k), str) for x in maps for k in ("href", "abbr", "icon")):
                    entry(group, name, {k: y for x in maps for k, y in x.items()})
                else:
                    walk(f"{group} / {name}" if group else name, v, depth + 1)

    for text in texts:
        try:
            walk("", yaml.load(text, Loader))  # noqa: S506 - BaseLoader erzeugt nur Text, Listen und Zuordnungen
        except (yaml.YAMLError, RecursionError, ValueError):
            raise HTTPException(400, "yaml_ungueltig") from None
    if not out:
        raise HTTPException(400, "yaml_leer")
    for x in out:
        x["group"] = " ".join(x["group"].split())[:60].strip()
        if notes.fold(x["group"]) in ("", notes.fold(NONE)):
            x["group"] = None
    return out, bad


@router.post("/yaml/check")
def check(body: Yaml, user=Depends(auth.current)):
    """Zeigt vor dem Einlesen, was in den Dateien steckt, und welche Icon-Dateien sie nennen."""
    found, bad = read(body.texts)
    return {"links": len(found), "groups": len({x["group"] for x in found}), "bad": bad,
            "icons": sorted({stem(x["icon"]) for x in found if x["icon"]})}


@router.post("/yaml")
def load(body: YamlImport, user=kalender.Writer):
    """Ergänzt die Links. Was mit Name und Adresse schon in derselben Kategorie steht, bleibt unverändert."""
    found, bad = read(body.texts)
    uid, own = user["id"], {}
    for name, key in body.icons.items():
        if symbole.exists(key):
            own.setdefault(stem(name), (key, name.rsplit("/", 1)[-1][:100]))
    net, online = {}, True
    for x in found:  # zuerst die mitgegebene Datei, dann die Sammlung: nach dem Icon-Namen, sonst nach dem Titel
        name = stem(x["icon"])
        if name in own and name:
            continue
        short = name.split("-", 1)[1] if name.startswith(("mdi-", "si-", "sh-")) else name
        try:
            net[id(x)] = online and next((hit for w in (short, x["title"]) if w and (hit := symbole.exact(w))), None)
        except HTTPException:
            online = False
    loaded = symbole.load_many({n for n in net.values() if n})
    added = skipped = icons = 0
    with db.transaction():
        cats = {c["key"]: c["id"] for c in db.all_("SELECT id,key FROM categories WHERE user_id=? AND tool='links'", uid)}
        have = {(n["category"], n["url"], notes.fold(n["title"])) for n in db.all_(
            "SELECT category,url,title FROM notes WHERE user_id=? AND kind='link' AND archived IS NULL", uid)}
        for x in found:
            cat = None
            if x["group"]:
                key = notes.fold(x["group"])
                if key not in cats:
                    cats[key] = notes.add_category(uid, "links", x["group"], next_color(uid, "links"))
                cat = cats[key]
            same = (cat, x["url"], notes.fold(x["title"]))
            if same in have:
                skipped += 1
                continue
            have.add(same)
            icon, icon_name = own.get(stem(x["icon"])) or (loaded.get(net.get(id(x))) or "", f"{net.get(id(x))}.png")
            notes.insert(notes.NoteIn(kind="link", title=x["title"], url=x["url"], body=x["body"], category=cat,
                                      icon=icon, icon_name=icon_name if icon else ""), user)
            added, icons = added + 1, icons + bool(icon)
    return {"added": added, "skipped": skipped, "bad": bad, "icons": icons, "online": online}


@router.get("/yaml")
def save(user=Depends(auth.current)):
    """Alle Links als .yaml, lesbar für Homepage (bookmarks.yaml) und für den Import hier."""
    groups = {c["id"]: (c["name"], []) for c in db.all_(
        "SELECT id,name FROM categories WHERE user_id=? AND tool='links' ORDER BY pos,id", user["id"])}
    groups[None] = (NONE, [])
    for n in db.all_("SELECT * FROM notes WHERE user_id=? AND kind='link' AND archived IS NULL ORDER BY pos,id", user["id"]):
        entry = {"icon": n["icon_name"], "href": n["url"], "description": n["body"]}
        groups[n["category"]][1].append({n["title"] or urlsplit(n["url"]).netloc: [{k: v for k, v in entry.items() if v}]})
    text = yaml.safe_dump([{name: items} for name, items in groups.values() if items], allow_unicode=True, sort_keys=False, width=1000)
    return Response(f"---\n# Links aus One Copilot, {date.today()}\n{text}", media_type="application/yaml",
                    headers={"Content-Disposition": f'attachment; filename="links-{date.today()}.yaml"'})


class Placing(BaseModel):
    category: int | None = None
    ids: list[int] = Field(max_length=MAX_LINKS, description="Alle Links der Kategorie in der neuen Reihenfolge")


@router.put("/order")
def order(body: Placing, user=kalender.Writer):
    with db.transaction():
        if body.category is not None:
            notes.own_category(body.category, user, "links")
        rows = {n["id"]: n for n in db.all_("SELECT id,pos,category FROM notes WHERE user_id=? AND kind='link' AND archived IS NULL", user["id"])}
        ids = [i for i in dict.fromkeys(body.ids) if i in rows]
        for nid, pos in zip(ids, sorted(rows[i]["pos"] for i in ids), strict=True):
            db.run("UPDATE notes SET pos=? WHERE id=?", pos, nid)
            if rows[nid]["category"] != body.category:
                db.run("UPDATE notes SET category=?,updated=?,rev=rev+1 WHERE id=?", body.category, int(time.time()), nid)
    return {"ok": True}
