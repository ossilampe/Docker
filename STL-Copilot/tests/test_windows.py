"""Betrieb als Windows-Programm: Zugang ohne Anmeldung, Schutz vor fremden Seiten, Ordnerauswahl, Update-Hinweis."""
import asyncio
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import auth, db, desktop, main, previews, scanner, update  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

H = {"x-stl-copilot": "1"}
BASE = "http://127.0.0.1:47815"
windows = pytest.mark.skipif(os.name != "nt", reason="nur unter Windows")


@pytest.fixture
def pc(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path / "data")
    monkeypatch.setattr(db, "DEFAULTS", dict(db.DEFAULTS))
    monkeypatch.setattr(main, "LIB_ROOT", tmp_path / "-")
    monkeypatch.setattr(main, "NAS_ROOT", tmp_path / "-")
    monkeypatch.setattr(scanner, "loop", lambda stop: None)
    monkeypatch.setattr(desktop, "active", False)
    desktop._keys.clear()
    desktop.activate()
    with TestClient(desktop.Guard(main.app, 47815), base_url=BASE) as c:
        yield c


def enter(c):
    r = c.get("/start", params={"key": desktop.new_key()}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    return r


def test_key_opens_once(pc):
    st = pc.get("/api/v1/status").json()
    assert st["desktop"] and not st["setup"]  # niemand kann die Ersteinrichtung übernehmen
    assert pc.get("/api/v1/me").status_code == 401
    assert "set-cookie" not in pc.get("/start?key=falsch", follow_redirects=False).headers
    key = desktop.new_key()
    cookie = pc.get("/start", params={"key": key}, follow_redirects=False).headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert pc.get("/api/v1/me").json()["role"] == "admin"
    pc.cookies.clear()
    pc.get("/start", params={"key": key})
    assert pc.get("/api/v1/me").status_code == 401
    enter(pc)
    enter(pc)
    assert len(db.all_("SELECT * FROM users")) == 1


def test_key_expires(pc, monkeypatch):
    key = desktop.new_key()
    now = time.time()
    monkeypatch.setattr(desktop.time, "time", lambda: now + desktop.KEY_SECONDS + 1)
    assert not desktop.use_key(key)


def test_foreign_pages_are_refused(pc):
    enter(pc)
    ok = lambda **heads: pc.get("/api/v1/me", headers=heads).status_code
    assert ok() == 200 and ok(**{"sec-fetch-site": "same-origin"}) == 200 and ok(origin=BASE) == 200
    for host in ("evil.example:47815", "127.0.0.1", "127.0.0.1:80", "localhost:47815", "127.0.0.1:47815.evil.example"):
        assert ok(host=host) == 403, host
    for site in ("cross-site", "same-site"):
        assert ok(**{"sec-fetch-site": site}) == 403
        assert pc.get("/start", params={"key": desktop.new_key()}, headers={"sec-fetch-site": site}).status_code == 403
    for origin in ("https://evil.example", "null", "http://127.0.0.1:3000"):
        assert ok(origin=origin) == 403
    # ändernde Aufrufe brauchen weiterhin den eigenen Header
    assert pc.post("/api/v1/scan").status_code == 403 and pc.post("/api/v1/scan", headers=H).status_code == 200


def test_websocket_is_ignored():
    async def never(*_):
        raise AssertionError
    asyncio.run(desktop.Guard(never, 1)({"type": "websocket", "headers": []}, never, never))


def test_docker_has_no_shortcut(tmp_path, monkeypatch):
    """Ohne activate() gibt es weder Schlüssel noch Link-Öffner, und kein Teil der App schaltet es selbst ein."""
    monkeypatch.setattr(db, "DATA", tmp_path / "data")
    monkeypatch.setattr(scanner, "loop", lambda stop: None)
    monkeypatch.setattr(desktop, "open_link", lambda url: pytest.fail("darf nicht laufen"))
    assert not desktop.active
    with TestClient(main.app) as c:
        st = c.get("/api/v1/status").json()
        assert st["setup"] and not st["desktop"]
        assert c.get("/start", params={"key": desktop.new_key()}).status_code == 404
        assert c.get("/api/v1/me").status_code == 401
        c.post("/api/v1/setup", json={"name": "Tom", "password": "nur-ein-testwert"})
        assert c.post("/api/v1/open-link", json={"url": "https://example.org"}, headers=H).status_code == 404
        assert c.post("/api/v1/libraries", json={"name": "x", "path": str(tmp_path)}, headers=H).status_code == 400
    root = Path(main.__file__).parent
    assert not [f.name for f in root.glob("*.py") if re.search(r"desktop\.(activate\(|active\s*=[^=])", f.read_text("utf-8"))]


def test_open_link(pc, monkeypatch):
    seen = []
    monkeypatch.setattr(desktop, "open_link", seen.append)
    go = lambda url: pc.post("/api/v1/open-link", json={"url": url}, headers=H).status_code
    assert go("https://example.org") == 401
    enter(pc)
    assert go("https://example.org/a?b=c") == 200 and go("mailto:a@example.org?subject=x") == 200
    for bad in ("file:///C:/Windows/notepad.exe", "C:\\Windows\\notepad.exe", "notepad", "\\\\nas\\x.exe", "javascript:1",
                "https://a b", 'https://a"b', "ms-settings:"):
        assert go(bad) == 422, bad
    assert seen == ["https://example.org/a?b=c", "mailto:a@example.org?subject=x"]


@windows
def test_folder_choice(pc, tmp_path):
    enter(pc)
    top = pc.get("/api/v1/fs").json()
    c = os.environ["SystemDrive"].upper()
    assert not top["choose"] and c + "\\" in [d["path"] for d in top["dirs"]]
    lib = tmp_path / "Meine Drucke"
    for d in ("Teil 10", "Teil 2", ".geheim"):
        (lib / d).mkdir(parents=True)
    (lib / "versteckt").mkdir()
    subprocess.run(["attrib", "+h", str(lib / "versteckt")], check=True)
    (lib / "Teil 2" / "a.stl").write_bytes(b"x")
    d = pc.get("/api/v1/fs", params={"path": str(lib)}).json()
    assert [x["name"] for x in d["dirs"]] == ["Teil 2", "Teil 10"] and d["choose"]
    assert d["parent"].lower() == str(tmp_path).lower()
    drive = pc.get("/api/v1/fs", params={"path": c + "\\"}).json()
    assert drive["parent"] == "" and not drive["choose"]
    new = lambda p: pc.post("/api/v1/libraries", json={"name": "Neu", "path": str(p)}, headers=H)
    assert new(c + "\\").json()["detail"] == "ordner_laufwerk"
    for bad in ("", "Meine Drucke", "..", "C:", "\\\\?\\C:\\Windows", "\\\\.\\C:", "\\\\nas", str(lib / "fehlt")):
        assert new(bad).status_code in (400, 422), bad
    assert new(str(lib).replace("\\", "/")).status_code == 200
    assert new(str(lib).upper()).status_code == 409
    scanner.scan_all()
    assert [e["name"] for e in pc.get("/api/v1/entries", params={"q": "a.stl"}).json()["entries"]] == ["a.stl"]


@windows
def test_junctions_are_not_followed(pc, tmp_path):
    lib = tmp_path / "lib"
    (lib / "a").mkdir(parents=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(lib / "a" / "kreis"), str(lib)], check=True, capture_output=True)
    assert scanner.children(str(lib / "a"), "a", []) == ([], [])


