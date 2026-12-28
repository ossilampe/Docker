"""Betrieb als Programm auf dem eigenen Windows-PC, ohne Docker und ohne Anmeldung.

Nur das Startprogramm windows/start.py ruft activate() auf. Es gibt dafür bewusst weder eine Umgebungsvariable noch
eine Einstellung: Im Container bleibt alles in dieser Datei wirkungslos.

Ohne Anmeldung heißt nicht offen: Das Startprogramm öffnet das Fenster mit einem Einmal-Schlüssel, und der wird gegen
ein normales Sitzungs-Cookie getauscht. Andere Programme, Benutzer und Webseiten kommen ohne den Schlüssel nicht hinein.
"""
import ctypes
import filecmp
import os
import re
import secrets
import shutil
import string
import subprocess
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

from . import auth, db

active = False
KEY_SECONDS = 300
_keys, _lock = {}, threading.Lock()


def activate():
    global active
    active = True
    extra = "System Volume Information"
    if extra not in db.DEFAULTS["excludes"]:
        db.DEFAULTS["excludes"] += "\n" + extra


# ---------------------------------------------------------------- Zugang
def owner():
    """Nummer des einen Benutzers; wird beim ersten Start mit einem Zufallspasswort angelegt, das niemand kennt."""
    row = db.one("SELECT id FROM users WHERE role='admin' AND active=1 ORDER BY id LIMIT 1")
    if row:
        return row["id"]
    return db.run("INSERT INTO users(name,pw,role,created) VALUES('Dieser PC',?,'admin',?)",
                  auth.hash_pw(secrets.token_urlsafe(32)), int(time.time())).lastrowid


def new_key():
    """Einmal-Schlüssel für ein neues Fenster."""
    key, now = secrets.token_urlsafe(32), time.time()
    with _lock:
        for k in [k for k, end in _keys.items() if end < now]:
            del _keys[k]
        _keys[key] = now + KEY_SECONDS
    return key


def use_key(key):
    with _lock:
        return _keys.pop(key, 0) > time.time()


class Guard:
    """Steht vor der App: lässt nur die eigene Adresse und das eigene Fenster durch."""

    def __init__(self, app, port):
        self.app, self.host = app, f"127.0.0.1:{port}"

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            return
        heads = {}
        for k, v in scope["headers"]:
            heads.setdefault(k.decode("latin-1").lower(), []).append(v.decode("latin-1"))
        # Fremder Name in der Adresse (DNS-Rebinding) oder Aufruf durch eine andere Webseite
        origin = heads.get("origin", [])
        if heads.get("host") != [self.host] or any(o != "http://" + self.host for o in origin) or any(
                s not in ("same-origin", "none") for s in heads.get("sec-fetch-site", [])):
            return await answer(send, 403, body=b"Zugriff nur aus dem Fenster von STL-Copilot")
        if scope["path"] == "/start":
            return await self.start(scope, send)
        await self.app(scope, receive, send)

    async def start(self, scope, send):
        heads = [(b"location", b"/")]
        key = parse_qs(scope["query_string"].decode("latin-1")).get("key", [""])[0]
        if scope["method"] == "GET" and use_key(key):
            c = SimpleCookie({auth.COOKIE: auth.new_session(owner())})
            c[auth.COOKIE].update({"path": "/", "httponly": True, "samesite": "Strict",
                                   "max-age": auth.SESSION_DAYS * 86400})
            heads.append((b"set-cookie", c[auth.COOKIE].OutputString().encode("latin-1")))
        await answer(send, 303, heads)


async def answer(send, status, heads=(), body=b""):
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"text/plain; charset=utf-8"), (b"cache-control", b"no-store"),
        (b"referrer-policy", b"no-referrer"), (b"content-length", str(len(body)).encode()), *heads]})
    await send({"type": "http.response.body", "body": body})


# ---------------------------------------------------------------- Ordnerauswahl
def folder(text):
    """Geprüfter Pfad mit Laufwerk (D:\\Druck) oder Netzwerkfreigabe (\\\\nas\\3D), sonst None."""
    text = text.strip().strip('"').replace("/", "\\")
    if not re.match(r"^([A-Za-z]:\\|\\\\[^\\?.][^\\]*\\[^\\]+)", text):
        return None
    # bewusst nicht realpath: Netzlaufwerke sollen Z:\ bleiben
    p = os.path.abspath(text)
    return p[0].upper() + p[1:]


def system_drive(path):
    return path.rstrip("\\").upper() == os.environ.get("SystemDrive", "C:").upper()


def drives():
    """Laufwerke mit Buchstabe, ohne leere Kartenleser und CD-Laufwerke."""
    k32, mpr = ctypes.windll.kernel32, ctypes.windll.mpr
    k32.SetThreadErrorMode(1, None)  # keine Meldung „Bitte Datenträger einlegen“
    mask, out = k32.GetLogicalDrives(), []
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask >> i & 1:
            continue
        root, name = letter + ":\\", ctypes.create_unicode_buffer(300)
        kind = {2: "usb", 3: "disk", 4: "net", 6: "disk"}.get(k32.GetDriveTypeW(root))
        if kind == "net":
            # nur den Namen nachschlagen: ein ausgeschaltetes NAS würde sonst lange bremsen
            mpr.WNetGetConnectionW(letter + ":", name, ctypes.byref(ctypes.c_ulong(300)))
            name.value = name.value.rstrip("\\").rsplit("\\", 1)[-1]
        elif not kind or not k32.GetVolumeInformationW(root, name, 300, None, None, None, None, 0):
            continue
        out.append({"name": f"{name.value} ({letter}:)" if name.value else f"{letter}:", "path": root, "place": kind})
    return out


