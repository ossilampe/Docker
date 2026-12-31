"""Eigene Kategorien der Links, Icons sowie Ein- und Auslesen als .yaml, ohne Zugriff auf das Netz."""
import base64
import json
import sqlite3
import sys
import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import db, main, symbole  # noqa: E402

PW, H = "geheim-123", {"x-notiz-copilot": "1"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
NAMES = {"docmost.png": [], "readeck.png": [], "proxmox.png": [], "home-assistant.png": ["hass"], "it-tools-light.png": [], "unifi.png": []}
BOOKMARKS = """---
# Kommentar
- Docker:
    - Docmost:
        - abbr: RE
          href: http://192.168.1.2:3007/ 
          icon: docmost.png
    -  Mein Zähler:
        - href: http://192.168.1.3
          icon: gasreader.png
          description: "Haus: Keller"
- Links:
    - Kaputt:
        - abbr:
          href: javascript:alert(1)
    - 123:
        - icon: https://irgendwo.example/x.png
          href: https://example.com/a?b=1&c=2
"""
SERVICES = """
- Smart Home:
    - Home Assistant:
        icon: home-assistant
        href: "http://192.168.1.4:8123"
        widget:
          type: homeassistant
          key: GANZ-GEHEIM
          fields: ["a", "b"]
          custom:
            - template: >
                {% if x %} y {% endif %}
    - Innen:
        - Router:
            href: https://192.168.1.1
            icon: mdi-unifi
"""


@pytest.fixture
def c(tmp_path, monkeypatch):
    def fetch(path, limit):
        c.asked.append(path)
        if c.down:
            raise symbole.HTTPException(502, "icon_netz")
        return {"tree.json": json.dumps({"png": list(NAMES)}).encode(), "metadata.json": json.dumps({k[:-4]: {"aliases": v} for k, v in NAMES.items()}).encode()}.get(
            path, PNG + path.encode())
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(symbole, "fetch", fetch)
    monkeypatch.setattr(symbole, "_index", {"names": {}, "time": 0, "tried": 0})
    with TestClient(main.app, headers=H) as c:
        c.asked, c.down = [], False
        c.post("/api/v1/setup", json={"name": "Anna", "password": PW})
        yield c


def links(c):
    cats = {x["id"]: x["name"] for x in c.get("/api/v1/overview").json()["categories"]}
    return [(cats.get(n["category"]), n["title"], n["url"], n["body"], n["icon_name"]) for n in c.get("/api/v1/notes?kind=link&sort=eigene").json()]


def test_separate_categories(c):
    make = lambda name, tool="notizen": c.post("/api/v1/categories", json={"name": name, "tool": tool})
    a, b = make("Haus").json()["id"], make("Haus", "links").json()["id"]
    assert make("haus", "links").status_code == 409 and make("x", "boese").status_code == 422
    new = lambda kind, cat: c.post("/api/v1/notes", json={"kind": kind, "title": "x", "url": "https://a.de", "category": cat}).status_code
    assert [new("link", a), new("link", b), new("notiz", b), new("notiz", a)] == [404, 200, 404, 200]
    o = c.get("/api/v1/overview").json()
    assert [(x["tool"], x["name"], x["count"]) for x in o["categories"]] == [("notizen", "Haus", 1), ("links", "Haus", 1)]
    new("link", None)
    assert c.put(f"/api/v1/categories/{b}", json={"name": "Haus", "color": "#112233"}).status_code == 200
    c.delete(f"/api/v1/categories/{b}")
    assert len(links(c)) == 2 and c.get(f"/api/v1/notes?category={a}").json()[0]["kind"] == "notiz"


def test_import_export(c):
    r = c.post("/api/v1/links/yaml/check", json={"texts": [BOOKMARKS, SERVICES]}).json()
    assert r == {"links": 5, "groups": 4, "bad": 1, "icons": ["docmost", "gasreader", "home-assistant", "mdi-unifi", "x"]} and links(c) == []
    key = c.post("/api/v1/icons", content=PNG).json()["icon"]
    body = {"texts": [BOOKMARKS, SERVICES], "icons": {"Gasreader.png": key, "fremd.png": "0" * 64}}
    assert c.post("/api/v1/links/yaml", json=body).json() == {"added": 5, "skipped": 0, "bad": 1, "icons": 4, "online": True}
    want = [("Docker", "Docmost", "http://192.168.1.2:3007/", "", "docmost.png"), ("Docker", "Mein Zähler", "http://192.168.1.3", "Haus: Keller", "Gasreader.png"),
            ("Links", "123", "https://example.com/a?b=1&c=2", "", ""), ("Smart Home", "Home Assistant", "http://192.168.1.4:8123", "", "home-assistant.png"),
            ("Smart Home / Innen", "Router", "https://192.168.1.1", "", "unifi.png")]
    assert links(c) == want
    assert c.post("/api/v1/links/yaml", json=body).json()["added"] == 0
    assert b"GANZ-GEHEIM" not in b"".join(p.read_bytes() for p in db.DATA.iterdir() if p.is_file())
    c.post("/api/v1/notes", json={"kind": "link", "url": "https://ohne.de/x"})
    r = c.get("/api/v1/links/yaml")
    assert "attachment" in r.headers["content-disposition"] and yaml.safe_load(r.text)[0]["Docker"][0] == {"Docmost": [{"icon": "docmost.png", "href": "http://192.168.1.2:3007/"}]}
    c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    with TestClient(main.app, headers=H) as b:
        b.post("/api/v1/login", json={"name": "Bert", "password": PW})
        assert b.post("/api/v1/links/yaml", json={"texts": [r.text]}).json()["added"] == 6
        assert [x[:4] for x in links(b)] == [x[:4] for x in want] + [(None, "ohne.de", "https://ohne.de/x", "")]
    assert all("192.168" not in x and "Mein" not in x for x in c.asked)  # Adressen und Namen gehen nie ins Netz


def test_import_offline(c):
    c.down = True
    r = c.post("/api/v1/links/yaml", json={"texts": [BOOKMARKS]}).json()
    assert r["added"] == 3 and r["icons"] == 0 and not r["online"]
    assert c.get("/api/v1/icons/search?q=docmost").json()["detail"] == "icon_netz"


def test_bad_yaml(c):
    bomb = "a: &a [x,x,x,x]\nb: &b [*a,*a,*a,*a]\n- c: [*b,*b]\n"
    for text, code in (("a: [", "yaml_ungueltig"), (bomb, "yaml_ungueltig"), ("- &x a\n- *x", "yaml_ungueltig"), ("[" * 5000, "yaml_ungueltig"), ("\x00", "yaml_ungueltig"),
                       ("!!python/object/apply:os.system ['echo x']", "yaml_leer"), ("", "yaml_leer"), ("nur text", "yaml_leer"), ("- a:\n    - b: c", "yaml_leer")):
        for path in ("yaml/check", "yaml"):
            r = c.post("/api/v1/links/" + path, json={"texts": [text]})
            assert r.status_code == 400 and r.json()["detail"] == code, text[:40]
    assert c.post("/api/v1/links/yaml/check", json={"texts": ["x" * 1_000_001]}).status_code == 413


def test_icons(c):
    assert c.get("/api/v1/icons/search?q=Redeck").json() == ["readeck"] and c.get("/api/v1/icons/search?q=hass").json()[0] == "home-assistant"
    assert c.get("/api/v1/icons/search?q=%20").json() == [] and c.get("/api/v1/icons/search?q=xyzxyz").json() == []
    r = c.post("/api/v1/icons/net/proxmox").json()
    img = c.get("/api/v1/icons/" + r["icon"])
    assert img.headers["content-type"] == "image/png" and "max-age" in img.headers["cache-control"] and "nosniff" in img.headers["x-content-type-options"]
    for name in ("gibtsnicht", "..%2F..%2Fx", "..", "a/b"):
        assert c.get("/api/v1/icons/net/" + name).status_code == 404
    for bad in (b"", b"<svg onload=alert(1)>", b"<html>", b"\x89PNG", PNG + b"x" * 1_000_000):
        assert c.post("/api/v1/icons", content=bad).status_code in (400, 413)
    n = c.post("/api/v1/notes", json={"kind": "link", "url": "https://a.de", **r}).json()
    assert n["icon"] == r["icon"] and c.post("/api/v1/notes", json={"kind": "link", "url": "https://a.de", "icon": "../x"}).status_code == 422
    loose = c.post("/api/v1/icons", content=PNG + b"lose").json()["icon"]
    db.run("UPDATE icons SET created=?", int(time.time()) - 90000)
    symbole.purge()
    assert symbole.exists(r["icon"]) and not symbole.exists(loose)
    with TestClient(main.app) as x:
        assert {x.get(p).status_code for p in ("/api/v1/icons/" + r["icon"], "/api/v1/icons/search?q=a", "/api/v1/links/yaml")} == {401}


def test_own_icons(c):
    """Mitgelieferte Icons: stehen vorn, gehen ohne Netz und werden beim Einlesen von selbst zugeordnet."""
    first = lambda q: c.get("/api/v1/icons/search", params={"q": q}).json()[0]
    for down in (False, True):
        c.down = down
        assert [first(q) for q in ("One Copilot", "one-copilot", "Notiz-Copilot", "STL Copilot", "Druckarchiv", "Copilot for Victron", "Kieser Copilot")] == [
            "one-copilot", "one-copilot", "one-copilot", "stl-copilot", "stl-copilot", "copilot-for-victron", "copilot-for-kieser"]
        for name in symbole.OWN:
            r = c.get("/api/v1/icons/net/" + name)
            assert r.status_code == 200 and r.content[:8] == PNG[:8] and symbole.exists(c.post("/api/v1/icons/net/" + name).json()["icon"])
    assert {p.stem for p in symbole.OWN_DIR.iterdir()} == set(symbole.OWN)
    text = "- Apps:\n    - STL-Copilot:\n        - href: http://192.168.1.5\n    - One Copilot:\n        - href: http://192.168.1.6\n"
    r = c.post("/api/v1/links/yaml", json={"texts": [text]}).json()
    assert (r["added"], r["icons"], r["online"]) == (2, 2, True)


def test_order(c):
    c.post("/api/v1/links/yaml", json={"texts": [BOOKMARKS]})
    a, b, x = c.get("/api/v1/notes?kind=link&sort=eigene").json()
    cat = a["category"]
    assert c.put("/api/v1/links/order", json={"category": cat, "ids": [b["id"], x["id"], a["id"], 999]}).status_code == 200
    got = c.get("/api/v1/notes?kind=link&sort=eigene").json()
    assert [n["id"] for n in got] == [b["id"], x["id"], a["id"]] and {n["category"] for n in got} == {cat}
    c.post("/api/v1/notes", json={"kind": "link", "url": "https://neu.de"})
    assert c.get("/api/v1/notes?kind=link&sort=eigene").json()[-1]["url"] == "https://neu.de"
    other = c.post("/api/v1/categories", json={"name": "Allgemein"}).json()["id"]
    assert c.put("/api/v1/links/order", json={"category": other, "ids": [a["id"]]}).status_code == 404


def test_backup_with_icons(c):
    c.post("/api/v1/categories", json={"name": "Docker"})
    c.post("/api/v1/links/yaml", json={"texts": [BOOKMARKS, SERVICES]})
    saved, want = c.get("/api/v1/backup").json(), links(c)
    c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    db.run("DELETE FROM notes")
    db.run("DELETE FROM icons")
    with TestClient(main.app, headers=H) as b:
        b.post("/api/v1/login", json={"name": "Bert", "password": PW})
        assert b.post("/api/v1/backup", content=json.dumps({**saved, "icons": {"x": "PHN2Zz4="}})).status_code == 400
        assert b.post("/api/v1/backup", content=json.dumps(saved)).json()["added"] == 5
        assert links(b) == want and all(symbole.exists(n["icon"]) for n in b.get("/api/v1/notes?kind=link").json() if n["icon"])
    # Sicherung aus 0.4.0: gemeinsame Kategorien, keine Icons
    old = {k: v for k, v in saved.items() if k != "icons"}
    old["categories"] = [{k: v for k, v in x.items() if k != "tool"} for x in saved["categories"] if x["tool"] == "links"]
    assert c.post("/api/v1/backup", content=json.dumps(old)).json()["added"] == 5 and [x[0] for x in links(c)] == [x[0] for x in want]


def test_migration(tmp_path, monkeypatch):
    """Alte Datenbank: Links bekommen eigene Kategorien, sonst ändert sich nichts."""
    f = sqlite3.connect(tmp_path / "notiz-copilot.db")
    f.executescript(db.SCHEMA)
    f.executescript("""INSERT INTO users(name,pw,role,created) VALUES('A','x','admin',1);
      INSERT INTO categories(user_id,name,key,color,pos) VALUES(1,'Haus','haus','#111111',1),(1,'Leer','leer','#222222',2);
      INSERT INTO notes(user_id,category,kind,title,body,items,search,created,updated) VALUES(1,1,'notiz','N','','[]','',1,1),(1,1,'link','L','','[]','',1,1),(1,NULL,'link','O','','[]','',1,1)""")
    f.executemany("INSERT INTO notes(user_id,category,kind,title,body,items,search,created,updated,archived) VALUES(1,1,?,?,'','[]','',1,1,?)",
                  [("liste", "Li", None), ("todo", "T", 5), ("termin", "Te", None)])
    f.commit()
    f.close()
    monkeypatch.setattr(db, "DATA", tmp_path)
    for _ in range(2):
        db.init()
        cats = {c["id"]: (c["tool"], c["name"], c["color"]) for c in db.all_("SELECT * FROM categories")}
        assert sorted(cats.values()) == [("links", "Haus", "#111111"), ("notizen", "Haus", "#111111"), ("notizen", "Leer", "#222222"),
                                        ("todo", "Haus", "#111111")]
        assert [cats.get(n["category"], (None,))[0] for n in db.all_("SELECT category FROM notes ORDER BY id")] == ["notizen", "links", None, "todo", "todo", None]
    assert db.one("PRAGMA foreign_keys")["foreign_keys"] == 1
    db.run("DELETE FROM categories WHERE tool='notizen'")
    assert db.one("SELECT COUNT(*) AS n FROM notes WHERE category IS NULL")["n"] == 3