def test_update_points_to_setup(pc, monkeypatch):
    enter(pc)
    rel = lambda v, **x: {"tag_name": "stl-copilot-v" + v, "draft": False, "prerelease": False,
                          "assets": [{"name": f"STL-Copilot-Setup-{v}.exe", "browser_download_url": "https://evil.example"}], **x}
    monkeypatch.setattr(update, "get", lambda url: [
        rel("99.1.0"), rel("99.10.0"), rel("99.11.0", assets=[]), rel("99.12.0", draft=True),
        {**rel("99.13.0"), "tag_name": "anderes-v99.13.0"}])
    update._cache.update(latest=None, checked=0, error=False, setup=None)
    u = pc.get("/api/v1/update").json()
    assert u["newer"] and u["desktop"] and not u["helper"]
    assert u["setup"] == "https://github.com/ossilampe/Windows/releases/download/stl-copilot-v99.10.0/STL-Copilot-Setup-99.10.0.exe"
    assert pc.post("/api/v1/update", headers=H).status_code == 409
    update._cache.update(latest=None, checked=0, error=False, setup=None)


def test_stopped_jobs_are_not_remembered(tmp_path, monkeypatch):
    """Beim Beenden abgebrochene Umwandlungen dürfen nicht als „Datei beschädigt“ hängen bleiben."""
    monkeypatch.setattr(db, "DATA", tmp_path)
    db.init()
    monkeypatch.setattr(previews, "closing", threading.Event())
    monkeypatch.setattr(previews.sys, "executable", sys.executable)
    real = subprocess.Popen
    monkeypatch.setattr(previews.subprocess, "Popen",
                        lambda cmd, **k: real([sys.executable, "-c", "import time; time.sleep(60)"], **k))
    threading.Timer(1, previews.stop_jobs).start()
    (tmp_path / "a.stl").write_bytes(b"123456789")
    entry = {"id": 1, "lib": 1, "mtime": 1, "stamp": 1, "size": 9, "ext": ".stl", "kind": "mesh"}
    for _ in range(2):  # der zweite Aufruf startet gar nicht erst
        with pytest.raises(previews.TooBig):
            previews.geometry(tmp_path / "a.stl", entry)
    assert not list(previews.cache_dir().iterdir()) and not previews._running


