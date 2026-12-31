import io
import os
import re
import struct
import sys
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import auth, db, main, mesh, patience, previews, printinfo, scanner, update, verwaltung  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

H = {"x-stl-copilot": "1"}
PW = "nur-ein-testwert"


def cube(s=10.0):
    c = np.array([[x, y, z] for x in (0, s) for y in (0, s) for z in (0, s)], float)
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
         (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return c[np.array(f)]


def stl(tris):
    rec = np.zeros(len(tris), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["v"] = tris
    return b"\0" * 80 + struct.pack("<I", len(tris)) + rec.tobytes()


@pytest.fixture
def env(tmp_path, monkeypatch):
    root = tmp_path / "bib"
    halter = root / "Werkstatt" / "Halter für Größe 2"
    (halter / "STL").mkdir(parents=True)
    (halter / "STL" / "Teil 10.stl").write_bytes(stl(cube()))
    (halter / "STL" / "Teil 2.stl").write_bytes(stl(cube()))
    (halter / "README.md").write_text("# Halter\nHält den **Schraubendreher**.\n<script>x</script>\n![b](bild.png)", "utf-8")
    from PIL import Image
    Image.new("RGB", (900, 500), "red").save(halter / "bild.png")
    (halter / "kaputt.stl").write_bytes(b"nix")
    (halter / "seite.html").write_text("<script>alert(1)</script>")
    (halter / ".geheim").write_text("x")
    (root / "Leer").mkdir()
    (tmp_path / "aussen.txt").write_text("geheim")
    monkeypatch.setattr(db, "DATA", tmp_path / "data")
    monkeypatch.setattr(main, "LIB_ROOT", root)
    monkeypatch.setattr(main, "NAS_ROOT", tmp_path / "nas")
    monkeypatch.setattr(update, "fetch_tags", lambda: ["latest", "1.0.0", "99.2.0", "99.10.0", "kaputt"])
    update._cache.update(latest=None, checked=0, error=False)
    monkeypatch.setattr(scanner, "loop", lambda stop: None)
    auth._fails.clear()
    with TestClient(main.app) as c:
        assert c.post("/api/v1/setup", json={"name": "Tom", "password": PW}).status_code == 200
        scanner.scan_all()
        yield c, root, halter


def find(c, **kw):
    return c.get("/api/v1/entries", params=kw).json()["entries"]


def test_scan_projects_search_and_sort(env):
    c, root, halter = env
    assert [r["name"] for r in c.get("/api/v1/folders").json()] == ["Leer", "Werkstatt"]
    p = find(c, projects=True)
    assert [x["name"] for x in p] == ["Halter für Größe 2"]
    assert p[0]["models"] == 3 and "Schraubendreher" in p[0]["teaser"]
    assert p[0]["cover"]["kind"] == "mesh"
    assert [x["name"] for x in find(c, q="schraubendreher")] == ["Halter für Größe 2"]
    assert find(c, q="GROSSE halter")
    assert [x["name"] for x in find(c, ext=".stl", q="teil")] == ["Teil 2.stl", "Teil 10.stl"]
    assert not find(c, q="geheim") and not find(c, q="%")


def test_vanished_mount_keeps_index(env):
    c, root, halter = env
    fid = find(c, q="teil 2.stl")[0]["id"]
    c.put(f"/api/v1/favorites/{fid}", headers=H)
    lib = root / "Werkstatt"
    lib.rename(root / "weg")
    scanner.scan_all()
    assert find(c, favorites=True)
    lib.mkdir()
    scanner.scan_all()
    assert find(c, favorites=True)
    lib.rmdir()
    (root / "weg").rename(lib)
    (halter / "STL" / "Teil 2.stl").unlink()
    scanner.scan_all()
    assert not find(c, favorites=True) and find(c, q="teil 10")


def test_favorites_survive_broken_connection(env, monkeypatch):
    c, root, halter = env
    (root / "Werkstatt" / "Anderes").mkdir()  # sonst wäre die Bibliothek unten leer und gälte als nicht da
    for q in ("teil 2.stl", "halter"):
        c.put(f"/api/v1/favorites/{find(c, q=q)[0]['id']}", headers=H)
    stars = lambda: (c.get("/api/v1/stats").json()["favorites"], len(find(c, favorites=True)))
    ids = {e["rel"]: e["id"] for e in find(c, q="teil")}
    assert stars() == (2, 2)
    # Die Verbindung bricht ab, während die Dateien eines Ordners gelesen werden: nichts gilt als gelöscht
    real = scanner.stamp

    def broken(st):
        raise OSError(116, "Stale file handle")
    monkeypatch.setattr(scanner, "stamp", broken)
    scanner.scan_all()
    monkeypatch.setattr(scanner, "stamp", real)
    assert stars() == (2, 2) and {e["rel"]: e["id"] for e in find(c, q="teil")} == ids
    # Ein Unterordner ist kurz weg und kommt wieder: der Favorit hängt am Pfad
    halter.rename(root / "weg")
    scanner.scan_all()
    assert stars() == (0, 0)
    (root / "weg").rename(halter)
    scanner.scan_all()
    assert stars() == (2, 2)
    c.delete(f"/api/v1/favorites/{find(c, favorites=True)[0]['id']}", headers=H)
    assert stars() == (1, 1)


def test_old_database(env):
    """Datenbank aus 1.7: Favoriten und fertige Vorschauen bleiben erhalten."""
    c, root, halter = env
    s = find(c, q="teil 2.stl")[0]
    c.get(f"/api/v1/files/{s['id']}/thumb")
    new = sorted(f.name for f in previews.cache_dir().glob(f"{s['id']}_*"))
    for f in list(previews.cache_dir().glob(f"{s['id']}_*")):
        f.rename(f.with_name(f.name.replace(str(s["stamp"]), str(s["mtime"]))))
    db.run("ALTER TABLE entries DROP COLUMN stamp")
    db.run("INSERT INTO favorites VALUES(1,?)", s["id"])
    db.init()
    scanner.scan_all()
    previews.cleanup()
    assert sorted(f.name for f in previews.cache_dir().glob(f"{s['id']}_*")) == new and new
    assert [e["id"] for e in find(c, favorites=True)] == [s["id"]]
    c.delete(f"/api/v1/favorites/{s['id']}", headers=H)
    db.init()
    assert not find(c, favorites=True)


def test_folder_refresh_on_open(env):
    c, root, halter = env
    pid = find(c, projects=True)[0]["id"]
    (halter / "neu").mkdir()
    (halter / "neu" / "x.stl").write_bytes(stl(cube()))
    (halter / "bild.png").unlink()
    names = [e["name"] for e in c.get(f"/api/v1/folders/{pid}").json()["entries"]]
    assert "neu" in names and "bild.png" not in names and find(c, q="x.stl")


def test_description(env):
    c, root, halter = env
    pid = find(c, projects=True)[0]["id"]
    d = c.get(f"/api/v1/folders/{pid}").json()["description"]
    assert "<script>" not in d["html"] and "/raw" in d["html"] and d["can_edit"]
    url = f"/api/v1/folders/{pid}/description"
    assert c.put(url, headers=H, json={"text": "x", "version": "falsch"}).status_code == 409
    r = c.put(url, headers=H, json={"text": "Neu: Käsereibe", "version": d["version"]})
    assert r.status_code == 200 and (halter / "README.md").read_text("utf-8") == "Neu: Käsereibe"
    assert find(c, q="kasereibe")
    assert len(list((db.DATA / "sicherungen").iterdir())) == 1
    for i in range(5):  # schnell hintereinander: jede alte Fassung bekommt eine eigene Datei
        r = c.put(url, headers=H, json={"text": f"Fassung {i}", "version": r.json()["version"]})
    kept = {f.read_text("utf-8") for f in (db.DATA / "sicherungen").iterdir()}
    assert kept > {"Neu: Käsereibe", *(f"Fassung {i}" for i in range(4))} and len(kept) == 6
    lid = next(f["id"] for f in c.get("/api/v1/folders").json() if f["name"] == "Leer")
    assert c.put(f"/api/v1/folders/{lid}/description", headers=H, json={"text": "A"}).status_code == 200
    assert (root / "Leer" / "Beschreibung.md").read_text() == "A"
    assert not list(halter.glob(".stl-copilot*"))
    evil = c.post(f"/api/v1/folders/{pid}/render", headers=H, json={"text": "[a](javascript:alert(1)) ![x](../../../aussen.txt)"})
    assert 'href="javascript' not in evil.json()["html"]
    bad = ['<img src="bild.png" onerror="alert(1)" width="220">', '<img src=x onerror=alert(1)>', '<svg onload=alert(1)>',
           '<p onclick="x">Hallo</p>', '<a href="javascript:x">a</a>', '<img src="javascript:x">', '<img src="https://a/&quot; onerror=&quot;x">',
           '<scr<script>ipt>alert(1)</script>', '<iframe src="//x"></iframe>', '<p title=">" onclick="x">', '&lt;img src=x onerror=x&gt;']
    for sample in bad + ["Text " + b for b in bad]:
        out = c.post(f"/api/v1/folders/{pid}/render", headers=H, json={"text": sample}).json()["html"]
        tags = re.findall(r"<[^>]*>", out)
        assert not any(re.search(r'\son\w+=|javascript:|<(script|svg|iframe|a)\b', re.sub(r'"[^"]*"', '""', t)) for t in tags), (sample, out)
    ok = c.post(f"/api/v1/folders/{pid}/render", headers=H, json={"text": bad[0]}).json()["html"]
    assert re.search(r'<img src="/api/v1/files/\d+/raw" alt="" loading="lazy" width="220">', ok)


def test_previews_and_files(env):
    c, root, halter = env
    s = find(c, q="teil 2.stl")[0]
    g = c.get(f"/api/v1/files/{s['id']}/geometry")
    assert g.content[:4] == b"DRM1" and b'"vol": 1000.0' in g.content
    assert c.get(f"/api/v1/files/{s['id']}/geometry?full=true").status_code == 200
    assert c.get(f"/api/v1/files/{s['id']}/thumb").headers["content-type"] == "image/png"
    img = find(c, kind="image")[0]
    assert c.get(f"/api/v1/files/{img['id']}/thumb").headers["content-type"] == "image/webp"
    bad = find(c, q="kaputt")[0]
    assert c.get(f"/api/v1/files/{bad['id']}/geometry").status_code == 415
    html = c.get(f"/api/v1/files/{find(c, q='seite')[0]['id']}/raw")
    assert html.headers["content-type"].startswith("text/plain") and "sandbox" in html.headers["content-security-policy"]
    assert c.get(f"/api/v1/files/{s['id']}/raw", headers={"Range": "bytes=0-9"}).status_code == 206
    pid = find(c, projects=True)[0]["id"]
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/v1/folders/{pid}/download").content))
    assert z.testzip() is None and "Halter für Größe 2/STL/Teil 2.stl" in z.namelist()
    assert not any("geheim" in n for n in z.namelist())
    previews.cleanup()
    assert c.get(f"/api/v1/files/{s['id']}/thumb").status_code == 200


def test_slicer(env):
    c, root, halter = env
    s = find(c, q="teil 2.stl")[0]
    r = c.post(f"/api/v1/files/{s['id']}/slicer", headers=H, json={"slicer": "bambu"}).json()
    assert r["open"].startswith("bambustudio://open?file=http%3A")
    c.cookies.clear()
    f = c.get(r["url"])
    assert f.status_code == 200
    p = db.DATA / "x.3mf"
    p.write_bytes(f.content)
    t = mesh.load_3mf(p)
    assert np.allclose(np.ptp(t.reshape(-1, 3), axis=0), 10) and round(mesh.volume(t)) == 1000
    assert c.get(r["url"].replace(f"/{s['id']}/3mf/", f"/{s['id']}/orig/")).status_code == 403


def test_slicer_gets_current_file(env):
    c, root, halter = env
    s, f = find(c, q="teil 2.stl")[0], halter / "STL" / "Teil 2.stl"

    def size():
        r = c.post(f"/api/v1/files/{s['id']}/slicer", headers=H, json={"slicer": "bambu"}).json()
        p = db.DATA / "y.3mf"
        p.write_bytes(c.get(r["url"]).content)
        return round(float(np.ptp(mesh.load_3mf(p).reshape(-1, 3), axis=0)[0])), r["url"]
    assert size()[0] == 10
    # Ohne neues Einlesen, gleiche Größe und gleiche Sekunde
    sec = f.stat().st_mtime_ns // 10**9 * 10**9
    os.utime(f, ns=(sec, sec))
    url = size()[1]
    f.write_bytes(stl(cube(20)))
    os.utime(f, ns=(sec, sec + 5_000_000))
    assert size()[0] == 20
    # Auch ein schon verschickter Link liefert den jetzigen Stand, und die Vorschau zieht mit
    p = db.DATA / "z.3mf"
    p.write_bytes(c.get(url).content)
    assert round(mesh.volume(mesh.load_3mf(p))) == 8000
    assert b'"vol": 8000.0' in c.get(f"/api/v1/files/{s['id']}/geometry").content


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="nur unter Linux")
def test_memory_limit(env, monkeypatch):
    c, root, halter = env
    s = find(c, q="teil 10.stl")[0]
    monkeypatch.setenv("PREVIEW_MEMORY_MB", "5")
    r = c.get(f"/api/v1/files/{s['id']}/geometry")
    assert r.status_code == 415 and "Arbeitsspeicher" in r.json()["detail"]
    monkeypatch.delenv("PREVIEW_MEMORY_MB")
    previews._too_much.clear()
    assert c.get(f"/api/v1/files/{s['id']}/geometry").status_code == 200


def test_slicer_mac(env):
    c, root, halter = env
    s = find(c, q="teil 2.stl")[0]
    mac = H | {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15"}
    post = lambda slicer: c.post(f"/api/v1/files/{s['id']}/slicer", headers=mac, json={"slicer": slicer}).json()
    r = post("bambu")
    assert r["open"].startswith("bambustudioopen://http%3A%2F%2F") and unquote(r["open"][18:]) == r["url"]
    assert c.get(r["url"]).status_code == 200
    assert post("orca")["open"].startswith("orcaslicer://open?file=http%3A")


def test_slicer_anycubic(env):
    c, root, halter = env
    s = find(c, q="teil 2.stl")[0]
    r = c.post(f"/api/v1/files/{s['id']}/slicer", headers=H, json={"slicer": "anycubic"}).json()
    # Der Slicer erkennt nur genau diese Form: Schrägstrich, Adresse unverschlüsselt, Endung .3mf
    assert r["open"] == "anycubicslicer://open/?file=" + r["url"] and r["url"].endswith(".3mf") and "%" not in r["open"]
    assert c.post(f"/api/v1/files/{s['id']}/slicer", headers=H, json={"slicer": "cura"}).status_code == 422


def test_slicer_creality(env):
    c, root, halter = env
    (halter / "Größe+1 (neu).stl").write_bytes(stl(cube()))
    (halter / "Druck.gcode").write_text("G1 X1 Y1 E1")
    scanner.scan_all()
    for q, end in (("neu", "/Groesse_1__neu.stl"), ("druck.gcode", "/Druck.gcode")):
        s = find(c, q=q)[0]
        r = c.post(f"/api/v1/files/{s['id']}/slicer", headers=H, json={"slicer": "creality"}).json()
        # Creality Print prüft diesen Anfang, entschlüsselt den Rest einmal und nimmt den Dateinamen aus der Adresse
        assert r["open"].startswith("crealityprintlink://open?file=http%3A%2F%2F")
        assert unquote(r["open"].split("file=", 1)[1]) == r["url"] and r["url"].endswith(end) and "%" not in r["url"]
        assert c.get(r["url"]).content == (halter / s["name"]).read_bytes()


def test_open_local_link(env):
    c, root, halter = env
    (halter / "Größe & Maß #1.FCStd").write_bytes(b"x")
    scanner.scan_all()
    e = find(c, q="maß")[0]
    link = c.post(f"/api/v1/files/{e['id']}/open", headers=H).json()["open"]
    lib = db.one("SELECT name FROM libraries WHERE id=(SELECT lib FROM entries WHERE id=?)", e["id"])["name"]
    start, path = link.split("=", 1)
    assert start == "stlcopilot://open?path" and unquote(path) == f"/{lib}/{e['rel']}"
    assert not set(path) & set(" &#ßö")  # nichts davon darf den Link zerschneiden
    assert c.post("/api/v1/files/99999/open", headers=H).status_code == 404


def test_slicer_name_and_address(env):
    c, root, halter = env
    from app.main import plain_name
    assert plain_name("Müller_größe+(2).3mf") == "Mueller_groesse_2.3mf"
    assert plain_name("Teil.gcode.3mf") == "Teil.gcode.3mf" and plain_name("模型.3mf") == "modell.3mf"
    assert plain_name("模型.stl") == "modell.stl" and plain_name("Teil 2.STEP") == "Teil_2.STEP" and plain_name("v1.2") == "v1.2"
    s = find(c, q="teil 2.stl")[0]
    post = lambda origin: c.post(f"/api/v1/files/{s['id']}/slicer", headers=H | {"Origin": origin}, json={"slicer": "anycubic"}).json()["url"]
    assert post("https://druck.example:8443").startswith("https://druck.example:8443/dl/")
    for bad in ("null", "javascript:1", "http://a@b", "http://a/b"):
        assert post(bad).startswith("http://testserver/dl/")
    assert c.get(post("null")).status_code == 200


def test_users_tokens_and_rights(env):
    c, root, halter = env
    assert c.post("/api/v1/setup", json={"name": "B", "password": PW}).status_code == 403
    assert c.post("/api/v1/users", json={"name": "Leser", "password": PW}).status_code == 403  # Header fehlt
    assert c.post("/api/v1/users", headers=H, json={"name": "Leser", "password": PW}).status_code == 200
    assert c.post("/api/v1/users", headers=H, json={"name": "LESER", "password": PW}).status_code == 409
    me = c.get("/api/v1/me").json()
    assert c.patch(f"/api/v1/users/{me['id']}", headers=H, json={"role": "leser"}).status_code == 409
    assert c.delete(f"/api/v1/users/{me['id']}", headers=H).status_code == 409
    pid = find(c, projects=True)[0]["id"]
    ver = c.get(f"/api/v1/folders/{pid}").json()["description"]["version"]
    ro = c.post("/api/v1/tokens", headers=H, json={"name": "App"}).json()
    rw = c.post("/api/v1/tokens", headers=H, json={"name": "App2", "scope": "schreiben"}).json()
    assert ro["qr"].startswith("<svg")
    left = [t["expires"] - time.time() for t in c.get("/api/v1/tokens").json()]
    assert all(89 * 86400 < x <= 90 * 86400 for x in left)
    assert ro["token"] not in str(c.get("/api/v1/tokens").json())
    c.cookies.clear()
    assert c.get("/api/v1/folders").status_code == 401
    a, b = ({"Authorization": "Bearer " + x["token"]} for x in (ro, rw))
    assert c.get("/api/v1/folders", headers=a).status_code == 200
    body = {"text": "T", "version": ver}
    assert c.put(f"/api/v1/folders/{pid}/description", headers=a, json=body).status_code == 403
    assert c.put(f"/api/v1/folders/{pid}/description", headers=b, json=body).status_code == 200
    assert c.get("/api/v1/users", headers=b).status_code == 403
    assert c.post("/api/v1/tokens", headers=b, json={"name": "x"}).status_code == 403
    t = c.post("/api/v1/app-login", json={"name": "Leser", "password": PW, "device": "Handy"}).json()["token"]
    l = {"Authorization": "Bearer " + t}
    assert c.get("/api/v1/me", headers=l).json()["can_write"] is False
    assert c.put(f"/api/v1/folders/{pid}/description", headers=l, json=body).status_code == 403


def test_password_reset(env, capsys):
    c, *_ = env
    tok = c.post("/api/v1/tokens", headers=H, json={"name": "App"}).json()["token"]
    with pytest.raises(SystemExit):
        verwaltung.main(["passwort", "Gibtsnicht"])
    verwaltung.main(["passwort", "tom"])
    once = re.search(r"Einmal-Passwort: (\S+)", capsys.readouterr().out)[1]
    assert c.get("/api/v1/folders").status_code == 401  # alte Anmeldung ist weg
    assert c.post("/api/v1/login", json={"name": "Tom", "password": PW}).status_code == 401
    assert c.post("/api/v1/app-login", json={"name": "Tom", "password": once}).status_code == 403
    assert c.post("/api/v1/login", json={"name": "Tom", "password": once}).status_code == 200
    assert c.get("/api/v1/me").json()["must_change"] is True
    assert c.get("/api/v1/folders").status_code == 403 and c.get("/api/v1/users").status_code == 403
    assert c.post("/api/v1/me/password", headers=H, json={"new": once}).status_code == 400
    assert c.post("/api/v1/me/password", headers=H, json={"new": PW + "2"}).status_code == 200
    assert c.get("/api/v1/folders").status_code == 200
    assert c.post("/api/v1/me/password", headers=H, json={"new": PW}).status_code == 401  # jetzt wieder mit altem
    c.cookies.clear()
    assert c.get("/api/v1/folders", headers={"Authorization": "Bearer " + tok}).status_code == 401
    verwaltung.main(["passwort", "Tom", "--tokens-sperren"])  # der Schalter aus älteren Anleitungen stört nicht
    db.run("UPDATE users SET role='leser', active=0")
    verwaltung.main(["verwalter", "Tom"])
    assert db.one("SELECT role,active FROM users") == {"role": "admin", "active": 1}


def test_old_database_is_upgraded(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    db.conn().execute("CREATE TABLE users(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, pw TEXT, role TEXT, "
                      "active INTEGER DEFAULT 1, prefs TEXT DEFAULT '{}', created INTEGER)")
    db.conn().execute("INSERT INTO users(name,pw,role,created) VALUES('Alt','x','admin',1)")
    db.init()
    db.init()
    assert db.one("SELECT name,must_change FROM users") == {"name": "Alt", "must_change": 0}


SETTINGS = """{"filament_type":["PLA","PETG","PLA"],"filament_colour":["#FF0000","#00ff00FF","kaputt"],
"filament_settings_id":["Bambu PLA Basic @BBL X1C","Generic PETG","Dritte"],"filament_vendor":["Bambu Lab","Generic","X"],
"nozzle_temperature":["220","250","210"],"layer_height":"0.2","printer_model":"Bambu Lab X1 Carbon","nozzle_diameter":["0.4"],
"sparse_infill_density":"15%","sparse_infill_pattern":"grid","wall_loops":"2","enable_support":"1","curr_bed_type":"Cool Plate"}"""
MODEL_CFG = """<config><object id="2"><metadata key="name" value="Halter"/><metadata key="extruder" value="1"/>
<part id="1" subtype="normal_part"><metadata key="extruder" value="2"/></part></object>
<object id="3"><metadata key="name" value="Knopf"/><metadata key="extruder" value="0"/></object>
<plate><metadata key="plater_id" value="1"/><metadata key="plater_name" value="Oben"/>
<model_instance><metadata key="object_id" value="2"/></model_instance><model_instance><metadata key="object_id" value="2"/></model_instance></plate>
<plate><metadata key="plater_id" value="2"/><metadata key="plater_name" value=""/>
<model_instance><metadata key="object_id" value="3"/></model_instance></plate></config>"""
SLICE = """<config><header/>%s</config>"""
PLATE = """<plate><metadata key="index" value="1"/><metadata key="prediction" value="1801"/><metadata key="weight" value="15.48"/>
<object identify_id="1" name="Halter"/><filament id="2" type="PETG" color="#FFFFFF" used_m="4.87" used_g="15.48"/></plate>"""


def project(path, slices="", paint="", gcode=False):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model", '<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                   '<metadata name="Application">BambuStudio-02.03</metadata><metadata name="Title">Tür &amp; Tor</metadata>'
                   f'<triangle v1="0" {paint}/></model>')
        z.writestr("Metadata/project_settings.config", SETTINGS)
        z.writestr("Metadata/model_settings.config", MODEL_CFG)
        z.writestr("Metadata/slice_info.config", SLICE % slices)
        z.writestr("Metadata/plate_1.png", b"\x89PNG\r\n")
        if gcode:
            z.writestr("Metadata/plate_1.gcode", "; HEADER\n; total layer number: 100\n")


def test_print_info_3mf(env):
    c, root, halter = env
    project(halter / "projekt.3mf", paint='paint_color="0C"')
    project(halter / "fertig.gcode.3mf", PLATE, gcode=True)
    (halter / "defekt.3mf").write_bytes(b"PK nix")
    scanner.scan_all()
    rows = {e["name"]: e for e in find(c, q="halter")}
    assert rows["projekt.3mf"]["print"] is None and rows["projekt.3mf"]["print_pending"]
    assert not rows["Teil 2.stl"]["print_pending"]
    p = c.get(f"/api/v1/files/{rows['projekt.3mf']['id']}/print").json()["print"]
    assert not p["sliced"] and p["time"] is None and p["g"] is None and p["title"] == "Tür & Tor"
    # Teil mit Filament 2, Knopf mit Vorgabe 1, bemalt mit 3
    assert [f["n"] for f in p["filaments"]] == [1, 2, 3]
    assert [f["color"] for f in p["filaments"]] == ["#FF0000", "#00FF00", None]
    assert p["filaments"][0]["name"] == "Bambu PLA Basic" and p["layer"] == .2 and p["support"] is True and p["walls"] == 2
    assert [(x["name"], x["objects"], x["image"]) for x in p["plates"]] == [
        ("Oben", [{"name": "Halter", "count": 2}], True), (None, [{"name": "Knopf", "count": 1}], False)]
    fid = rows["fertig.gcode.3mf"]["id"]
    s = c.get(f"/api/v1/files/{fid}/print").json()["print"]
    assert (s["sliced"], s["time"], s["g"], s["m"], s["layers"]) == (True, 1801, 15.48, 4.87, 100)
    assert [(f["n"], f["type"], f["color"], f["g"]) for f in s["filaments"]] == [(2, "PETG", "#FFFFFF", 15.48)]
    assert c.get(f"/api/v1/files/{fid}/plates/1").content.startswith(b"\x89PNG")
    assert c.get(f"/api/v1/files/{fid}/plates/9").status_code == 404
    assert c.get(f"/api/v1/files/{rows['defekt.3mf']['id']}/print").json()["print"] is None
    # danach steht die Kurzfassung in der Liste, eine geänderte Datei wird neu gelesen
    row = next(e for e in find(c, q="fertig"))
    assert row["print"] == {"sliced": True, "time": 1801, "g": 15.48, "layer": .2, "plates": 1,
                            "filaments": [{"type": "PETG", "color": "#FFFFFF"}]}
    project(halter / "fertig.gcode.3mf", PLATE.replace("1801", "60"))
    os.utime(halter / "fertig.gcode.3mf", (1, 1))
    scanner.scan_all()
    assert next(e for e in find(c, q="fertig"))["print_pending"]
    printinfo.prepare(threading.Event(), {row["lib"]: db.one("SELECT path FROM libraries WHERE id=?", row["lib"])["path"]})
    assert next(e for e in find(c, q="fertig"))["print"]["time"] == 60


def test_paint_and_gcode_info(tmp_path):
    ps = printinfo.paint_states
    assert ps("4") == {1} and ps("8") == {2} and ps("0C") == {3} and ps("1C") == {4} and ps("") == set()
    assert ps("841") == {1, 2}  # einmal geteilt
    f = tmp_path / "a.gcode"
    f.write_text("; generated by PrusaSlicer 2.7.1+win64 on 2024-01-01 at 10:00:00 UTC\nG1 X1 E1\n; filament used [mm] = 1234.5, 0.00\n"
                 "; filament used [g] = 3.7, 0.00\n; estimated printing time (normal mode) = 1d 2h 3m 4s\n; filament_type = PLA;PETG\n"
                 "; filament_colour = #FF8000;#29B2B2\n; layer_height = 0.15\n; fill_density = 20%\n; perimeters = 3\n; support_material = 0\n")
    p = printinfo.from_gcode(f)
    assert (p["time"], p["g"], p["m"], p["layer"], p["walls"], p["support"], p["infill"]) == (93784, 3.7, 1.23, .15, 3, False, "20%")
    assert [(x["type"], x["color"]) for x in p["filaments"]] == [("PLA", "#FF8000")] and p["app"].startswith("PrusaSlicer 2.7.1")
    f.write_text(";FLAVOR:Marlin\n;TIME:1234\n;Filament used: 2.5m\n;Layer height: 0.2\n;Generated with Cura_SteamEngine 5.4\n;LAYER_COUNT:99\nG1 X1\n")
    p = printinfo.from_gcode(f)
    assert (p["time"], p["m"], p["layer"], p["layers"], p["g"]) == (1234, 2.5, .2, 99, None)
    f.write_text("G1 X1\nG1 X2 E3\n")
    assert printinfo.from_gcode(f) is None


def test_nas_root(env):
    """Das Laufwerk wird nicht von selbst eingelesen, einzelne Ordner darauf lassen sich auswählen."""
    c, root, _ = env
    assert c.get("/api/v1/fs").json()["path"] == os.path.realpath(root)
    nas = root.parent / "nas"
    (nas / "Tom" / "3D").mkdir(parents=True)
    (nas / "Tom" / "3D" / "a.stl").write_bytes(stl(cube()))
    top = c.get("/api/v1/fs").json()
    assert not top["choose"] and [d["path"] for d in top["dirs"]] == [os.path.realpath(nas), os.path.realpath(root)]
    d = c.get("/api/v1/fs", params={"path": str(nas)}).json()
    assert d["parent"] == "" and not d["choose"] and [x["name"] for x in d["dirs"]] == ["Tom"]
    assert c.get("/api/v1/fs", params={"path": str(nas / "Tom")}).json()["choose"]
    assert c.get("/api/v1/fs", params={"path": str(root.parent)}).status_code == 400
    n = len(c.get("/api/v1/libraries").json())
    new = lambda p: c.post("/api/v1/libraries", json={"name": "Neu", "path": str(p)}, headers=H).status_code
    assert new(nas) == 400 and new(root.parent) == 400 and new(nas / "Tom" / "3D") == 200
    assert len(c.get("/api/v1/libraries").json()) == n + 1
    scanner.scan_all()
    assert [e["name"] for e in find(c, q="a.stl")] == ["a.stl"]


def test_nothing_mounted(env, monkeypatch):
    c, root, _ = env
    monkeypatch.setattr(main, "LIB_ROOT", root / "Leer")
    assert c.get("/api/v1/fs").json() == {"path": "", "parent": None, "choose": False, "dirs": []}


def test_update(env, monkeypatch):
    c, _, _ = env
    u = c.get("/api/v1/update").json()
    assert (u["latest"], u["newer"], u["helper"], u["version"]) == ("99.10.0", True, False, main.VERSION)
    assert c.post("/api/v1/update", headers=H).status_code == 409
    asked = []
    monkeypatch.setattr(update, "ask", lambda w: asked.append(w) or {"state": "laeuft", "text": ""})
    assert c.post("/api/v1/update", headers=H).status_code == 200 and asked == ["start"]
    assert c.get("/api/v1/update").json()["state"] == "laeuft"

    def offline():
        raise OSError("kein Netz")
    monkeypatch.setattr(update, "fetch_tags", offline)
    update._cache["checked"] = 0
    assert c.get("/api/v1/update").json()["error"]
    # nur Verwalter
    c.post("/api/v1/users", json={"name": "Anna", "password": PW, "role": "bearbeiter"}, headers=H)
    c.post("/api/v1/logout", headers=H)
    c.post("/api/v1/login", json={"name": "Anna", "password": PW})
    assert c.get("/api/v1/update").status_code == 403 and c.post("/api/v1/update", headers=H).status_code == 403


def test_update_result():
    frame = lambda b: b"\x01\0\0\0" + len(b).to_bytes(4, "big") + b
    assert update.plain(frame(b"a\n") + frame(b"\x1b[32mb\n")) == "a\nb"
    assert update.result(0, "Session done Failed=0 Scanned=2 Updated=2") == "fertig"
    assert update.result(0, "failed=1") == update.result(1, "") == update.result(0, 'level=error msg="x"') == "fehler"


@pytest.mark.skipif(not hasattr(update.socket, "AF_UNIX"), reason="nur unter Linux")
def test_update_socket(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    gate = threading.Event()
    monkeypatch.setattr(update, "install", lambda: (gate.wait(5), ("fertig", "gut"))[1])
    assert update.ask("status") is None
    threading.Thread(target=update.serve, args=(tmp_path / "update.sock", update.Helper()), daemon=True).start()
    time.sleep(.3)
    assert update.ask("quatsch")["state"] == "bereit"
    assert update.ask("start")["state"] == "laeuft" and update.ask("start")["state"] == "laeuft"
    gate.set()
    time.sleep(.3)
    assert update.ask("status") == {"state": "fertig", "text": "gut"}


def test_reclassify(env):
    c, _, halter = env
    (halter / "teil.sc").write_bytes(b"x")
    (halter / "teil.f3d").write_bytes(b"x")
    scanner.scan_all()
    db.run("UPDATE entries SET kind='other' WHERE ext='.sc'")
    scanner.reclassify()
    assert {e["kind"] for e in find(c, q="teil.sc") + find(c, q="teil.f3d")} == {"cad"}


def test_cad_image(env):
    from backports.zstd import zipfile as zz
    from PIL import Image, ImageDraw
    c, _, halter = env
    img = Image.new("RGB", (100, 100), "white")
    ImageDraw.Draw(img).rectangle((30, 30, 70, 70), fill=(20, 90, 200))
    raw = io.BytesIO()
    img.save(raw, "PNG")
    d = halter.parent / "Nur CAD"
    d.mkdir()

    def pack(name, inner, data, method=zipfile.ZIP_DEFLATED):
        with zz.ZipFile(d / name, "w", method) as z:
            for n in inner:
                z.writestr(n, data)
    pack("neu.f3d", ["Asset[Active]/Previews/small.png"], raw.getvalue(), zz.ZIP_ZSTANDARD)
    pack("a.sc", ["cache/thumbnail.png"], raw.getvalue())
    pack("ohne.f3d", ["x.txt"], b"x")
    (d / "leer.f3d").write_bytes(b"")
    (d / "defekt.f3d").write_bytes(b"kein zip")
    with zipfile.ZipFile(d / "gruppe.f3z", "w") as z:
        z.writestr("teil.f3d", b"kein zip")
        z.writestr("haupt.f3d", (d / "neu.f3d").read_bytes())
        z.writestr("Manifest.json", '{"root":"haupt.f3d"}')
    scanner.scan_all()
    rows = {e["name"]: e for e in find(c, q="nur cad")}
    for n in ("neu.f3d", "a.sc", "gruppe.f3z"):
        r = c.get(rows[n]["cover"]["image"])
        assert r.status_code == 200, n
        t = Image.open(io.BytesIO(r.content)).convert("RGBA")
        assert t.getpixel((2, 2))[3] == 0 and t.getpixel((50, 50))[3] == 255 and t.getpixel((50, 50))[2] > 150
    assert rows["leer.f3d"]["cover"] is None
    for n in ("ohne.f3d", "defekt.f3d"):
        assert c.get(rows[n]["cover"]["image"]).status_code == 415
    assert rows["Nur CAD"]["cover"]["kind"] == "cad"


def test_origin(env):
    c, _, halter = env
    d = halter.parent / "Herkunft" / "files"
    d.mkdir(parents=True)

    def model(name, meta):
        with zipfile.ZipFile(d / name, "w") as z:
            z.writestr("3D/3dmodel.model", "<model>" + "".join(f'<metadata name="{k}">{v}</metadata>' for k, v in meta.items()) + "<resources/></model>")
    model("mw.3mf", {"Designer": "M&amp;amp;M", "DesignerUserId": "42", "License": "BY-NC-ND", "Copyright": "[]"})
    model("eigen.3mf", {"DesignerUserId": "42"})
    (d / "mw.stl").write_bytes(b"MW 1.0 4711 US".ljust(80, b"\0") + bytes(4))
    (d / "teil.step").write_text("ISO-10303-21;HEADER;FILE_NAME('a(1).step','2024-05-01T10:00:00',('Eva O''Neil'),('Firma (X)'),'pre','CAD 1','');ENDSEC;")
    (d / "teil.scad").write_text("// Author: Kim\n// License: CC BY-SA 3.0\ncube(1);")
    with zipfile.ZipFile(d / "teil.fcstd", "w") as z:
        z.writestr("Document.xml", '<Document><Properties><Property name="CreatedBy"><String value="Lou"/></Property></Properties></Document>')
    (d / "defekt.3mf").write_bytes(b"x")
    scanner.scan_all()
    ids = {e["name"]: e["id"] for q in ("mw", "eigen", "teil", "defekt") for e in find(c, q=q)}

    def get(n):
        r = c.get(f"/api/v1/files/{ids[n]}/origin")
        assert r.status_code == 200
        return r.json()
    a = get("mw.3mf")
    assert a["author"] == "M&M" and a["license"]["code"] == "CC BY-NC-ND" and "copyright" not in a and "account" not in a
    assert get("eigen.3mf")["account"] == "42" and "author" not in get("eigen.3mf")
    assert get("mw.stl")["source_url"].endswith("/models/4711")
    s = get("teil.step")
    assert (s["author"], s["company"], s["app"], s["created"]) == ("Eva O'Neil", "Firma (X)", "CAD 1", "2024-05-01")
    assert get("teil.scad")["author"] == "Kim" and get("teil.scad")["license"]["url"].endswith("/by-sa/3.0/")
    assert get("teil.fcstd")["author"] == "Lou"
    assert get("defekt.3mf") == {"can_edit": True}
    (d.parent / "LICENSE.txt").write_text("This thing was created by Thingiverse user kim, and is licensed under Creative Commons - Attribution - Non-Commercial.")
    (d.parent / "README.txt").write_text("x by kim on Thingiverse: https://www.thingiverse.com/thing:99")
    scanner.scan_all()
    t = get("defekt.3mf")
    assert (t["author"], t["license"]["code"], t["source_url"]) == ("kim", "CC BY-NC", "https://www.thingiverse.com/thing:99")
    assert get("mw.3mf")["author"] == "M&M"

    # von Hand: Datei vor Dateiinhalt vor nächstem Ordner
    before = {p: p.read_bytes() for p in halter.parent.rglob("*") if p.is_file()}
    folders = {e["name"]: e["id"] for e in find(c, q="herkunft") + c.get("/api/v1/folders").json() if e["is_dir"]}

    def put(kind, i, code=200, **body):
        r = c.put(f"/api/v1/{kind}/{i}/origin", headers=H, json=body)
        assert r.status_code == code
        return r.json()
    put("folders", folders["Werkstatt"], author="Ich", license="CC BY")
    assert get("defekt.3mf")["author"] == "kim" and get("mw.3mf")["author"] == "M&M"
    stl_id = find(c, q="teil 10")[0]["id"]
    o = c.get(f"/api/v1/files/{stl_id}/origin").json()
    assert (o["author"], o["license"]["code"], o["folder"]) == ("Ich", "CC BY", "Werkstatt")
    put("folders", folders["Herkunft"], author="Neu")
    t = get("defekt.3mf")
    assert (t["author"], t["license"]["code"]) == ("Neu", "CC BY-NC")
    o = put("files", ids["mw.3mf"], author="  Eva  ", source="https://www.example.org/a?b=1")
    assert (o["author"], o["source"], o["source_url"]) == ("Eva", "example.org", "https://www.example.org/a?b=1")
    assert "author_url" not in o and o["license"]["code"] == "CC BY-NC-ND" and o["own"]["author"] == "Eva"
    assert "source_url" not in put("files", ids["mw.3mf"], source="javascript:alert(1)")
    assert "own" not in put("files", ids["mw.3mf"]) and get("mw.3mf")["author"] == "M&M"
    scanner.scan_all()
    assert c.get(f"/api/v1/files/{stl_id}/origin").json()["author"] == "Ich"
    put("folders", ids["mw.3mf"], 404)
    assert before == {p: p.read_bytes() for p in halter.parent.rglob("*") if p.is_file()}
    db.run("UPDATE users SET role='leser'")
    put("files", ids["mw.3mf"], 403, author="x")
    assert get("mw.3mf")["can_edit"] is False


def test_makerworld(env, monkeypatch):
    from app import makerworld as mw
    c, _, halter = env
    monkeypatch.setattr(mw, "PAUSE", 0)
    mw.state.update(finished=None, error=None, running=False)
    other = halter.parent / "Stiftebecher"
    other.mkdir()
    (other / "b.f3d").write_bytes(b"x" * 500)
    size = (halter / "STL" / "Teil 10.stl").stat().st_size
    html = "<h3>Info &amp; mehr</h3><p>Ein <strong>guter </strong>Halter_1<br>Zeile<a href='https://e.org/a(b)'>Link</a></p><ul><li>eins<ul><li>zwei</li></ul></li></ul><p><script>alert(1)</script><a href='javascript:x'>böse</a></p>"
    data = {1: ("Ganz anderer Titel", [{"modelName": "Teil 10.stl", "modelSize": size}]), 2: ("Becher für Stifte", []), 3: ("Rakete", [{"modelName": "Teil 10.stl", "modelSize": 5}])}
    calls = []

    def fetch(path):
        calls.append(path)
        if path.startswith("/published/"):
            return {"total": 3, "hits": [{"id": i, "title": t, "license": "BY-NC", "userLastUpdateTime": "x", "downloadCount": 7, "designCreator": {"name": "Eva"}} for i, (t, _) in data.items()]}
        i = int(path.rsplit("/", 1)[1])
        return {"id": i, "title": data[i][0], "license": "BY-NC", "createTime": "2026-01-02T03:04:05Z", "summary": html, "tags": ["a"],
                "designCreator": {"uid": 4711, "name": "Eva"}, "designExtension": {"model_files": data[i][1], "design_pictures": None}}
    monkeypatch.setattr(mw, "fetch", fetch)
    scanner.scan_all()

    def put(body):
        r = c.put("/api/v1/makerworld", headers=H, json=body)
        for _ in range(100):
            if not mw.state["running"]:
                break
            time.sleep(0.05)
        return r
    assert put({"account": "@eva"}).status_code == 400 and not calls
    before = {p: p.read_bytes() for p in halter.parent.rglob("*") if p.is_file()}
    assert put({"account": "https://makerworld.com/de/models/1-xy#profileId-3"}).status_code == 200
    d = c.get("/api/v1/makerworld").json()
    assert (d["uid"], d["name"], d["state"]["error"], len(d["models"])) == (4711, "Eva", None, 3)
    by = {m["id"]: m["folders"] for m in d["models"]}
    assert by[1][0]["sure"] and by[1][0]["rel"] == halter.name and not by[2][0]["sure"] and by[2][0]["rel"] == "Stiftebecher" and by[3] == []
    assert before == {p: p.read_bytes() for p in halter.parent.rglob("*") if p.is_file()}
    pub = c.get("/api/v1/entries?projects=true&published=true").json()
    assert [e["name"] for e in pub["entries"]] == [halter.name] and pub["entries"][0]["published"] and pub["makerworld"]
    assert halter.name not in [e["name"] for e in c.get("/api/v1/entries?projects=true&published=false").json()["entries"]]
    # Name statt Nummer: gilt, wenn er zum Konto in den eigenen Projekten gehört
    monkeypatch.setattr(mw, "guess_account", lambda: "4711")
    for text in ("Eva", "@eva", "https://makerworld.com/de/@Eva/upload"):
        assert mw.resolve(text) == (4711, "Eva")
    with pytest.raises(mw.Refused):
        mw.resolve("jemand")
    mw.state.update(running=True, done=2, total=3)
    f = c.get(f"/api/v1/folders/{by[2][0]['id']}").json()["makerworld"]
    assert (f["running"], f["done"], f["total"]) == (True, 2, 3)
    mw.state["running"] = False
    # zweiter Lauf fragt nur noch die Liste ab
    calls.clear()
    mw.sync()
    assert len(calls) == 1
    # bestätigen, Beschreibung anlegen, nie überschreiben
    oid, hid = by[2][0]["id"], by[1][0]["id"]
    assert c.put(f"/api/v1/folders/{oid}/makerworld", headers=H, json={"model": 2}).json()["models"][0]["title"] == "Becher für Stifte"
    assert c.post(f"/api/v1/folders/{oid}/makerworld/description", headers=H).status_code == 200
    text = (other / db.settings()["desc_name"]).read_text("utf-8")
    assert "# Becher für Stifte" in text and "Ein **guter** Halter\\_1" in text and "(https://e.org/a%28b%29)" in text and "\n    - zwei" in text
    assert "javascript" not in text and "02.01.2026" in text
    assert c.post(f"/api/v1/folders/{hid}/makerworld/description", headers=H).status_code == 409
    assert c.get(f"/api/v1/folders/{oid}/origin").json()["author"] == "Eva"
    # automatisch: vorhandene bleiben, gelöschte kommen nicht wieder
    old = (halter / "README.md").read_bytes()
    third = halter.parent / "Dose"
    third.mkdir()
    (third / "dose.f3d").write_bytes(b"y" * 900)
    data[3] = ("Rakete", [{"modelName": "dose.f3d", "modelSize": 900}])
    db.run("DELETE FROM mw_models WHERE id=3")
    scanner.scan_all()
    put({"account": "4711", "auto_md": True})
    md = third / db.settings()["desc_name"]
    assert md.exists() and (halter / "README.md").read_bytes() == old and mw.state["written"] == 1
    md.unlink()
    scanner.scan_all()
    mw.sync(main.add_description)
    assert not md.exists()
    # Zuordnung lösen hält auch nach dem nächsten Abgleich
    assert c.put(f"/api/v1/folders/{hid}/makerworld", headers=H, json={"model": 1, "link": False}).json()["models"] == []
    mw.sync()
    assert c.get(f"/api/v1/folders/{hid}").json()["makerworld"]["models"] == []

    def refuse(path):
        raise mw.Refused("mw_abgelehnt")
    monkeypatch.setattr(mw, "fetch", refuse)
    mw.sync()
    assert mw.state["error"] == "mw_abgelehnt" and len(c.get("/api/v1/makerworld").json()["models"]) == 3
    assert put({"account": ""}).json()["models"] == [] and c.get(f"/api/v1/folders/{hid}").json()["makerworld"] is None


def test_login_limit(env):
    c, *_ = env
    c.cookies.clear()
    codes = [c.post("/api/v1/login", json={"name": "Tom", "password": "falsch"}).status_code for _ in range(9)]
    assert codes == [401] * 8 + [429]


def test_paths(env):
    c, root, halter = env
    assert c.get("/api/v1/fs", params={"path": str(root.parent)}).status_code == 400
    assert c.post("/api/v1/libraries", headers=H, json={"name": "x", "path": str(root / "..")}).status_code == 400
    assert c.get("/..%2f..%2frequirements.txt").status_code == 404
    assert c.get("/api/nix").status_code == 404


def test_3mf_objects_and_broken_indices(tmp_path):
    p = tmp_path / "a.3mf"
    ns = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    corners = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]

    def load(*objects, build='<item objectid="1"/>'):
        xml = "".join(f'<object id="{i}"><mesh><vertices>' + "".join(
            f'<vertex x="{x * i}" y="{y * i}" z="{z * i}"/>\n' for x, y, z in v) + "</vertices><triangles>" + "".join(
            '<triangle v1="%d" v2="%d" v3="%d"/>\n' % f for f in t) + "</triangles></mesh></object>"
            for i, (v, t) in enumerate(objects, 1))
        xml += '<object id="9"><components><component objectid="1"/><component objectid="2" transform="1 0 0 0 1 0 0 0 1 5 0 0"/></components></object>'
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("3D/3dmodel.model", f'<model xmlns="{ns}"><resources>{xml}</resources><build>{build}</build></model>')
        return mesh.load_3mf(p)

    # Jedes Objekt behält seine eigenen Ecken und Dreiecke
    t = load((corners, [(0, 1, 2), (0, 1, 3)]), (corners, [(1, 2, 3)]), build='<item objectid="9"/>')
    assert t.tolist() == [[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 0], [1, 0, 0], [0, 0, 1]],
                          [[7, 0, 0], [5, 2, 0], [5, 0, 2]]]
    for v, bad in ((corners, 9), (corners, -1), (corners, 3_000_000_000), ([], 2)):
        with pytest.raises(mesh.MeshError, match="Ungültige Flächen"):
            load((v, [(0, 1, bad)]))


def test_ascii_stl_obj_gcode_simplify(tmp_path):
    a = tmp_path / "a.stl"
    a.write_text("solid x\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join(
        "vertex %g %g %g\n" % tuple(v) for v in t) + "endloop\nendfacet\n" for t in cube()) + "endsolid")
    assert mesh.volume(mesh.load(a, ".stl")) == pytest.approx(1000)
    o = tmp_path / "a.obj"
    o.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1/1 2/2 3/3 4/4\n")
    assert len(mesh.load(o, ".obj")) == 2
    g = tmp_path / "a.gcode"
    g.write_text("G90\nM83\nG1 X0 Y0 Z0.2\nG1 X10 E1\nG1 X20\nG2 X30 Y0 I5 J0 E1 ; Bogen\n")
    s = mesh.load_gcode(g)
    assert s[0].tolist() == pytest.approx([0, 0, .2, 10, 0, .2]) and s[:, 4].max() == pytest.approx(5, abs=.1)
    n = 220
    x, y = np.meshgrid(np.arange(n), np.arange(n))
    p = np.stack([x, y, np.sin(x / 9) * 5], -1).astype(np.float32)
    t = np.concatenate([np.stack([p[:-1, :-1], p[:-1, 1:], p[1:, 1:]], 2).reshape(-1, 3, 3),
                        np.stack([p[:-1, :-1], p[1:, 1:], p[1:, :-1]], 2).reshape(-1, 3, 3)])
    r = mesh.simplify(t)
    assert 5000 < len(r) <= mesh.PREVIEW_TRIS
    # Oberfläche bleibt auf der Vorlage: höchstens 0,05 mm Abweichung an den Eckpunkten
    q = r.reshape(-1, 3)
    assert np.abs(q[:, 2] - np.sin(q[:, 0] / 9) * 5).max() < .05
    # zwei Wände im Abstand von 0,5 mm verschmelzen nicht
    wall = mesh.simplify(np.concatenate([t * [1, 1, 0], t * [1, 1, 0] + [0, 0, .5]]).astype(np.float32))
    assert set(np.round(wall[:, :, 2].ravel(), 2)) == {0, .5}
    # lose Dreiecke ohne gemeinsame Kanten
    loose = np.random.default_rng(1).random((200_000, 3, 3), np.float32)
    assert 0 < len(mesh.simplify(loose)) <= 4 * mesh.PREVIEW_TRIS


