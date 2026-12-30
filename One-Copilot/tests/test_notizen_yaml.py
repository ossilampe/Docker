"""Notizen als .yaml und getrennte Kategorien je Tool."""
import json
import random

import pytest
from fastapi.testclient import TestClient

from app import db, main, notizen_yaml
from test_app import PW, H, c, new  # noqa: F401

FILE = """
- Haus:
  - title: Maße
    text: |-
      Breite: 180 cm
        - eingerückt # kein Kommentar
    pinned: true
    created: 2024-05-23T10:00:00Z
    updated: 2025-01-01 12:00:00+01:00
  - title: Nur Titel
- ohne kategorie:
  - text: "nur Text\\r\\nzweite Zeile"
    created: 9999-01-01
- title: Ganz oben
  created: Unsinn
- Haus: {a: b}
- 5
- title: ""
"""


def load(c, *texts, path=""):
    return c.post("/api/v1/notes/yaml" + path, json={"texts": list(texts)})


def got(c):
    names = {x["id"]: (x["tool"], x["name"]) for x in c.get("/api/v1/overview").json()["categories"]}
    return sorted((names.get(n["category"]) or ("", ""), n["title"], c.get(f"/api/v1/notes/{n['id']}").json()["body"], n["pinned"], n["created"], n["updated"])
                  for n in c.get("/api/v1/notes?kind=notiz").json())


def test_import(c):
    c.post("/api/v1/categories", json={"name": "HAUS", "tool": "listen"})
    assert load(c, FILE, path="/check").json() == {"notes": 4, "groups": 1, "bad": 3}
    assert c.get("/api/v1/notes").json() == []
    assert load(c, FILE).json() == {"added": 4, "skipped": 0, "bad": 3}
    rows = {r[1]: r for r in got(c)}
    assert rows["Maße"] == (("notizen", "Haus"), "Maße", "Breite: 180 cm\n  - eingerückt # kein Kommentar", True, 1716458400, 1735729200)
    assert rows[""][0] == ("", "") and rows[""][2] == "nur Text\nzweite Zeile" and rows[""][4] > 1.7e9
    assert load(c, FILE).json() == {"added": 0, "skipped": 4, "bad": 3} and len(got(c)) == 4
    assert len(c.get("/api/v1/notes?q=eingerückt").json()) == 1  # Suche kennt den Text


@pytest.mark.parametrize("text, code, err", [
    ("a: [", 400, "yaml_ungueltig"), ("", 400, "yaml_ohne_notizen"), ("- a: 1", 400, "yaml_ohne_notizen"),
    ("- &x {title: a}\n- *x", 400, "yaml_ungueltig"), ("- title: !!python/object/apply:os.system [x]", 400, "yaml_ohne_notizen"),
    ("[" * 5000, 400, "yaml_ungueltig"), ("x" * 5_000_001, 413, "zu_gross"), ("- {title: a}\n" * 5001, 413, "zu_gross")])
def test_bad_files(c, text, code, err):
    r = load(c, text)
    assert (r.status_code, r.json()["detail"]) == (code, err) and got(c) == []


def test_round_trip(c):
    rnd, odd = random.Random(1), " \n\t-#:|>'\"&*!%@`[]{},?äß😀\\0~=\u2028\x85\xa0"
    bodies = ["\n\nvorne leer", "hinten leer\n\n", "  eingerückt\nweiter", "\ttab\n- a", "---\n...\n", "# a: b", "yes", "null", "2024-01-01", ": x",
              *("".join(rnd.choice(odd) for _ in range(rnd.randint(1, 40))) for _ in range(300))]
    cat = c.post("/api/v1/categories", json={"name": "yes: #1"}).json()["id"]
    for i, b in enumerate(bodies):
        if b.strip():
            new(c, title=f"T{i}: #x", body=b, category=cat if i % 2 else None, pinned=i % 3 == 0)
    new(c, title="Archiv")
    c.delete(f"/api/v1/notes/{c.get('/api/v1/notes?q=Archiv').json()[0]['id']}")
    want, r = got(c), c.get("/api/v1/notes/yaml")
    assert "notizen-" in r.headers["content-disposition"] and "title: Archiv" not in r.text and "text: |" in r.text
    assert load(c, r.text).json()["added"] == 0
    c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    with TestClient(main.app, headers=H) as b:
        b.post("/api/v1/login", json={"name": "Bert", "password": PW})
        assert b.get("/api/v1/notes/yaml").text.count("title:") == 0
        assert load(b, r.text).json() == {"added": len(want), "skipped": 0, "bad": 0}
        assert got(b) == want