@windows
def test_anycubic_starts_with_a_copy(pc, tmp_path, monkeypatch):
    enter(pc)
    lib, down, runs = tmp_path / "Druck", tmp_path / "Downloads", []
    lib.mkdir(), down.mkdir()
    (lib / "Würfel & Co.stl").write_bytes(b"a" * 200)
    monkeypatch.setattr(desktop, "known_folders", lambda: [{"name": "Downloads", "path": str(down), "place": "downloads"}])
    monkeypatch.setattr(desktop.subprocess, "Popen", lambda cmd, **k: runs.append(cmd))
    path = lib / "Würfel & Co.stl"
    first = desktop.open_copy(r"C:\x\AnycubicSlicerNext.exe", path, path.name)
    assert runs == [[r"C:\x\AnycubicSlicerNext.exe", str(first)]] and first.read_bytes() == path.read_bytes()
    assert desktop.open_copy("x.exe", path, path.name) == first  # unverändert: dieselbe Kopie
    first.write_bytes(b"bearbeitet")
    second = desktop.open_copy("x.exe", path, path.name)
    assert second.name == "Würfel & Co (2).stl" and first.read_bytes() == b"bearbeitet"
    assert path.read_bytes() == b"a" * 200


@windows
def test_anycubic_is_found(tmp_path, monkeypatch):
    import winreg
    exe = tmp_path / "Anycubic Slicer" / "AnycubicSlicerNext.exe"
    exe.parent.mkdir()
    value = {"v": f'"{exe}" "%1"'}

    def query(root, key):
        if root == winreg.HKEY_CURRENT_USER or not value["v"]:
            raise OSError
        return value["v"]
    monkeypatch.setattr(winreg, "QueryValue", query)
    for k in ("ProgramW6432", "ProgramFiles", "LOCALAPPDATA"):
        monkeypatch.setenv(k, str(tmp_path / "leer"))
    assert desktop.anycubic_exe() is None  # Eintrag da, Programm gelöscht
    exe.write_bytes(b"")
    assert desktop.anycubic_exe() == str(exe)
    value["v"] = f"{exe} %1"
    assert desktop.anycubic_exe() == str(exe)
    value["v"] = ""
    assert desktop.anycubic_exe() is None
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    assert desktop.anycubic_exe() == str(exe)