def test_tags_and_printed(env):
    c, root, halter = env
    p = find(c, projects=True)[0]
    teile = find(c, ext=".stl")
    ids = [p["id"], teile[0]["id"]]
    put = lambda path, **b: c.put("/api/v1/" + path, headers=H, json=b)  # noqa: E731
    r = put("tags", ids=ids, add=["#Bad, Geschenk", "bad"], remove=[])
    assert r.status_code == 200 and [e["tags"] for e in r.json()] == [["Bad", "Geschenk"]] * 2
    # andere Schreibweise ist dasselbe Schlagwort
    assert put("tags", ids=[teile[1]["id"]], add=["BAD"]).json()[0]["tags"] == ["Bad"]
    assert c.get("/api/v1/tags").json() == [{"tag": "Bad", "n": 3}, {"tag": "Geschenk", "n": 2}]
    assert len(find(c, tag="bad")) == 3 and len(find(c, tag="Bad,Geschenk")) == 2 and find(c, tag="gibtsnicht") == []
    assert len(find(c, q="geschenk")) == 2
    assert put("tags", ids=ids, remove=["geschenk"]).json()[0]["tags"] == ["Bad"]
    # Eine gedruckte Datei zählt für ihr Projekt, ein gedruckter Ordner für seine Dateien
    assert [e["printed"] for e in find(c, ext=".stl")] == [False] * 3 and len(find(c, projects=True, printed=False)) == 1
    d = put("printed", ids=[teile[0]["id"]], day="2026-12-24", note=" PETG  gut ").json()[0]
    assert (d["printed"], d["printed_day"], d["printed_note"]) == (True, "2026-12-24", "PETG gut")
    q = find(c, projects=True, printed=True)[0]
    assert q["printed"] and not q["printed_whole"] and q["printed_day"] is None and find(c, projects=True, printed=False) == []
    assert len(find(c, ext=".stl", printed=False)) == 2
    put("printed", ids=[teile[0]["id"]], printed=False)
    put("printed", ids=[p["id"]])
    assert all(e["printed_whole"] for e in find(c, ext=".stl", printed=True)) and len(find(c, ext=".stl", printed=True)) == 3
    assert find(c, projects=True)[0]["printed_day"] == ""
    # bleibt nach neuem Einlesen; falsche Eingaben werden abgelehnt
    scanner.scan_all()
    assert find(c, projects=True)[0]["printed"] and len(find(c, tag="bad")) == 3
    assert put("printed", ids=ids, day="2026-02-31").status_code == 400
    assert put("printed", ids=ids, day="gestern").status_code == 422
    assert put("tags", ids=[99999], add=["x"]).status_code == 404
    assert put("tags", ids=[c.get("/api/v1/folders").json()[0]["id"]], add=["x"]).status_code == 400
    c.post("/api/v1/users", headers=H, json={"name": "Lea", "password": PW, "role": "leser"})
    with TestClient(main.app) as leser:
        leser.post("/api/v1/login", json={"name": "Lea", "password": PW})
        for path in ("tags", "printed"):
            assert leser.put("/api/v1/" + path, headers=H, json={"ids": ids}).status_code == 403


