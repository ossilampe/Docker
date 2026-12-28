"""Neue Versionen erkennen und installieren.

Der Webserver selbst hat keinen Zugriff auf Docker. Dafür gibt es einen zweiten, kleinen Container aus demselben
Image ("python -m app.update"). Beide reden über einen Socket im Datenordner, und der Helfer kennt nur zwei
Befehle: "status" und "start". Das Austauschen der Container übernimmt Watchtower, das nur für diesen einen
Lauf gestartet wird und nur Container mit dem Bereich "stl-copilot" anfasst.
"""
import http.client
import json
import logging
import os
import re
import socket
import threading
import time
import urllib.parse
import urllib.request

from . import VERSION, db, desktop

log = logging.getLogger("stl-copilot.update")
IMAGE = "ossilampe/stl-copilot"
WATCHTOWER = ("nickfedor/watchtower", "1.24.3")
RUN = "stl-copilot-update-lauf"
DOCKER = "/var/run/docker.sock"
CHECK = os.environ.get("UPDATE_CHECK", "1") != "0"
DAY = 86400
REPO = "ossilampe/Windows"  # dort liegen die Setup-Dateien
_cache = {"setup": None, "latest": None, "checked": 0, "error": False}
_lock = threading.Lock()


# ---------------------------------------------------------------- Webserver
def number(text):
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(map(int, m.groups())) if m else None


def get(url, **head):
    with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=8) as r:
        return json.loads(r.read(5_000_000))


def fetch_setups():
    """Windows: alle veröffentlichten Versionen, an denen eine Setup-Datei hängt, mit ihrer Adresse."""
    out = {}
    for rel in get(f"https://api.github.com/repos/{REPO}/releases?per_page=100"):
        v = rel["tag_name"].removeprefix("stl-copilot-v")
        name = f"STL-Copilot-Setup-{v}.exe"
        if number(v) and not rel["draft"] and not rel["prerelease"] and any(a["name"] == name for a in rel["assets"]):
            out[v] = f"https://github.com/{REPO}/releases/download/{rel['tag_name']}/{name}"
    return out


def fetch_tags():
    token = get(f"https://ghcr.io/token?scope=repository:{IMAGE}:pull")["token"]
    return get(f"https://ghcr.io/v2/{IMAGE}/tags/list?n=1000", Authorization="Bearer " + token)["tags"]


def latest(force=False):
    """Höchste veröffentlichte Version, höchstens einmal am Tag neu abgefragt."""
    with _lock:
        age = time.time() - _cache["checked"]
        if CHECK and (age > DAY or (force and age > 10)):
            try:
                found = fetch_setups() if desktop.active else fetch_tags()
                best = max(filter(number, found), key=number, default=None)
                _cache.update(latest=best, setup=found[best] if desktop.active and best else None, error=False)
            except Exception as err:
                log.warning("Versionsabfrage fehlgeschlagen: %r", err)
                _cache["error"] = True
            _cache["checked"] = int(time.time())
        return dict(_cache)


def ask(word):
    """Antwort des Helfers oder None, wenn er nicht läuft."""
    if not hasattr(socket, "AF_UNIX"):
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(3)
            s.connect(str(db.DATA / "update.sock"))
            s.sendall(word.encode() + b"\n")
            return json.loads(s.makefile("rb").readline(20000))
    except (OSError, ValueError):
        return None


def info(force=False):
    v, helper = latest(force), ask("status")
    return {"version": VERSION, **v, "check": CHECK, "desktop": desktop.active, "newer": bool(v["latest"]) and number(v["latest"]) > number(VERSION),
            "helper": helper is not None, "state": (helper or {}).get("state", "bereit"), "text": (helper or {}).get("text", "")}


# ---------------------------------------------------------------- Helfer
class Docker(http.client.HTTPConnection):
    def __init__(self, timeout):
        super().__init__("docker", timeout=timeout)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(DOCKER)


