"""Einkaufslisten: Mengen, Abteilungen, Abhaken und das Umwandeln."""
from test_app import H, PW, c, new  # noqa: F401

from app import abteilungen


def shop(c, *texts):  # noqa: F811
    n = new(c, title="Samstag", kind="liste", shop=True)
    for x in texts:
        r = c.post(f"/api/v1/notes/{n['id']}/items", json={"text": x})
        assert r.status_code == 200, r.text
        n = r.json()
    return n


def rows(n):
    return [(i["qty"], i["text"], i["area"], i["done"]) for i in n["items"]]


def put(c, n, **kw):  # noqa: F811
    r = c.put(f"/api/v1/notes/{n['id']}", json={**n, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_amount_and_department():
    for text, qty, name, area in (("2 l Milch", "2 l", "Milch", "kuehl"), ("500g Hackfleisch", "500g", "Hackfleisch", "fleisch"), ("3x Joghurt", "3x", "Joghurt", "kuehl"),
                                  ("6 Eier", "6", "Eier", "kuehl"), ("1,5 l Apfelsaft", "1,5 l", "Apfelsaft", "getraenke"), ("Vollkornbrot", "", "Vollkornbrot", "brot"),
                                  ("TK Erbsen", "", "TK Erbsen", "tk"), ("Buntstifte", "", "Buntstifte", "sonst"), ("5 Lauch", "5", "Lauch", "obst")):
        assert abteilungen.split(text) == (qty, name) and abteilungen.by_words(name) == area, text


def test_add_check_and_finish(c):  # noqa: F811
    n = shop(c, "2 l Milch, Brot, 1,5 l Saft")
    assert rows(n) == [("2 l", "Milch", "kuehl", False), ("", "Brot", "brot", False), ("1,5 l", "Saft", "getraenke", False)]
    url = f"/api/v1/notes/{n['id']}"
    assert c.patch(f"{url}/items/{n['items'][0]['id']}", json={"done": True}).status_code == 200
    assert c.get("/api/v1/shopping/known").json() == ["Milch"]
    again = c.post(url + "/items", json={"text": "milch"}).json()  # wieder offen statt doppelt, die alte Menge gilt nicht mehr
    assert rows(again)[0] == ("", "Milch", "kuehl", False) and len(again["items"]) == 3
    c.patch(f"{url}/items/{n['items'][1]['id']}", json={"done": True})
    assert [i["text"] for i in c.post(url + "/bought").json()["items"]] == ["Milch", "Saft"]
    assert [i["text"] for i in c.delete(f"{url}/items/{n['items'][0]['id']}").json()["items"]] == ["Saft"]
    assert [x["title"] for x in c.get("/api/v1/notes", params={"q": "saft"}).json()] == ["Samstag"]
    assert c.get("/api/v1/notes", params={"q": "brot"}).json() == []


def test_own_department_is_remembered(c):  # noqa: F811
    n = shop(c, "Mais")
    url = f"/api/v1/notes/{n['id']}/items/{n['items'][0]['id']}"
    assert c.put(url, json={"text": "Mais", "qty": "2 Dosen", "area": "vorrat"}).json()["items"][0]["qty"] == "2 Dosen"
    assert rows(shop(c, "3 mais")) == [("3", "mais", "vorrat", False)]
    assert c.put(url, json={"text": "Mais", "area": "quatsch"}).status_code == 400
    assert c.put(url, json={"text": " "}).status_code == 400


def test_old_client_loses_nothing(c):  # noqa: F811
    """Die Android-App kennt Einkaufslisten noch nicht und schickt weder shop noch Menge und Abteilung."""
    n = shop(c, "2 l Milch")
    body = {"kind": "liste", "title": "Samstag", "rev": n["rev"], "items": [{"id": i["id"], "text": i["text"], "done": True} for i in n["items"]] + [{"text": "4 Äpfel"}]}
    n = c.put(f"/api/v1/notes/{n['id']}", json=body).json()
    assert n["shop"] is True and rows(n) == [("2 l", "Milch", "kuehl", True), ("4", "Äpfel", "obst", False)]


def test_convert(c):  # noqa: F811
    n = new(c, kind="liste", title="x", items=[{"text": "2 l Milch"}, {"text": "Brot", "done": True}])
    assert n["shop"] is False and "qty" not in n["items"][0]
    n = put(c, n, shop=True)
    assert rows(n) == [("2 l", "Milch", "kuehl", False), ("", "Brot", "brot", True)]
    n = put(c, n, shop=False)
    assert [(i["text"], i["done"]) for i in n["items"]] == [("2 l Milch", False), ("Brot", True)] and "qty" not in n["items"][0]
    assert c.post(f"/api/v1/notes/{n['id']}/items", json={"text": "x"}).status_code == 400
    assert new(c, kind="notiz", body="x", shop=True)["shop"] is False


def test_backup_and_limits(c):  # noqa: F811
    n = shop(c, "2 l Milch")
    saved = c.get("/api/v1/backup").content
    c.delete(f"/api/v1/notes/{n['id']}")
    assert c.post(f"/api/v1/notes/{n['id']}/items", json={"text": "x"}).status_code == 409
    c.delete(f"/api/v1/archive/{n['id']}")
    assert c.post("/api/v1/backup", content=saved).json()["added"] == 1
    back = c.get("/api/v1/notes", params={"kind": "liste"}).json()[0]
    assert back["shop"] is True and rows(back) == [("2 l", "Milch", "kuehl", False)]
    assert c.post(f"/api/v1/notes/{back['id']}/items", json={"text": ",".join("a" + str(i) for i in range(400))}).status_code == 200
    assert c.post("/api/v1/users", json={"name": "Ben", "password": PW}).status_code == 200
    c.cookies.clear()
    c.post("/api/v1/login", json={"name": "Ben", "password": PW})
    assert c.post(f"/api/v1/notes/{back['id']}/items", json={"text": "x"}).status_code in (403, 404)
    assert c.get("/api/v1/shopping/known").json() == []