def test_marks_do_not_leak_to_similar_names(env):
    c, root, _ = env
    for n in ("Box", "Box 2", "Box_2", "BoxX2"):
        (root / "Leer" / n).mkdir()
        (root / "Leer" / n / "a.stl").write_bytes(stl(cube(3)))
    scanner.scan_all()
    by = {e["name"]: e for e in find(c, projects=True)}
    c.put("/api/v1/printed", headers=H, json={"ids": [by["Box"]["id"]]})
    c.put("/api/v1/printed", headers=H, json={"ids": [by["Box_2"]["id"]]})
    assert {e["name"] for e in find(c, projects=True, printed=True)} == {"Box", "Box_2"}


def test_duplicates(env, monkeypatch):
    from app import dupes
    c, root, halter = env
    stop = threading.Event()
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    dupes.prepare(stop)
    d = c.get("/api/v1/duplicates").json()
    assert (d["groups"], d["files"], d["bytes"]) == (1, 1, len(stl(cube())))
    assert sorted(e["name"] for e in d["items"][0]["entries"]) == ["Teil 10.stl", "Teil 2.stl"]
    a, b = d["items"][0]["entries"]
    assert [x["id"] for x in c.get(f"/api/v1/files/{a['id']}/duplicates").json()] == [b["id"]]
    # gleiche Größe, anderer Inhalt
    (root / "Leer" / "x.stl").write_bytes(stl(cube(11)))
    # Kopie in einer anderen Bibliothek
    (root / "Leer" / "kopie (1).stl").write_bytes(stl(cube()))
    scanner.scan_all()
    dupes.prepare(stop)
    assert c.get("/api/v1/duplicates").json()["items"][0]["count"] == 3
    # derselbe Speicherplatz unter zwei Namen ist keine Kopie
    os.link(root / "Leer" / "x.stl", root / "Leer" / "x2.stl")
    scanner.scan_all()
    dupes.prepare(stop)
    assert c.get("/api/v1/duplicates").json()["groups"] == 1
    # geändert oder gelöscht: gehört nicht mehr dazu, auch bevor neu verglichen wurde
    (root / "Leer" / "kopie (1).stl").write_bytes(stl(cube(12)))
    (halter / "STL" / "Teil 2.stl").unlink()
    scanner.scan_all()
    assert c.get("/api/v1/duplicates").json()["groups"] == 0
    # schon Geprüftes wird nicht noch einmal gelesen
    dupes.prepare(stop)
    monkeypatch.setattr(dupes, "_read", lambda p: pytest.fail("unnötig gelesen"))
    dupes.prepare(stop)
    assert all(p.read_bytes() == raw for p, raw in before.items() if p.exists())