def docker(method, path, body=None, timeout=60, ok=()):
    c = Docker(timeout)
    try:
        c.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
        r = c.getresponse()
        data = r.read()
        if r.status >= 400 and r.status not in ok:
            raise RuntimeError(f"Docker {r.status}: {data[:300].decode('utf-8', 'replace')}")
        return r.status, data
    finally:
        c.close()


def plain(raw):
    """Protokoll ohne die 8 Byte langen Blockköpfe von Docker."""
    out, i = b"", 0
    while i + 8 <= len(raw):
        n = int.from_bytes(raw[i + 4:i + 8], "big")
        out += raw[i + 8:i + 8 + n]
        i += 8 + n
    return re.sub(r"\x1b\[[0-9;]*m", "", out.decode("utf-8", "replace")).strip()


def result(code, text):
    """Ergebnis aus Rückgabewert und Protokoll von Watchtower."""
    failed = re.search(r"\bfailed=([1-9]\d*)", text, re.I)
    if code or failed or re.search(r"level=(error|fatal)", text):
        return "fehler"
    return "fertig"


def finish():
    """Auf den laufenden Watchtower warten, Protokoll holen, aufräumen."""
    code = json.loads(docker("POST", f"/containers/{RUN}/wait", timeout=1800)[1])["StatusCode"]
    text = plain(docker("GET", f"/containers/{RUN}/logs?stdout=1&stderr=1&tail=60")[1])
    docker("DELETE", f"/containers/{RUN}?force=1", ok=(404, 409))
    log.info("Watchtower beendet (%s):\n%s", code, text)
    return result(code, text), text[-3000:]


def install():
    name, tag = WATCHTOWER
    docker("DELETE", f"/containers/{RUN}?force=1", ok=(404, 409))
    docker("POST", "/images/create?" + urllib.parse.urlencode({"fromImage": name, "tag": tag}), timeout=600)
    docker("POST", "/containers/create?name=" + RUN, {
        "Image": f"{name}:{tag}",
        "Env": ["WATCHTOWER_RUN_ONCE=true", "WATCHTOWER_CLEANUP=true", "WATCHTOWER_SCOPE=stl-copilot",
                "WATCHTOWER_NO_STARTUP_MESSAGE=true", "NO_COLOR=1"],
        "HostConfig": {"Binds": [f"{DOCKER}:{DOCKER}"], "NetworkMode": "bridge"}})
    docker("POST", f"/containers/{RUN}/start")
    return finish()


class Helper:
    def __init__(self):
        self.state, self.text, self.lock = "bereit", "", threading.Lock()

    def work(self, job):
        try:
            self.state, self.text = job()
        except Exception as err:
            log.exception("Update fehlgeschlagen")
            self.state, self.text = "fehler", str(err)[:1000]

    def answer(self, word):
        with self.lock:
            if word == "start" and self.state != "laeuft":
                self.state, self.text = "laeuft", ""
                threading.Thread(target=self.work, args=(install,), daemon=True).start()
            return {"state": self.state, "text": self.text}


def serve(path, helper):
    path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
        # Rechte schon beim Anlegen setzen: ein nachträgliches chmod würde einem untergeschobenen Link folgen
        old = os.umask(0o111)
        try:
            srv.bind(str(path))
        finally:
            os.umask(old)
        srv.listen(8)
        while True:
            con, _ = srv.accept()
            with con:
                try:
                    con.settimeout(3)
                    word = con.makefile("rb").readline(100).decode("ascii", "replace").strip()
                    con.sendall(json.dumps(helper.answer(word)).encode() + b"\n")
                except OSError:
                    pass


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    helper = Helper()
    # Nach einem Update ist dieser Container neu, der alte Lauf aber vielleicht noch nicht aufgeräumt
    if docker("GET", f"/containers/{RUN}/json", ok=(404,))[0] == 200:
        helper.state = "laeuft"
        threading.Thread(target=helper.work, args=(finish,), daemon=True).start()
    log.info("Update-Helfer %s bereit", VERSION)
    serve(db.DATA / "update.sock", helper)


if __name__ == "__main__":
    main()
