"""Startet Notiz-Copilot und prüft dabei signierte Updates.

Diese Datei, der öffentliche Schlüssel und die Grundversion der App gehören root und liegen im schreibgeschützten
Image. Ein Update ist eine einzige Datei im Datenordner. Bei JEDEM Start wird ihre Unterschrift geprüft und der
Inhalt frisch in den Arbeitsspeicher (/tmp) entpackt. Wer den Datenordner verändern kann, bringt so trotzdem
keinen eigenen Code zum Laufen. Zugriff auf Docker oder root-Rechte braucht das alles nicht.

Aufbau eines Pakets: Kennung, 64 Byte Unterschrift (Ed25519 über Kennung + ZIP), ZIP mit info.json und app/.
"""
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

HOME = Path(__file__).resolve().parent
MARK = b"NOTIZ-COPILOT-UPDATE-1\n"
MAX_PACKAGE, MAX_UNPACKED = 20_000_000, 60_000_000
PATIENCE = 45  # Sekunden, die eine neue Version zum Starten hat


class BadPackage(Exception):
    pass


def number(text):
    m = re.fullmatch(r"(\d{1,5})\.(\d{1,5})\.(\d{1,5})", str(text))
    if not m:
        raise BadPackage("Versionsnummer ungültig")
    return tuple(map(int, m.groups()))


def base():
    """Kennung des Images: Pakete passen nur, wenn Bibliotheken, Starter und Schlüssel dieselben sind."""
    h = hashlib.sha256()
    for name in ("requirements.txt", "starter.py", "update_schluessel.txt"):
        h.update((HOME / name).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def image_version():
    return re.search(r'^VERSION = "(.+)"', (HOME / "app" / "__init__.py").read_text("utf-8"), re.M)[1]


def open_package(data):
    """Prüft zuerst die Unterschrift; erst danach wird irgendetwas aus dem Paket gelesen."""
    if len(data) > MAX_PACKAGE or not data.startswith(MARK):
        raise BadPackage("Kein Update-Paket")
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex((HOME / "update_schluessel.txt").read_text("ascii").strip()))
    start = len(MARK) + 64
    try:
        key.verify(data[len(MARK):start], MARK + data[start:])
    except InvalidSignature:
        raise BadPackage("Unterschrift ungültig") from None
    try:
        box = zipfile.ZipFile(io.BytesIO(data[start:]))
        info = json.loads(box.read("info.json"))
        number(info["version"])
        if not isinstance(info["base"], str):
            raise BadPackage("Angaben im Paket ungültig")
    except (zipfile.BadZipFile, KeyError, TypeError, ValueError) as err:
        raise BadPackage("Paket beschädigt") from err
    return info, box


def unpack(box, target):
    if sum(i.file_size for i in box.infolist()) > MAX_UNPACKED:
        raise BadPackage("Paket zu groß")
    for i in box.infolist():
        path = PurePosixPath(i.filename)
        if ".." in path.parts or "\\" in i.filename or ":" in i.filename:
            raise BadPackage("Unerlaubter Pfad im Paket")
        if i.is_dir() or path.parts[:1] != ("app",):
            continue
        out = target.joinpath(*path.parts)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(box.read(i))


def read_file(path):
    """Liest höchstens so viel, wie ein Paket groß sein darf."""
    with open(path, "rb") as f:
        return f.read(MAX_PACKAGE + 1)


class Starter:
    def __init__(self, data_dir, port, host="0.0.0.0"):
        self.dir, self.port, self.host = Path(data_dir) / "update", port, host
        self.child, self.stopping = None, False

    def report(self, state, version):
        try:
            text = json.dumps({"state": state, "version": version, "time": int(time.time())})
            (self.dir / "ergebnis.json").write_text(text, "utf-8")
        except OSError as err:
            print("Update-Ergebnis nicht gespeichert:", err, flush=True)

    def prepare(self, name):
        """Version und Ordner der geprüften App aus einem Paket oder None."""
        path = self.dir / name
        if not path.is_file():
            return None
        try:
            info, box = open_package(read_file(path))
            if info["base"] != base():
                raise BadPackage("Paket gehört zu einem anderen Image")
            if number(info["version"]) <= number(image_version()):
                raise BadPackage("Paket ist nicht neuer als das Image")
            home = Path(tempfile.mkdtemp(prefix="notiz-"))
            unpack(box, home)
            return info["version"], home
        except (BadPackage, OSError) as err:
            print(f"Update {name} wird nicht benutzt: {err}", flush=True)
            return None

    def launch(self, home):
        env = {**os.environ, "NOTIZ_STARTER": "1", "PYTHONPATH": str(HOME)}
        self.child = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", self.host, "--port", str(self.port),
             "--timeout-graceful-shutdown", "5", "--proxy-headers",
             "--forwarded-allow-ips", os.environ.get("TRUSTED_PROXY", "127.0.0.1")], cwd=home, env=env)
        if self.stopping:
            self.child.terminate()

    def healthy(self, version):
        end = time.time() + PATIENCE
        while time.time() < end and self.child.poll() is None and not self.stopping:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/v1/status", timeout=3) as r:
                    if json.load(r)["version"] == version:
                        return True
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.3)
        return False

    def stop(self, *_):
        self.stopping = True
        if self.child and self.child.poll() is None:
            self.child.terminate()

    def kill(self):
        if self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(10)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()

    def try_new(self):
        """Probiert ein bereitgelegtes Update aus; liefert den Ordner der laufenden neuen Version oder None."""
        fresh = self.dir / "neu.paket"
        if not fresh.is_file():
            return None
        found = self.prepare("neu.paket")
        if found:
            version, home = found
            self.launch(home)
            if self.healthy(version):
                os.replace(fresh, self.dir / "aktuell.paket")
                self.report("fertig", version)
                return home
            if self.stopping:
                return home  # der Container wird gerade beendet, beim nächsten Start noch einmal
            print(f"Version {version} startet nicht, die bisherige läuft weiter", flush=True)
            self.kill()
            shutil.rmtree(home, ignore_errors=True)
        os.replace(fresh, self.dir / "defekt.paket")
        self.report("fehler", found[0] if found else "")
        return None

    def run_once(self):
        """Startet die beste Version und wartet, bis sie endet; liefert Rückgabewert und Laufzeit."""
        began, home = time.time(), self.try_new()
        if home is None:
            found = self.prepare("aktuell.paket")
            home, began = found[1] if found else None, time.time()
            self.launch(home or HOME)
        code = self.child.wait()
        if home:
            shutil.rmtree(home, ignore_errors=True)
        return code, time.time() - began

    def loop(self):
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        while not self.stopping:
            code, seconds = self.run_once()
            # Für ein Update beendet sich die App selbst mit SIGTERM. Nach einem schnellen Absturz übernimmt Docker
            if code not in (0, -signal.SIGTERM) and not self.stopping and seconds < 60:
                return 1
            if not self.stopping:
                time.sleep(1)
        return 0


if __name__ == "__main__":
    sys.exit(Starter(os.environ.get("DATA_DIR", "/data"), 8080).loop())
