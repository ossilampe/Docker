import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import auth, db, main, notes, verwaltung  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

H = {"x-notiz-copilot": "1"}
PW = "nur-ein-testwert"


@pytest.fixture
def c(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    auth._fails.clear()
    with TestClient(main.app, headers=H) as client:
        assert client.post("/api/v1/setup", json={"name": "Anna", "password": PW}).status_code == 200
        yield client


def new(c, **kw):
    r = c.post("/api/v1/notes", json=kw)
    assert r.status_code == 200, r.text
    return r.json()


def titles(c, **params):
    return [n["title"] for n in c.get("/api/v1/notes", params=params).json()]


def test_login_required(c):
    assert c.post("/api/v1/setup", json={"name": "B", "password": PW}).status_code == 403
    c.cookies.clear()
    for path in ("notes", "overview", "me", "users"):
        assert c.get("/api/v1/" + path).status_code == 401


def test_foreign_page_cannot_write(c):
    assert c.post("/api/v1/notes", json={}, headers={"x-notiz-copilot": "0"}).status_code == 403


def test_search(c):
    garten = c.post("/api/v1/categories", json={"name": "Garten"}).json()["id"]
    new(c, title="Übertopf kaufen", body="im Baumarkt")
    new(c, title="Einkauf", kind="liste", items=[{"text": "Milch"}, {"text": "BRÖTCHEN"}])
    new(c, title="Hecke", category=garten)
    assert titles(c, q="übertopf BAU") == ["Übertopf kaufen"]
    assert titles(c, q="brötchen") == ["Einkauf"]
    assert titles(c, q="garten") == ["Hecke"]
    assert titles(c, q="100%") == []
    assert titles(c, kind="liste") == ["Einkauf"]


def test_category(c):
    a = c.post("/api/v1/categories", json={"name": "Haus"}).json()["id"]
    b = c.post("/api/v1/categories", json={"name": "Arbeit"}).json()["id"]
    assert c.post("/api/v1/categories", json={"name": "haus"}).status_code == 409
    c.put("/api/v1/categories/order", json={"ids": [b, a]})
    n = new(c, title="x", category=a)
    o = c.get("/api/v1/overview").json()
    assert [(x["name"], x["count"]) for x in o["categories"]] == [("Arbeit", 0), ("Haus", 1)]
    c.delete(f"/api/v1/categories/{a}")
    assert c.get(f"/api/v1/notes/{n['id']}").json()["category"] is None


def test_archive_first_then_delete(c):
    n = new(c, title="weg", pinned=True)
    url = f"/api/v1/archive/{n['id']}"
    assert c.delete(url).status_code == 409  # nie direkt endgültig
    c.delete(f"/api/v1/notes/{n['id']}")
    assert titles(c) == [] and titles(c, archive=True) == ["weg"]
    old = c.get(f"/api/v1/notes/{n['id']}").json()
    assert old["delete_at"] == old["archived"] + 30 * 86400
    assert c.put(f"/api/v1/notes/{n['id']}", json={"title": "y", "rev": old["rev"]}).status_code == 409
    c.post(url + "/restore")
    assert titles(c) == ["weg"]
    c.delete(f"/api/v1/notes/{n['id']}")
    assert c.delete(url).status_code == 200
    assert c.get(f"/api/v1/notes/{n['id']}").status_code == 404


def test_empty_archive_keeps_the_rest(c):
    new(c, title="bleibt")
    c.delete(f"/api/v1/notes/{new(c, title='weg')['id']}")
    assert c.delete("/api/v1/archive").json() == {"deleted": 1}
    assert titles(c) == ["bleibt"]


def test_purge_after_days(c):
    new(c, title="bleibt")
    c.delete(f"/api/v1/notes/{new(c, title='alt')['id']}")
    now = int(time.time())
    assert notes.purge(now + 29 * 86400) == 0
    c.patch("/api/v1/me/prefs", json={"archiveDays": 0})
    assert notes.purge(now + 9999 * 86400) == 0
    assert c.patch("/api/v1/me/prefs", json={"archiveDays": 1}).status_code == 400
    c.patch("/api/v1/me/prefs", json={"archiveDays": 7})
    assert notes.purge(now + 8 * 86400) == 1
    assert titles(c) == ["bleibt"]


def test_two_devices(c):
    n = new(c, title="a", kind="liste", items=[{"text": "eins"}])
    r = c.patch(f"/api/v1/notes/{n['id']}/items/{n['items'][0]['id']}", json={"done": True}).json()
    assert r["items"][0]["done"] and r["rev"] == n["rev"] + 1
    assert c.put(f"/api/v1/notes/{n['id']}", json={"title": "b", "rev": n["rev"]}).status_code == 409
    assert c.put(f"/api/v1/notes/{n['id']}", json={"title": "b", "rev": r["rev"]}).json()["title"] == "b"


def test_users_are_separate(c):
    n = new(c, title="geheim")
    cat = c.post("/api/v1/categories", json={"name": "Privat"}).json()["id"]
    c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    with TestClient(main.app, headers=H) as b:
        b.post("/api/v1/login", json={"name": "Bert", "password": PW})
        assert titles(b) == []
        for m, url in (("GET", f"notes/{n['id']}"), ("DELETE", f"notes/{n['id']}"), ("DELETE", f"archive/{n['id']}"),
                       ("POST", f"archive/{n['id']}/restore"), ("DELETE", f"categories/{cat}")):
            assert b.request(m, "/api/v1/" + url).status_code == 404
        assert b.post("/api/v1/notes", json={"title": "x", "category": cat}).status_code == 404
        assert b.get("/api/v1/users").status_code == 403


def test_token(c):
    ro = c.post("/api/v1/tokens", json={"name": "Handy", "scope": "lesen"}).json()["token"]
    app = c.post("/api/v1/app-login", json={"name": "Anna", "password": PW}).json()["token"]
    c.cookies.clear()
    assert c.get("/api/v1/notes", headers={"authorization": "Bearer " + ro}).status_code == 200
    assert c.post("/api/v1/notes", json={}, headers={"authorization": "Bearer " + ro}).status_code == 403
    assert c.patch("/api/v1/me/prefs", json={}, headers={"authorization": "Bearer " + ro}).status_code == 403
    assert c.post("/api/v1/notes", json={}, headers={"authorization": "Bearer " + app}).status_code == 200


def test_render_is_safe(c):
    html = c.post("/api/v1/render", json={"text": "**a** <script>x</script> [l](https://a.de) [j](javascript:1)"}).json()["html"]
    assert "<strong>a</strong>" in html and "<script" not in html and 'href="javascript' not in html
    assert 'rel="noopener noreferrer"' in html


def test_console(c, capsys):
    verwaltung.main(["passwort", "Anna"])
    once = capsys.readouterr().out.split("Einmal-Passwort:")[1].split()[0]
    assert c.get("/api/v1/me").status_code == 401
    c.post("/api/v1/login", json={"name": "Anna", "password": once})
    assert c.get("/api/v1/notes").status_code == 403
    assert c.post("/api/v1/me/password", json={"new": PW + "2"}).status_code == 200
    assert c.get("/api/v1/notes").status_code == 200


def test_static(c):
    assert "One Copilot" in c.get("/").text
    assert c.get("/..%2f..%2frequirements.txt").status_code == 404


def cals(c, tool):
    return [x["id"] for x in c.get("/api/v1/calendars").json() if x["tool"] == tool]


def event(c, starts, ends=None, **kw):
    return new(c, kind="termin", title="T", starts=starts, ends=ends, calendar=kw.pop("calendar", None) or cals(c, "kalender")[0], **kw)


def when(c, start, end, **kw):
    r = c.get("/api/v1/events", params={"start": start, "end": end, **kw})
    assert r.status_code == 200, r.text
    return [(e["at"], e["till"]) for e in r.json()]


def test_links(c):
    n = new(c, kind="link", title="NAS", url=" https://nas.example/a?b=1#c ")
    assert n["url"] == "https://nas.example/a?b=1#c" and titles(c, q="nas.example") == ["NAS"]
    for bad in ("", "nas", "javascript:alert(1)", "https://", "ftp://a.de", "https://a.de/x y", 'https://a.de/"onclick', "data:text/html,x"):
        assert c.post("/api/v1/notes", json={"kind": "link", "url": bad}).json()["detail"] == "link_ungueltig", bad
    assert new(c, kind="notiz", url="javascript:x")["url"] == ""


def test_todo_items(c):
    new(c, kind="todo", title="A", items=[{"text": "später", "due": "2999-01-02"}, {"text": "alt", "due": "2020-01-01"},
                                          {"text": "wichtig", "star": True}, {"text": "fertig", "done": True, "due": "2019-01-01"}])
    t = c.get("/api/v1/overview").json()["tools"]["todo"]
    assert [i["text"] for i in t["items"]] == ["alt", "später", "wichtig"] and t["count"] == 3 and t["late"] == 1
    assert "due" not in new(c, kind="liste", items=[{"text": "x", "due": "2020-01-01"}])["items"][0]
    assert len(titles(c, kind=["todo", "liste"])) == 2


def test_event_range(c):
    event(c, "2027-01-31T22:00", "2027-02-02T06:00")
    assert when(c, "2027-02-02", "2027-02-03") == [("2027-01-31T22:00", "2027-02-02T06:00")]
    assert when(c, "2027-02-03", "2027-03-01") == when(c, "2027-01-01", "2027-01-31") == []
    event(c, "2027-02-10", all_day=True)
    assert when(c, "2027-02-10", "2027-02-11") == [("2027-02-10", "2027-02-10")]
    assert when(c, "2027-02-10", "2027-02-11", tool="termine") == []


def test_repeats(c):
    event(c, "2027-01-04T18:00", "2027-01-04T19:00", freq="woche", every=2, until="2027-02-15")
    assert [a for a, _ in when(c, "2027-01-01", "2027-12-31")] == [f"2027-{d}T18:00" for d in ("01-04", "01-18", "02-01", "02-15")]
    e = event(c, "2020-01-31", all_day=True, freq="monat")
    assert [a for a, _ in when(c, "2027-02-16", "2027-06-01")] == ["2027-03-31", "2027-05-31"]
    c.delete(f"/api/v1/notes/{e['id']}")
    event(c, "2024-02-29", all_day=True, freq="jahr")
    assert when(c, "2027-02-16", "2028-03-01") == [("2028-02-29", "2028-02-29")]
    event(c, "1990-05-01T23:00", "1990-05-02T01:00", freq="tag")
    assert when(c, "2027-07-01", "2027-07-02") == [("2027-06-30T23:00", "2027-07-01T01:00"), ("2027-07-01T23:00", "2027-07-02T01:00")]


def test_event_input(c):
    cal = cals(c, "kalender")[0]
    for kw in (dict(starts=None), dict(starts="2027-01-01"), dict(starts="2027-01-01T25:00"), dict(starts="2027-01-02", ends="2027-01-01", all_day=True),
               dict(starts="2027-01-02", all_day=True, freq="tag", until="2027-01-01"), dict(starts="0001-01-01", all_day=True)):
        assert c.post("/api/v1/notes", json={"kind": "termin", "calendar": cal, **kw}).json()["detail"] == "zeit_ungueltig", kw
    assert c.post("/api/v1/notes", json={"kind": "termin", "starts": "2027-01-01", "all_day": True}).status_code == 404
    assert c.get("/api/v1/events", params={"start": "2020-01-01", "end": "2030-01-01"}).status_code == 400


def test_calendars(c):
    first = cals(c, "kalender")[0]
    assert len(cals(c, "termine")) == 1 and c.delete(f"/api/v1/calendars/{first}").json()["detail"] == "letzter_kalender"
    other = c.post("/api/v1/calendars", json={"name": "Familie", "tool": "kalender"}).json()["id"]
    e = event(c, "2027-01-01", all_day=True, calendar=other)
    assert c.delete(f"/api/v1/calendars/{other}").status_code == 200
    assert when(c, "2027-01-01", "2027-01-02") == [] and titles(c, archive=True) == ["T"]
    c.post(f"/api/v1/archive/{e['id']}/restore")
    assert c.get(f"/api/v1/notes/{e['id']}").json()["calendar"] == first and len(when(c, "2027-01-01", "2027-01-02")) == 1
    c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    with TestClient(main.app, headers=H) as b:
        b.post("/api/v1/login", json={"name": "Bert", "password": PW})
        assert len(b.get("/api/v1/calendars").json()) == 2 and when(b, "2027-01-01", "2027-01-02") == []
        assert b.post("/api/v1/notes", json={"kind": "termin", "starts": "2027-01-01", "all_day": True, "calendar": first}).status_code == 404
        assert b.put(f"/api/v1/calendars/{first}", json={"name": "x"}).status_code == b.delete(f"/api/v1/calendars/{first}").status_code == 404


def test_old_database(tmp_path, monkeypatch):
    """Eine Datenbank aus 0.2.0 behält alles, ihre Listen werden ToDo-Listen."""
    monkeypatch.setattr(db, "DATA", tmp_path)
    db.conn().executescript(db.SCHEMA)
    db.run("INSERT INTO users(name,pw,role,created) VALUES('Anna',?,'admin',1)", auth.hash_pw(PW))
    for k in ("notiz", "liste"):
        db.run("INSERT INTO notes(user_id,kind,title,body,items,search,created,updated) VALUES(1,?,?,'b','[{\"id\":\"a\",\"text\":\"x\",\"done\":false}]','s',1,1)", k, k)
    for _ in range(2):  # auch ein zweiter Start ändert nichts mehr
        with TestClient(main.app, headers=H) as x:
            x.post("/api/v1/login", json={"name": "Anna", "password": PW})
            assert {n["title"]: n["kind"] for n in x.get("/api/v1/notes").json()} == {"notiz": "notiz", "liste": "todo"}
            assert len(x.get("/api/v1/calendars").json()) == 2 and x.get("/api/v1/overview").json()["tools"]["todo"]["count"] == 1


def test_languages():
    """Jeder Text der Oberfläche ist in allen fünf Fremdsprachen da, mit denselben Platzhaltern."""
    import re
    from texte import S, STATIC, texts
    rows = [re.findall(S, line) for line in (STATIC / "i18n.js").read_text("utf-8").splitlines() if line.startswith("  ['")]
    assert all(len(r) == 6 and all(r) and len({tuple(sorted(re.findall(r"\{\d\}", x))) for x in r}) == 1 for r in rows)
    assert {r[0] for r in rows} == set(texts())


def test_overview_uses_device_time(c):
    event(c, "2027-01-10T09:00", "2027-01-10T10:00")
    new(c, kind="todo", items=[{"text": "x", "due": "2027-01-09"}])
    look = lambda now: c.get("/api/v1/overview", params={"now": now}).json()["tools"]
    assert len(look("2027-01-10T09:59")["kalender"]["items"]) == 1 and look("2027-01-10T10:01")["kalender"]["items"] == []
    assert look("2027-01-09T23:59")["todo"]["late"] == 0 and look("2027-01-10T00:00")["todo"]["late"] == 1
    assert c.get("/api/v1/overview", params={"now": "x"}).status_code == 400
