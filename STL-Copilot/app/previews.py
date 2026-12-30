import base64
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import numpy as np
from backports.zstd import zipfile as zstdzip
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import db, desktop, patience, printinfo
from .mesh import LOADERS
from .scanner import CAD_IMAGE, note

log = logging.getLogger("stl-copilot.vorschau")
Image.MAX_IMAGE_PIXELS = 200_000_000
_slots = threading.BoundedSemaphore(int(os.environ.get("PREVIEW_JOBS", "2")))
_locks, _guard = {}, threading.Lock()
_quiet = threading.local()
ROOT = str(Path(__file__).resolve().parent.parent)


# Nur Windows: kein Konsolenfenster, und beim Beenden des Programms laufen keine Umwandlungen weiter
_running, closing = set(), threading.Event()
HIDDEN, LOW = 0x08000000, 0x00004000
# Windows hat die Umwandlung abgebrochen (Abmelden, Herunterfahren), an der Datei liegt es nicht
ABORTED = {0xC0000142, 0xC000013A, 0x40010004}


def stop_jobs():
    closing.set()
    for p in list(_running):
        p.kill()


def _run(cmd):
    """Wie subprocess.run, merkt sich aber den laufenden Prozess."""
    quiet = getattr(_quiet, "on", False)
    if quiet and shutil.which("nice"):
        cmd = ["nice", "-n", "15", *cmd]
    if closing.is_set():
        raise TooBig("Umwandlung wurde abgebrochen")
    flags = HIDDEN | (LOW if quiet else 0) if os.name == "nt" else 0
    with subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}) as p:
        _running.add(p)
        try:
            _, err = p.communicate(timeout=300)
        except BaseException:
            p.kill()
            raise
        finally:
            _running.discard(p)
    if closing.is_set() or p.returncode in ABORTED:
        raise TooBig("Umwandlung wurde abgebrochen")  # nicht merken
    return p.returncode, err


class NoPreview(Exception):
    pass


# Bei geänderter Berechnung hochzählen, dann entstehen die Vorschauen neu
PREVIEW = "preview2"
OLD = ("_preview", "_preview.png", "_preview.err")


def cache_dir():
    d = db.DATA / "cache"
    d.mkdir(exist_ok=True)
    return d


def _cached(entry, suffix, build, path):
    """Baut eine Datei höchstens einmal je Dateistand; Fehler werden ebenfalls gemerkt."""
    target = cache_dir() / f"{entry['id']}_{entry['stamp']}_{entry['size']}_{suffix}"
    error = Path(str(target) + ".err")
    with _guard:
        lk = _locks.setdefault(target.name, threading.Lock())
    try:
        with lk:
            if target.exists():
                return target
            if error.exists():
                raise NoPreview(error.read_text("utf-8"))
            tmp = Path(str(target) + ".tmp")
            try:
                # Vor dem Warten auf einen freien Platz: eine hängende Datei soll keinen belegen
                patience.check(entry["lib"], path)
            except OSError:
                raise TooBig(UNREADABLE)  # nicht merken
            try:
                with _slots:
                    build(tmp)
                side = Path(str(tmp) + ".png")
                if side.exists():
                    side.replace(str(target) + ".png")
                tmp.replace(target)
            except NoPreview as err:
                error.write_text(str(err), "utf-8")
                raise
            finally:
                tmp.unlink(missing_ok=True)
            return target
    finally:
        with _guard:
            _locks.pop(target.name, None)


# Umwandlungen, für die der Speicher nicht reichte: erst nach einem Neustart wieder versuchen
_too_much = set()
NO_MEMORY = "Für diese Datei reicht der Arbeitsspeicher nicht"
UNREADABLE = "Datei ist gerade nicht erreichbar"
DAMAGED = "Datei ist beschädigt oder wird nicht unterstützt"


def _job(path, entry, job, suffix=None):
    if not entry["size"]:
        raise NoPreview("Datei ist leer")
    if entry["size"] > db.settings()["max_model_mb"] * 1024 * 1024:
        # nicht merken: die Grenze ist einstellbar
        raise TooBig("Datei ist größer als die eingestellte Grenze")

    key = (entry["id"], entry["stamp"], entry["size"], job)
    if key in _too_much:
        raise TooBig(NO_MEMORY)

    def look():
        try:
            st = os.stat(path)
        except OSError:
            raise TooBig(UNREADABLE)
        return st.st_mtime_ns, st.st_size

    def build(tmp):
        before = look()
        cmd = [sys.executable, "-X", "utf8", "-m", "app.mesh", str(path), entry["ext"], job, str(tmp)]
        try:
            code, err = _run(cmd)
        except subprocess.TimeoutExpired:
            raise NoPreview("Umwandlung hat zu lange gedauert")
        if code == 3:
            raise NoPreview(err.decode("utf-8", "replace").strip())
        if code == 4 or code < 0 and os.name != "nt":
            _too_much.add(key)
            raise TooBig(NO_MEMORY)
        if code == 5:
            raise TooBig(UNREADABLE)  # nicht merken
        if code:
            raise NoPreview(DAMAGED)
        if before != look():
            raise TooBig("Datei wird gerade geändert")  # nicht merken
    return _cached(entry, suffix or job, build, path)