def test_read_only_token(c):
    tok = c.post("/api/v1/tokens", json={"name": "x", "scope": "lesen"}).json()["token"]
    c.cookies.clear()
    c.headers["authorization"] = "Bearer " + tok
    assert c.get("/api/v1/notes/yaml").status_code == 200 and load(c, FILE).status_code == 403
    del c.headers["authorization"]
    assert c.get("/api/v1/notes/yaml").status_code == load(c, FILE).status_code == load(c, FILE, path="/check").status_code == 401


def test_each_tool_has_its_own(c):
    make = lambda tool: c.post("/api/v1/categories", json={"name": "Haus", "tool": tool})
    ids = {t: make(t).json()["id"] for t in ("links", "listen", "todo", "notizen")}
    assert len(set(ids.values())) == 4 and make("todo").status_code == 409 and make("termine").status_code == 422
    kinds = {"links": "link", "listen": "liste", "todo": "todo", "notizen": "notiz"}
    for tool, kind in kinds.items():
        for other, cid in ids.items():
            r = c.post("/api/v1/notes", json={"kind": kind, "title": "x", "url": "https://a.de", "category": cid})
            assert r.status_code == (200 if tool == other else 404)
    assert [(x["tool"], x["count"]) for x in c.get("/api/v1/overview").json()["categories"]] == [(t, 1) for t in ids]
    saved = c.get("/api/v1/backup").json()
    assert [x["tool"] for x in saved["categories"]] == list(ids)
    assert [x["tool"] for x in c.get("/api/v1/backup?tool=listen").json()["categories"]] == ["listen"]
    c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    # neue Sicherung, 1.5 (Links getrennt) und 0.4.0 (alles gemeinsam)
    plain = [{"name": "Haus", "color": "#112233"}]
    for n, form in enumerate((saved, {**saved, "categories": plain, "link_categories": plain}, {**saved, "categories": plain})):
        c.post("/api/v1/users", json={"name": f"B{n}", "password": PW})
        with TestClient(main.app, headers=H) as b:
            b.post("/api/v1/login", json={"name": f"B{n}", "password": PW})
            assert b.post("/api/v1/backup", content=json.dumps(form)).json()["added"] == 4
            assert sorted((x["tool"], x["count"]) for x in b.get("/api/v1/overview").json()["categories"]) == sorted((t, 1) for t in ids)


def test_unreadable_times():
    for x in ("", "x", "1900-01-01", "99999-01-01", None):
        assert notizen_yaml.stamp(x, 2_000_000_000) is None
    assert notizen_yaml.stamp("2024-05-23", 2_000_000_000) == 1716422400 and db.DATA


def test_migration_from_1_5(c):
    """Gemeinsame Kategorien aus 1.5 gehen an jedes Tool, das sie benutzt, auch wenn der Eintrag im Archiv liegt."""
    user, make = c.get("/api/v1/me").json()["id"], lambda n: db.run(
        "INSERT INTO categories(user_id,tool,name,key,color,pos) VALUES(?,'',?,?,'#111111',1)", c.get("/api/v1/me").json()["id"], n, n.lower()).lastrowid
    haus, leer = make("Haus"), make("Leer")
    ids = {k: new(c, kind=k, title=k)["id"] for k in ("notiz", "liste", "todo")}
    db.run("UPDATE notes SET category=?", haus)
    c.delete(f"/api/v1/notes/{ids['liste']}")
    db.run("PRAGMA user_version=3")
    for _ in range(2):
        db.init()
        cats = {x["id"]: (x["tool"], x["name"]) for x in db.all_("SELECT * FROM categories WHERE user_id=?", user)}
        assert sorted(cats.values()) == [("listen", "Haus"), ("notizen", "Haus"), ("notizen", "Leer"), ("todo", "Haus")] and not {haus, leer} & set(cats)
        assert {k: cats[db.one("SELECT category FROM notes WHERE id=?", i)["category"]][0] for k, i in ids.items()} == {"notiz": "notizen", "liste": "listen", "todo": "todo"}