def test_description_of_foreign_model(env, monkeypatch):
    from app import makerworld as mw
    c, root, _ = env
    design = {"id": 77, "modelId": "US00aa", "title": "Tolle  Box", "license": "BY-NC", "createTime": "2026-01-02T10:00:00Z",
              "summary": "<p>Mit <b>Deckel</b></p><script>x</script>", "designCreator": {"name": "Eva*"}}
    calls = []

    def fetch(path):
        calls.append(path)
        if path in ("/design/77", "/design/78"):
            return {**design, "id": int(path[-2:]), "modelId": "US00aa" if path.endswith("77") else "US00bb"}
        if path == "/published/4711/design?limit=100&offset=0":
            return {"total": 101, "hits": [{"id": 78, "title": "Tolle Box", "instances": [{"profileId": 5}]}]}
        if path == "/published/4711/design?limit=100&offset=100":
            return {"total": 101, "hits": [{"id": 77, "title": "Neuer Name", "instances": [{"profileId": 9}, {"profileId": 6}]}]}
        raise mw.Refused("mw_unbekannt")
    monkeypatch.setattr(mw, "fetch", fetch)
    monkeypatch.setattr(mw, "PAUSE", 0)

    def threemf(path, key="US00aa", profile="6"):
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("3D/3dmodel.model", '<model><metadata name="DesignerUserId">4711</metadata><metadata name="Title">Tolle Box</metadata>'
                       f'<metadata name="DesignModelId">{key}</metadata><metadata name="DesignProfileId">{profile}</metadata></model>')

    def header(n):
        return f"MW 1.0 {n} 5 2026".encode().ljust(80, b" ") + stl(cube())[80:]
    for name in ("A", "B", "C", "D", "E"):
        (root / "Leer" / name).mkdir()
    (root / "Leer" / "A" / "a.stl").write_bytes(header(77))
    threemf(root / "Leer" / "B" / "b.3mf")
    (root / "Leer" / "C" / "a.stl").write_bytes(header(77))
    (root / "Leer" / "C" / "b.stl").write_bytes(header(78))
    (root / "Leer" / "D" / "a.stl").write_bytes(stl(cube()))
    threemf(root / "Leer" / "E" / "e.3mf", profile="0")
    scanner.scan_all()
    by = {e["name"]: e["id"] for e in find(c, projects=True)}
    get = lambda n, link="": c.post(f"/api/v1/folders/{by[n]}/makerworld/fetch", headers=H, json={"link": link})  # noqa: E731
    r = get("A")
    assert r.status_code == 200, r.text
    text = r.json()["text"]
    assert text.startswith("# Tolle Box") and "Mit **Deckel**" in text and "models/77>" in text
    assert "Urheber: Eva\\*" in text and "Lizenz: BY-NC" in text and "<script" not in r.json()["html"]
    assert (root / "Leer" / "A" / "Beschreibung.md").exists()
    assert get("A").status_code == 409
    # 3MF: über das Druckprofil gefunden, auch wenn das Modell inzwischen anders heißt
    assert "models/77>" in get("B").json()["text"]
    assert get("C").json()["detail"] == "mw_mehrere" and get("D").json()["detail"] == "mw_ohne_nummer"
    # ohne Profil zählt der Titel nur, wenn auch die Kennung stimmt
    assert get("E").json()["detail"] == "mw_ohne_nummer"
    assert get("D", "https://example.com/models/77").json()["detail"] == "mw_link"
    n = len(calls)
    assert get("D", "https://makerworld.com/de/models/78-box?from=x#profileId-1").status_code == 200
    assert calls[n:] == ["/design/78"] and not (root / "Leer" / "C" / "Beschreibung.md").exists()