class TooBig(Exception):
    pass


def geometry(path, entry, full=False):
    if entry["kind"] == "gcode" and entry["ext"] != ".bgcode":
        return _job(path, entry, "gcode")
    if entry["ext"] not in LOADERS:
        raise NoPreview("Für dieses Format gibt es keine 3D-Vorschau")
    return _job(path, entry, "full" if full else PREVIEW)


def as_3mf(path, entry):
    # Was an den Slicer geht, muss stimmen: die Zeit der letzten Änderung am Dateieintrag fällt auch auf,
    # wenn ein Programm Größe und Änderungszeit beibehält
    return _job(path, entry, "3mf", f"3mf-{Path(path).stat().st_ctime_ns}")


def _save(img, tmp):
    img = ImageOps.exif_transpose(img)
    img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P", "PA") else "RGB")
    img.thumbnail((640, 640))
    img.save(tmp, "WEBP", quality=82)


def _gcode_image(path):
    best = b""
    with open(path, encoding="latin-1") as f:
        head = f.read(3_000_000)
    for block in re.findall(r"; thumbnail(?:_JPG)? begin[^\n]*\n(.*?); thumbnail(?:_JPG)? end", head, re.S):
        raw = base64.b64decode(re.sub(r"[;\s]", "", block))
        best = max(best, raw, key=len)
    return best


def _zip_image(path):
    with zipfile.ZipFile(path) as z:
        names = {n.lower().lstrip("/"): n for n in z.namelist()}
        for want in ("metadata/plate_1.png", "metadata/thumbnail.png", "thumbnails/thumbnail.png"):
            if want in names and z.getinfo(names[want]).file_size < 30_000_000:
                return z.read(names[want])
    return b""


def _cad_image(src, ext):
    """Vorschaubild, das Fusion, SolidCraft oder FreeCAD selbst in der Datei abgelegt haben."""
    def read(name, limit):
        if z.getinfo(name).file_size > limit:
            raise NoPreview("Datei ist größer als die eingestellte Grenze")
        return z.read(name)

    # Neuere Fusion-Dateien sind mit Zstandard gepackt
    with zstdzip.ZipFile(src) as z:
        names = z.namelist()
        if ext == ".f3z":
            # Baugruppe: das Hauptteil steht im Verzeichnis der Datei
            root = json.loads(read("Manifest.json", 1_000_000)).get("root") if "Manifest.json" in names else None
            parts = [n for n in names if n.lower().endswith(".f3d")]
            root = root if root in names else next(iter(parts), None)
            return _cad_image(io.BytesIO(read(root, 300_000_000)), ".f3d") if root else None
        for want in ("previews/big.png", "previews/small.png", "cache/thumbnail.png", "thumbnails/thumbnail.png"):
            name = next((n for n in names if ("/" + n.lower()).endswith("/" + want)), None)
            if name:
                return Image.open(io.BytesIO(read(name, 30_000_000)))
    return None


def _cut_out(img):
    """Weißen Hintergrund vom Rand her durchsichtig machen, mit weichem Übergang."""
    img = img.convert("RGBA")
    corners = [img.getpixel(p) for p in ((0, 0), (img.width - 1, 0), (0, img.height - 1), (img.width - 1, img.height - 1))]
    if any(min(c) < 245 for c in corners):
        return img
    mark = (255, 0, 255)
    canvas = Image.new("RGB", (img.width + 2, img.height + 2), "white")
    canvas.paste(img.convert("RGB"), (1, 1))
    ImageDraw.floodfill(canvas, (0, 0), mark, thresh=24)
    out = (np.asarray(canvas)[1:-1, 1:-1] == mark).all(2)
    near = np.asarray(Image.fromarray((out * 255).astype("uint8")).filter(ImageFilter.MaxFilter(3))) > 0
    px = np.array(img, dtype=float)
    a = np.clip((255 - px[..., :3].min(2)) / 140, 0.05, 1)
    edge = near & ~out
    px[edge, :3] = np.clip((px[edge, :3] - 255 * (1 - a[edge, None])) / a[edge, None], 0, 255)
    px[edge, 3] = 255 * a[edge]
    px[out, 3] = 0
    return Image.fromarray(px.astype("uint8"), "RGBA")


