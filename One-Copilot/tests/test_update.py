"""Angriffsversuche und Abläufe rund um das signierte Update."""
import io
import json
import os
import shutil
import socket
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "werkzeuge")]
import paket  # noqa: E402
import starter  # noqa: E402
from app import auth, db, main, update  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

H = {"x-notiz-copilot": "1"}
KEY = Ed25519PrivateKey.generate()


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Kopie des Images mit eigenem Testschlüssel."""
    h = tmp_path / "srv"
    shutil.copytree(ROOT / "app", h / "app", ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("starter.py", "requirements.txt"):
        shutil.copy(ROOT / f, h / f)
    (h / "update_schluessel.txt").write_text(KEY.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw).hex())
    monkeypatch.setattr(starter, "HOME", h)
    return h


def version_of(home, target, version, extra=""):
    """Eine andere App-Version als Quelle für ein Paket."""
    shutil.copytree(home / "app", target / "app")
    (target / "app" / "__init__.py").write_text(f'VERSION = "{version}"\nNAME = "Notiz-Copilot"\n{extra}')
    return paket.build(KEY, target, version, starter.base())


def raw(files, key=KEY):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return starter.MARK + key.sign(starter.MARK + buf.getvalue()) + buf.getvalue()


def rejected(data):
    with pytest.raises(starter.BadPackage):
        starter.open_package(data)


def test_signature(home):
    good = paket.build(KEY, home, "9.0.0", starter.base())
    assert starter.open_package(good)[0]["version"] == "9.0.0"
    start = len(starter.MARK)
    for pos in (start, start + 63, start + 64, len(good) // 2, len(good) - 1):  # ein einziges gekipptes Bit
        rejected(good[:pos] + bytes([good[pos] ^ 1]) + good[pos + 1:])
    rejected(good[:-1])
    rejected(good + b"x")
    rejected(paket.build(Ed25519PrivateKey.generate(), home, "9.0.0", starter.base()))
    rejected(b"")
    rejected(starter.MARK + bytes(64))
    rejected(b"PK" + good)
    rejected(starter.MARK + bytes(starter.MAX_PACKAGE))
    rejected(raw({"info.json": '{"version":"x"}'}))
    rejected(raw({"info.json": "[]"}))
    rejected(raw({"a": "b"}))


def test_paths_stay_inside(home, tmp_path):
    info = json.dumps({"version": "9.0.0", "base": starter.base()})
    for bad in ("app/../../boese.py", "app\\..\\boese.py", "app/C:/boese.py"):
        box = starter.open_package(raw({"info.json": info, bad: "x"}))[1]
        # zipfile wandelt unter Windows \ in / um, deshalb den Namen direkt setzen
        box.infolist()[1].filename = bad
        with pytest.raises(starter.BadPackage):
            starter.unpack(box, tmp_path / "ziel")
    box = starter.open_package(raw({"info.json": info, "starter.py": "x", "/etc/x": "x", "app/ok.py": "x"}))[1]
    starter.unpack(box, tmp_path / "ziel")
    assert [p.name for p in (tmp_path / "ziel").rglob("*") if p.is_file()] == ["ok.py"]


def test_starter_refuses(home, tmp_path):
    st = starter.Starter(tmp_path, 1)
    st.dir.mkdir()
    here = starter.image_version()
    for v, base in ((here, starter.base()), ("0.0.1", starter.base()), ("9.0.0", "anderes-image")):
        (st.dir / "aktuell.paket").write_bytes(paket.build(KEY, home, v, base))
        assert st.prepare("aktuell.paket") is None


@pytest.fixture
def c(home, tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path / "data")
    (tmp_path / "updates").mkdir()
    monkeypatch.setattr(update, "SOURCE", str(tmp_path / "updates"))
    monkeypatch.setenv("NOTIZ_STARTER", "1")
    monkeypatch.setattr(update, "restart", lambda: None)
    update._seen.update(latest=None, fits=False, checked=0, error=None)
    auth._fails.clear()
    with TestClient(main.app, headers=H) as client:
        client.post("/api/v1/setup", json={"name": "Anna", "password": "nur-ein-testwert"})
        yield client


def test_page_and_start(c, home, tmp_path):
    box, staged = tmp_path / "updates" / "notiz-copilot.paket", tmp_path / "data" / "update" / "neu.paket"

    def start():
        r = c.post("/api/v1/update")
        return r.json().get("detail") or r.json()

    assert start() == "update_keins"
    box.write_bytes(b"boese")
    assert start() == "update_ungueltig"
    box.write_bytes(paket.build(KEY, home, "0.0.1", starter.base()))
    assert start() == "update_keins"
    box.write_bytes(paket.build(KEY, home, "9.0.0", "anderes"))
    assert start() == "update_image" and not staged.exists()
    good = paket.build(KEY, home, "9.0.0", starter.base())
    box.write_bytes(good)
    assert start() == {"version": "9.0.0"} and staged.read_bytes() == good
    assert len(list((tmp_path / "data" / "sicherung").glob("*.db"))) == 1
    info = c.get("/api/v1/update").json()
    assert info["newer"] and info["fits"] and info["latest"] == "9.0.0"


def test_only_admins(c):
    c.post("/api/v1/users", json={"name": "Bert", "password": "nur-ein-testwert"})
    tok = c.post("/api/v1/tokens", json={"name": "x", "scope": "schreiben"}).json()["token"]
    assert c.post("/api/v1/update", headers={"x-notiz-copilot": "0"}).status_code == 403
    c.post("/api/v1/login", json={"name": "Bert", "password": "nur-ein-testwert"})
    assert c.get("/api/v1/update").status_code == c.post("/api/v1/update").status_code == 403
    c.cookies.clear()
    assert c.post("/api/v1/update").status_code == 401
    assert c.post("/api/v1/update", headers={"authorization": "Bearer " + tok}).status_code == 403


def test_only_https(monkeypatch):
    for url in ("http://a.de/x", "file:///etc/passwd", "ftp://a.de/x"):
        monkeypatch.setattr(update, "SOURCE", url)
        with pytest.raises(OSError):
            update.fetch()
    with pytest.raises(OSError):
        update.HttpsOnly().redirect_request(None, None, 302, "", {}, "http://a.de")


@pytest.mark.skipif(os.name == "nt", reason="Signale wie im Container gibt es nur unter Linux")
def test_whole_way(home, tmp_path, monkeypatch):
    """Echter Starter: Grundversion, gutes Update, kaputtes Update, untergeschobenes Paket."""
    monkeypatch.setattr(starter, "PATIENCE", 15)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    st = starter.Starter(tmp_path / "data", port, "127.0.0.1")
    st.dir.mkdir(parents=True)
    monkeypatch.setattr(starter.signal, "signal", lambda *_: None)  # geht nur im Haupt-Thread
    runner = threading.Thread(target=st.loop, daemon=True)
    runner.start()

    def running(version, seconds=25):
        end = time.time() + seconds
        while time.time() < end:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/status", timeout=2) as r:
                    if json.load(r)["version"] == version:
                        return True
            except OSError:
                pass
            time.sleep(0.1)
        return False

    def put(data, name="neu.paket"):
        (st.dir / name).write_bytes(data)
        st.child.terminate()  # so beendet sich auch die App nach POST /update

    def result():
        end = time.time() + 20
        while (st.dir / "neu.paket").exists() and time.time() < end:
            time.sleep(0.1)
        time.sleep(0.2)
        return json.loads((st.dir / "ergebnis.json").read_text())["state"]

    try:
        assert running(starter.image_version())
        put(version_of(home, tmp_path / "gut", "9.1.0"))
        assert running("9.1.0") and result() == "fertig"
        put(version_of(home, tmp_path / "kaputt", "9.2.0", "raise SystemExit(3)\n"))
        assert result() == "fehler" and running("9.1.0")
        put(b"untergeschoben", "aktuell.paket")
        assert running(starter.image_version())
    finally:
        st.stop()
        runner.join(15)
    assert not runner.is_alive()