def test_print_filter(env):
    c, root, halter = env
    project(halter / "kurz.gcode.3mf", PLATE.replace("1801", "3600").replace("PETG", "PLA"), gcode=True)
    lang = root / "Werkstatt" / "Lang"
    lang.mkdir()
    (lang / "Lang.gcode").write_text("; estimated printing time (normal mode) = 3h 0m 0s\n; filament_type = PETG\nG1 X1 Y1 E1\n")
    (lang / "Ohne.gcode").write_text("G1 X1 Y1 E1")
    scanner.scan_all()
    printinfo.prepare(threading.Event(), {r["id"]: r["path"] for r in db.all_("SELECT id,path FROM libraries")})
    names = lambda **kw: sorted(e["name"] for e in find(c, **kw))
    m = c.get("/api/v1/materials").json()
    assert m["timed"] == 2 and {"name": "PETG", "n": 1} in m["materials"]
    assert names(material="petg") == ["Lang.gcode"] == names(min_time=7200)
    assert names(max_time=3600) == ["kurz.gcode.3mf"]
    # Beides muss auf dieselbe Datei zutreffen, und Projekte zählen über ihre Dateien
    assert names(material="PETG", max_time=3600) == []
    assert names(material="PETG", projects=True) == ["Lang"]
    assert names(max_time=3600, projects=True) == ["Halter für Größe 2"]
    assert names(material="' OR 1=1") == []
    # In einem Ordner zählen nur seine eigenen Dateien, auch aus Unterordnern
    ids = {e["rel"]: e["id"] for e in db.all_("SELECT id,rel FROM entries WHERE is_dir=1")}
    inside = lambda rel: c.get("/api/v1/materials", params={"under": ids[rel]}).json()
    assert inside("Lang") == {"materials": [{"name": "PETG", "n": 1}], "timed": 1}
    assert inside("") == m
    assert names(max_time=3600, under=ids["Lang"]) == []
    assert names(material="PETG", under=ids[""]) == ["Lang.gcode"]
    assert c.get("/api/v1/materials", params={"under": 999999}).status_code == 404