def thumbnail(path, entry):
    kind, ext = entry["kind"], entry["ext"]
    if kind == "mesh":
        geo = geometry(path, entry)
        return Path(str(geo) + ".png")

    def build(tmp):
        try:
            if kind == "image" and ext != ".svg":
                with Image.open(path) as img:
                    _save(img, tmp)
            elif kind == "pdf":
                import pypdfium2
                with _pdf_lock:
                    pdf = pypdfium2.PdfDocument(str(path))
                    try:
                        page = pdf[0]
                        img = page.render(scale=640 / max(page.get_size())).to_pil()
                    finally:
                        pdf.close()
                _save(img, tmp)
            elif kind == "cad":
                img = _cad_image(path, ext) if ext in CAD_IMAGE else None
                if not img:
                    raise NoPreview("Kein Vorschaubild in der Datei")
                _save(_cut_out(img), tmp)
            elif kind == "gcode" and ext != ".bgcode":
                raw = _zip_image(path) if ext == ".gcode.3mf" else _gcode_image(path)
                if not raw:
                    raise NoPreview("Kein Vorschaubild in der Datei")
                _save(Image.open(io.BytesIO(raw)), tmp)
            else:
                raise NoPreview("Keine Bildvorschau")
        except NoPreview:
            raise
        except Exception as err:
            log.warning("Keine Vorschau für %s: %r", entry["rel"], err)
            raise TooBig(UNREADABLE) if patience.temporary(err) else NoPreview(DAMAGED)
    try:
        return _cached(entry, "thumb", build, path)
    except NoPreview:
        if kind != "gcode":
            raise
        return Path(str(geometry(path, entry)) + ".png")


_pdf_lock = threading.Lock()  # PDFium ist nicht für mehrere Threads gebaut


def prepare(stop):
    """Bereitet nach dem Einlesen fehlende 3D-Vorschauen vor: eine nach der anderen, mit niedriger Priorität."""
    _quiet.on = True
    roots = {r["id"]: r["path"] for r in db.all_("SELECT id,path FROM libraries WHERE status='ok'")}
    names = {r["id"]: r for r in db.all_("SELECT id,name FROM libraries")}
    printinfo.prepare(stop, roots)
    done = {f.name for f in cache_dir().iterdir()}
    todo = db.all_("SELECT * FROM entries WHERE kind IN ('mesh','gcode') AND size>0 ORDER BY mtime DESC")
    for e in todo:
        if stop.is_set():
            return
        base = f"{e['id']}_{e['stamp']}_{e['size']}_"
        if e["lib"] not in roots or any(base + s in done for s in (
                PREVIEW, PREVIEW + ".err", "gcode", "gcode.err")):
            continue
        path = Path(roots[e["lib"]], e["rel"])
        if desktop.cloud_only(path):
            continue
        try:
            patience.check(e["lib"], path)
        except OSError as err:
            note(names[e["lib"]], e["rel"], err)
            continue
        try:
            geometry(path, e)
        except (NoPreview, TooBig):
            pass


def retry_damaged():
    """Bis 1.9.1 galt eine Datei auch nach einem Lesefehler dauerhaft als beschädigt: einmal neu versuchen."""
    if db.one("SELECT 1 FROM settings WHERE key='damaged_retried'"):
        return
    for f in cache_dir().glob("*.err"):
        if f.read_text("utf-8") == DAMAGED:
            f.unlink(missing_ok=True)
    db.put_setting("damaged_retried", True)


def cleanup():
    retry_damaged()
    current, before = set(), {}
    for r in db.all_("SELECT id,mtime,stamp,size FROM entries WHERE is_dir=0"):
        current.add(f"{r['id']}_{r['stamp']}_{r['size']}")
        before[f"{r['id']}_{r['mtime']}_{r['size']}"] = f"{r['id']}_{r['stamp']}_{r['size']}"
    for f in cache_dir().iterdir():
        base, rest = "_".join(f.name.split("_")[:3]), "_".join(f.name.split("_")[3:])
        # Vorschauen aus der Zeit vor 1.8.0 weiterbenutzen, umgewandelte 3MF-Dateien vorsichtshalber nicht
        if base in before and base not in current and not rest.startswith("3mf") and not rest.endswith((".tmp", ".tmp.png")):
            f.replace(f.with_name(before[base] + "_" + rest))
            continue
        if not f.name.endswith((".tmp", ".tmp.png")) and (
                f.name.endswith(OLD) or "_".join(f.name.split("_")[:3]) not in current):
            f.unlink(missing_ok=True)