@windows
def test_anycubic_button(pc, tmp_path, monkeypatch):
    enter(pc)
    e, runs = {"kind": "mesh", "ext": ".stl", "name": "Teil.stl"}, []
    monkeypatch.setattr(main, "fresh", lambda eid: (e, tmp_path / e["name"]))
    monkeypatch.setattr(desktop, "open_copy", lambda *a: runs.append(a))
    monkeypatch.setattr(desktop, "anycubic_exe", lambda: None)
    press = lambda: pc.post("/api/v1/files/1/slicer", headers=H, json={"slicer": "anycubic"})
    assert press().status_code == 404 and press().json()["detail"] == "no_anycubic"
    monkeypatch.setattr(desktop, "anycubic_exe", lambda: "a.exe")
    assert press().json() == {"url": None, "open": None} and runs == [("a.exe", tmp_path / "Teil.stl", "Teil.stl")]
    e.update(kind="gcode", ext=".gcode")
    assert press().status_code == 415


@windows
def test_creality_is_found(tmp_path, monkeypatch):
    import winreg
    monkeypatch.setattr(winreg, "QueryValue", lambda *a: (_ for _ in ()).throw(OSError()))
    for k in ("ProgramW6432", "LOCALAPPDATA"):
        monkeypatch.setenv(k, str(tmp_path / "leer"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    assert desktop.creality_exe() is None
    for name in ("Creality Print 5.1", "Creality/Creality Print 7.9", "Creality/Creality Print 7.10"):
        (tmp_path / name).mkdir(parents=True)
        (tmp_path / name / "CrealityPrint.exe").write_bytes(b"")
    assert desktop.creality_exe() == str(tmp_path / "Creality" / "Creality Print 7.10" / "CrealityPrint.exe")
    own = tmp_path / "Eigene" / "Creality" / "CrealityPrint.exe"
    own.parent.mkdir(parents=True)
    own.write_bytes(b"")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "leer"))
    monkeypatch.setattr(winreg, "QueryValue", lambda root, key: f'"{own}" "%1"' if "crealityprintlink" in key else "")
    assert desktop.creality_exe() == str(own) and desktop.anycubic_exe() is None


@windows
def test_creality_button(pc, tmp_path, monkeypatch):
    enter(pc)
    e, runs = {"kind": "gcode", "ext": ".gcode", "name": "Teil.gcode"}, []
    monkeypatch.setattr(main, "fresh", lambda eid: (e, tmp_path / e["name"]))
    monkeypatch.setattr(desktop, "open_copy", lambda *a: runs.append(a))
    monkeypatch.setattr(desktop, "creality_exe", lambda: None)
    press = lambda: pc.post("/api/v1/files/1/slicer", headers=H, json={"slicer": "creality"})
    assert press().status_code == 404 and press().json()["detail"] == "no_creality"
    monkeypatch.setattr(desktop, "creality_exe", lambda: "c.exe")
    assert press().json() == {"url": None, "open": None} and runs == [("c.exe", tmp_path / "Teil.gcode", "Teil.gcode")]


@windows
def test_open_with(pc, tmp_path, monkeypatch):
    enter(pc)
    down, runs = tmp_path / "Downloads", []
    down.mkdir()
    path = tmp_path / "Teil 1.FCStd"
    path.write_bytes(b"original")
    monkeypatch.setattr(main, "fresh", lambda eid: ({"name": path.name}, path))
    monkeypatch.setattr(desktop, "known_folders", lambda: [{"name": "Downloads", "path": str(down), "place": "downloads"}])
    monkeypatch.setattr(desktop, "open_with", runs.append)
    press = lambda: pc.post("/api/v1/files/1/open", headers=H)
    assert press().json() == {"open": None}
    assert runs == [str(down / "STL-Copilot" / path.name)] and Path(runs[0]).read_bytes() == b"original"
    monkeypatch.setattr(desktop, "open_with", lambda f: (_ for _ in ()).throw(OSError()))
    assert press().status_code == 500 and press().json()["detail"] == "open_with"