def test_hanging_files_are_skipped(env, monkeypatch):
    """Dateien, die nur in der Cloud liegen, können hängen oder EDEADLK melden: der Rest wird trotzdem eingelesen."""
    c, root, halter = env
    monkeypatch.setattr(patience, "WAIT", 0.3)
    monkeypatch.setattr(patience, "SHORT", 0.1)
    hang, new = threading.Event(), halter / "neu.stl"
    new.write_bytes(stl(cube()))
    c.put(f"/api/v1/favorites/{find(c, q='teil 2.stl')[0]['id']}", headers=H)
    real = os.scandir

    class Entry:
        def __init__(self, e):
            self.e, self.name = e, e.name

        def __getattr__(self, k):
            return getattr(self.e, k)

        def stat(self, **kw):
            if self.name == "Teil 2.stl":
                hang.wait(20)
            if self.name == "kaputt.stl":
                raise OSError(35, "Resource deadlock avoided")
            return self.e.stat(**kw)

    class Dir:
        def __init__(self, p):
            self.it = real(p)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.it.close()

        def __iter__(self):
            return self

        def __next__(self):
            return Entry(next(self.it))
    monkeypatch.setattr(scanner.os, "scandir", Dir)
    try:
        for limit in (3, 0.25):  # beim zweiten Mal wird auf die hängende Datei nicht mehr gewartet
            start = time.monotonic()
            scanner.scan_all()
            assert time.monotonic() - start < limit
            assert find(c, q="neu.stl") and find(c, favorites=True)
            s = c.get("/api/v1/scan").json()
            assert s["skipped"] == 2
            assert {(w["path"].rsplit("/", 1)[1], w["stuck"]) for w in s["warnings"]} == {("Teil 2.stl", True), ("kaputt.stl", False)}
    finally:
        hang.set()
    monkeypatch.setattr(scanner.os, "scandir", real)
    time.sleep(0.1)
    scanner.scan_all()
    assert c.get("/api/v1/scan").json()["skipped"] == 0