def known_folders():
    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]
    out = []
    for place, guid in (("downloads", "{374DE290-123F-4565-9164-39C4925E467B}"),
                        ("documents", "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}"),
                        ("desktop", "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}")):
        g, p = GUID(), ctypes.c_wchar_p()
        ctypes.windll.ole32.CLSIDFromString(guid, ctypes.byref(g))
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
            if p.value and os.path.isdir(p.value):
                out.append({"name": os.path.basename(p.value), "path": p.value, "place": place})
            ctypes.windll.ole32.CoTaskMemFree(p)
    return out


def browse(path):
    """Wie /fs im Container, aber mit Laufwerken und bekannten Ordnern als oberster Ebene."""
    if not path:
        return {"path": "", "parent": None, "choose": False, "dirs": known_folders() + drives()}
    dirs = []
    for e in os.scandir(path):
        try:
            # versteckte und Systemordner weglassen
            if e.is_dir() and not e.name.startswith((".", "@", "#", "$")) and not e.stat().st_file_attributes & 6:
                dirs.append(e.name)
        except OSError:
            continue
    up = os.path.dirname(path)
    return {"path": path, "parent": "" if up == path else up, "choose": not system_drive(path),
            "dirs": [{"name": d, "path": os.path.join(path, d)} for d in dirs]}


def cloud_only(path):
    """Datei liegt nur bei OneDrive und Co.: Lesen würde sie herunterladen."""
    try:
        return bool(getattr(Path(path).stat(), "st_file_attributes", 0) & 0x441000)
    except OSError:
        return False


def open_link(url):
    """Links nach außen gehören in den normalen Browser des Benutzers."""
    os.startfile(url)


# ---------------------------------------------------------------- Anycubic Slicer Next und Creality Print
def registered_exe(scheme, maker):
    """Programmdatei aus dem Eintrag, mit dem das Setup des Slicers seinen Link anmeldet."""
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            command = winreg.QueryValue(root, rf"Software\Classes\{scheme}\shell\open\command")
        except OSError:
            continue
        m = re.match(r'\s*(?:"([^"]+\.exe)"|(.+?\.exe)(?=\s|$))', command or "", re.I)
        exe = m and (m[1] or m[2])
        if exe and maker in exe.lower() and os.path.isfile(exe):
            return exe
    return None


def anycubic_exe():
    exe = registered_exe("acnext", "anycubic")
    if exe:
        return exe
    for base in filter(None, map(os.environ.get, ("ProgramW6432", "ProgramFiles", "LOCALAPPDATA"))):
        for exe in sorted(Path(base).glob("Anycubic*/Anycubic*Next.exe")):
            return str(exe)
    return None


def creality_exe():
    """Der Ordner trägt die Version im Namen, zum Beispiel „Creality\\Creality Print 7.3“: die neueste zählt."""
    found = []
    for base in filter(None, map(os.environ.get, ("ProgramW6432", "ProgramFiles", "LOCALAPPDATA"))):
        for pattern in ("Creality/Creality Print*/CrealityPrint.exe", "Creality Print*/CrealityPrint.exe"):
            found += Path(base).glob(pattern)
    if found:
        return str(max(found, key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)]))
    return registered_exe("crealityprintlink", "creality")


class _OpenWith(ctypes.Structure):
    _fields_ = [("file", ctypes.c_wchar_p), ("cls", ctypes.c_wchar_p), ("flags", ctypes.c_uint)]


def open_with(file):
    """Zeigt das Windows-Fenster „Öffnen mit“ und startet das gewählte Programm.

    os.startfile(…, "openas") reicht nicht: Bei manchen Dateiarten, zum Beispiel STL, meldet Windows dort einen Fehler."""
    out = []

    def ask():  # wartet, bis der Benutzer gewählt hat
        ctypes.windll.ole32.CoInitializeEx(None, 2)
        try:
            out.append(ctypes.windll.shell32.SHOpenWithDialog(None, ctypes.byref(_OpenWith(file, None, 4))) & 0xFFFFFFFF)
        finally:
            ctypes.windll.ole32.CoUninitialize()
    t = threading.Thread(target=ask, daemon=True)
    t.start()
    t.join(0.7)
    if out and out[0] not in (0, 1, 0x800704C7):  # das Letzte heißt: abgebrochen
        raise OSError(f"SHOpenWithDialog {out[0]:#x}")


def open_copy(exe, path, name):
    """Öffnet eine Kopie unter Downloads\\STL-Copilot, ohne exe fragt Windows mit „Öffnen mit“ nach dem Programm.

    Die Kopien bleiben liegen: Das Programm speichert Änderungen dorthin."""
    base = next((f["path"] for f in known_folders() if f["place"] == "downloads"), str(Path.home()))
    folder_, stem, n = Path(base, "STL-Copilot"), Path(name), 1
    folder_.mkdir(exist_ok=True)
    target = folder_ / name
    while target.exists() and not filecmp.cmp(path, target, shallow=False):
        n += 1  # Diese Kopie wurde schon bearbeitet oder ist eine andere Datei: nie überschreiben
        target = folder_ / f"{stem.stem} ({n}){stem.suffix}"
    if not target.exists():
        shutil.copyfile(path, target)
    if exe:
        subprocess.Popen([exe, str(target)], cwd=os.path.dirname(exe), close_fds=True)
    else:
        open_with(str(target))
    return target