def test_hanging_and_broken_folder(env, monkeypatch):
    c, root, halter = env
    monkeypatch.setattr(patience, "WAIT", 0.2)
    hang, real, werk = threading.Event(), os.scandir, str(root / "Werkstatt")
    before = len(find(c, per_page=200))

    def slow(p):
        if str(p) == werk:
            hang.wait(20)
        return real(p)
    monkeypatch.setattr(scanner.os, "scandir", slow)
    try:
        scanner.scan_all()
        libs = {r["name"]: r["status"] for r in c.get("/api/v1/folders").json()}
        assert libs == {"Leer": "ok", "Werkstatt": "fehlt"} and len(find(c, per_page=200)) == before
    finally:
        hang.set()


def test_read_error_is_not_damage(env, monkeypatch):
    c, root, halter = env
    s = find(c, q="teil 2.stl")[0]
    url = f"/api/v1/files/{s['id']}/thumb"

    def broken(path):
        raise OSError(35, "Resource deadlock avoided")
    real = patience._first_byte
    monkeypatch.setattr(patience, "_first_byte", broken)
    assert "nicht erreichbar" in c.get(url).json()["detail"]
    previews.prepare(threading.Event())
    assert not list(previews.cache_dir().glob("*.err"))
    assert "Werkstatt/Halter für Größe 2/STL/Teil 2.stl" in [w["path"] for w in c.get("/api/v1/scan").json()["warnings"]]
    monkeypatch.setattr(patience, "_first_byte", real)
    # Eine Datei, die 1.9.1 zu Unrecht als beschädigt gemerkt hat, bekommt eine neue Chance
    err = previews.cache_dir() / f"{s['id']}_{s['stamp']}_{s['size']}_{previews.PREVIEW}.err"
    err.write_text(previews.DAMAGED, "utf-8")
    assert c.get(url).status_code == 415
    previews.cleanup()
    assert c.get(url).status_code == 200
    k = find(c, q="kaputt.stl")[0]["id"]
    assert c.get(f"/api/v1/files/{k}/thumb").status_code == 415 and list(previews.cache_dir().glob(f"{k}_*.err"))


def test_description_read_error_keeps_text(env, monkeypatch):
    c, root, halter = env
    (halter / "README.md").write_text("Neuer Text mit Zahnrad", "utf-8")
    os.utime(halter / "README.md", (1, 1))
    real = scanner._read

    def broken(path, limit):
        raise OSError(35, "Resource deadlock avoided")
    monkeypatch.setattr(scanner, "_read", broken)
    scanner.scan_all()
    assert find(c, q="schraubendreher") and c.get("/api/v1/scan").json()["skipped"] == 1
    monkeypatch.setattr(scanner, "_read", real)
    scanner.scan_all()
    assert find(c, q="zahnrad") and not find(c, q="schraubendreher")


def test_rename_notice_only_for_existing_users(env):
    """Der Hinweis zum neuen Namen erscheint nach dem Update, nicht bei neuen Installationen und neuen Benutzern."""
    c, *_ = env
    assert c.get("/api/v1/me").json()["renamed"] is False
    db.run("DELETE FROM settings WHERE key='renamed_at'")  # so sieht eine Datenbank vor dem Update aus
    db.run("UPDATE users SET created=created-60")
    db.init()
    db.init()
    assert c.get("/api/v1/me").json()["renamed"] is True and "renamed_at" not in c.get("/api/v1/settings").json()
    assert c.patch("/api/v1/me/prefs", headers=H, json={"renameSeen": True}).json()["renameSeen"] is True
