"""Liest 3D-Dateien und schreibt ein kompaktes Format für Browser und App.

Läuft als eigener Prozess (python -m app.mesh ...), damit eine kaputte oder
riesige Datei nie den Server mitreißt.

Format DRM1:  b"DRM1" | uint32 Länge JSON | JSON (auf 4 Byte aufgefüllt) | Daten
  fmt "f4": float32, 9 Werte je Dreieck
  fmt "u2": uint16, 9 Werte je Dreieck, 0..65535 zwischen min und max
  fmt "l4": float32, 6 Werte je Linie (G-Code-Bahnen)
"""
import io
import json
import math
import os
import re
import struct
import sys
import tempfile
import zipfile
from array import array
from pathlib import Path

import fast_simplification
import numpy as np

from .patience import temporary

PREVIEW_TRIS = 40_000
MAX_SEGMENTS = 1_500_000
MAX_UNPACKED = 1_500_000_000


class MeshError(Exception):
    pass


# ---------------------------------------------------------------- Einlesen
def load_stl(path):
    size = path.stat().st_size
    with open(path, "rb") as f:
        head = f.read(84)
    count = struct.unpack("<I", head[80:84])[0] if len(head) == 84 else 0
    if head.lstrip()[:5].lower() == b"solid" and size != 84 + count * 50:
        raw = path.read_bytes()
        found = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", raw)
        if found:
            pts = np.array(found, dtype="S32").astype(np.float32)
            return pts[: len(pts) // 3 * 3].reshape(-1, 3, 3)
    count = min(count, (size - 84) // 50)
    if count <= 0:
        raise MeshError("STL enthält keine Dreiecke")
    rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    return np.fromfile(path, dtype=rec, count=count, offset=84)["v"].copy()


def load_obj(path):
    verts, faces = [], []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                verts.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                idx = [int(p.split("/")[0]) for p in line.split()[1:]]
                idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
                faces.extend((idx[0], idx[k], idx[k + 1]) for k in range(1, len(idx) - 1))
    if not faces:
        raise MeshError("OBJ enthält keine Flächen")
    return _index(np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int64))


def _index(verts, faces):
    if len(faces) and (faces.min() < 0 or faces.max() >= len(verts)):
        raise MeshError("Ungültige Flächen in der Datei")
    return verts[faces]


def _matrix(text):
    m = np.eye(4)
    if text:
        vals = [float(x) for x in text.split()]
        if len(vals) == 12:
            m[:4, :3] = np.array(vals).reshape(4, 3)
    return m


def _drop_previous(el):
    """Entfernt schon gelesene Nachbarn aus dem XML-Baum. Das Element selbst braucht der Parser noch."""
    parent = el.getparent()
    while el.getprevious() is not None:
        del parent[0]


def load_3mf(path):
    from lxml import etree

    parser_opts = dict(resolve_entities=False, no_network=True, huge_tree=True)
    ns = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    prod = "{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path"
    scale = {"micron": 0.001, "centimeter": 10, "inch": 25.4, "foot": 304.8, "meter": 1000}
    parts = {}

    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
            raise MeshError("3MF ist entpackt zu groß")
        names = {n.lower().lstrip("/"): n for n in z.namelist()}

        def part(name):
            key = name.lower().lstrip("/")
            if key in parts:
                return parts[key]
            if key not in names:
                raise MeshError("3MF verweist auf eine fehlende Datei")
            objects, items, unit = {}, [], 1.0
            # Ecken und Dreiecke gleich beim Lesen übernehmen: Als XML-Baum bräuchten große Modelle mehrere GB
            verts, tris = array("d"), array("i")
            wanted = [ns + tag for tag in ("vertex", "triangle", "object", "item", "model")]
            with z.open(names[key]) as f:
                for _, el in etree.iterparse(f, events=("end",), tag=wanted, **parser_opts):
                    if el.tag == ns + "vertex":
                        verts.extend(float(el.get(k)) for k in "xyz")
                        _drop_previous(el)
                    elif el.tag == ns + "triangle":
                        try:
                            tris.extend(int(el.get(k)) for k in ("v1", "v2", "v3"))
                        except OverflowError:
                            raise MeshError("Ungültige Flächen in der Datei")
                        _drop_previous(el)
                    elif el.tag == ns + "object":
                        comps = [(c.get(prod) or name, c.get("objectid"), _matrix(c.get("transform")))
                                 for c in el.iter(ns + "component")]
                        mesh = None
                        if tris:
                            mesh = _index(np.frombuffer(verts, dtype=np.float64).reshape(-1, 3),
                                          np.frombuffer(tris, dtype=np.int32).reshape(-1, 3))
                        verts, tris = array("d"), array("i")  # für das nächste Objekt
                        objects[el.get("id")] = (mesh, comps, el.get("type", "model"))
                        el.clear()
                    elif el.tag == ns + "item":
                        items.append((el.get(prod) or name, el.get("objectid"), _matrix(el.get("transform"))))
                    elif el.tag == ns + "model":
                        unit = scale.get(el.get("unit", "millimeter"), 1.0)
            parts[key] = (objects, items, unit)
            return parts[key]

        root = "3D/3dmodel.model"
        if root.lower() not in names:
            root = next((n for k, n in names.items() if k.endswith(".model")), None)
        if not root:
            raise MeshError("3MF enthält kein Modell")
        out = []

        def add(where, oid, m, depth):
            if depth > 12 or len(out) > 20000:
                raise MeshError("3MF ist zu tief verschachtelt")
            mesh, comps, _ = part(where)[0].get(oid, (None, [], ""))
            if mesh is not None:
                out.append((mesh @ m[:3, :3] + m[3, :3]).astype(np.float32))
            for sub, sid, cm in comps:
                add(sub, sid, cm @ m, depth + 1)

        objects, items, unit = part(root)
        for where, oid, m in items or [(root, k, np.eye(4)) for k in objects]:
            add(where, oid, m, 0)
    if not out:
        raise MeshError("3MF enthält keine Geometrie")
    return np.concatenate(out) * unit


def load_glb(path):
    raw = path.read_bytes()
    if raw[:4] != b"glTF":
        raise MeshError("Keine GLB-Datei")
    pos, doc, binary = 12, None, b""
    while pos + 8 <= len(raw):
        n, kind = struct.unpack("<II", raw[pos:pos + 8])
        chunk = raw[pos + 8:pos + 8 + n]
        if kind == 0x4E4F534A:
            doc = json.loads(chunk)
        elif kind == 0x004E4942:
            binary = chunk
        pos += 8 + n

    def accessor(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        dt = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]])
        w = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride") or dt.itemsize * w
        arr = np.ndarray((a["count"], w), dt, binary, start, (stride, dt.itemsize))
        return arr.copy()

    out = []

    def walk(i, m, depth=0):
        if depth > 60:
            raise MeshError("GLB ist zu tief verschachtelt")
        node = doc["nodes"][i]
        if "matrix" in node:
            local = np.array(node["matrix"], dtype=float).reshape(4, 4)
        else:
            x, y, z, w = node.get("rotation", (0, 0, 0, 1))
            r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)],
                          [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
                          [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)]])
            local = np.eye(4)
            local[:3, :3] = np.array(node.get("scale", (1, 1, 1)))[:, None] * r
            local[3, :3] = node.get("translation", (0, 0, 0))
        m = local @ m
        if "mesh" in node:
            for p in doc["meshes"][node["mesh"]]["primitives"]:
                if p.get("mode", 4) != 4:
                    continue
                v = accessor(p["attributes"]["POSITION"]).astype(float)
                idx = accessor(p["indices"])[:, 0].astype(np.int64) if "indices" in p else np.arange(len(v))
                out.append((_index(v, idx[: len(idx) // 3 * 3].reshape(-1, 3)) @ m[:3, :3] + m[3, :3]))
        for c in node.get("children", []):
            walk(c, m, depth + 1)

    for i in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        walk(i, np.eye(4))
    if not out:
        raise MeshError("Datei enthält keine Flächen")
    t = np.concatenate(out)
    # glTF: Meter, Y nach oben -> Millimeter, Z nach oben
    return (np.stack([t[..., 0], -t[..., 2], t[..., 1]], axis=-1) * 1000).astype(np.float32)


def load_step(path):
    import cascadio

    with tempfile.TemporaryDirectory() as tmp:
        # eigener Name: OpenCascade kommt mit Umlauten im Pfad nicht überall zurecht
        src, dst = Path(tmp, "in.step"), Path(tmp, "out.glb")
        src.write_bytes(path.read_bytes())
        cascadio.step_to_glb(str(src), str(dst), 0.1, 0.5)
        if not dst.exists():
            raise MeshError("STEP-Datei konnte nicht gelesen werden")
        return load_glb(dst)


LOADERS = {".stl": load_stl, ".obj": load_obj, ".3mf": load_3mf, ".glb": load_glb,
           ".step": load_step, ".stp": load_step}


def load(path, ext):
    tris = LOADERS[ext](path)
    tris = tris[np.isfinite(tris).all(axis=(1, 2))]
    if not len(tris):
        raise MeshError("Datei enthält keine Geometrie")
    return tris


# ---------------------------------------------------------------- Vereinfachen
def simplify(tris, target=PREVIEW_TRIS):
    """Fasst Dreiecke zusammen, wo die Fläche eben ist; Kanten und dünne Wände bleiben erhalten."""
    if len(tris) <= target:
        return tris
    pts, inv = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
    lo, span = pts.min(0), max(float(np.ptp(pts, axis=0).max()), 1e-9)
    # auf Einheitsgröße rechnen, damit winzige und riesige Modelle gleich behandelt werden
    p, f = fast_simplification.simplify(((pts - lo) / span).astype(np.float32), inv.reshape(-1, 3).astype(np.int32),
                                        target_count=target)
    out = (p[f] * span + lo).astype(np.float32)
    # Lose Einzeldreiecke lassen sich nicht zusammenfassen: dann gleichmäßig ausdünnen
    if len(out) > target * 4:
        out = out[:: math.ceil(len(out) / (target * 4))]
    return out if len(out) else tris[:: math.ceil(len(tris) / target)]


def volume(tris):
    t = tris.astype(np.float64) - tris[0, 0]
    return abs(float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6))


# ---------------------------------------------------------------- Schreiben
def write(path, meta, data):
    head = json.dumps(meta).encode()
    head += b" " * (-len(head) % 4)
    with open(path, "wb") as f:
        f.write(b"DRM1" + struct.pack("<I", len(head)) + head)
        f.write(data)


def write_mesh(path, tris, info, quantize):
    lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
    meta = dict(info, n=len(tris), min=lo.tolist(), max=hi.tolist())
    if quantize:
        span = np.where(hi - lo > 0, hi - lo, 1)
        data = np.round((tris - lo) / span * 65535).astype("<u2")
        meta["fmt"] = "u2"
    else:
        data = tris.astype("<f4")
        meta["fmt"] = "f4"
    write(path, meta, data.tobytes())


def write_3mf(path, tris, title):
    """Verpackt Dreiecke als 3MF: Bambu Studio nimmt per Link keine STL an."""
    from xml.sax.saxutils import escape

    pts, inv = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
    faces = inv.reshape(-1, 3)
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    pts = pts - np.array([(pts[:, 0].min() + pts[:, 0].max()) / 2,
                          (pts[:, 1].min() + pts[:, 1].max()) / 2, pts[:, 2].min()])
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        with z.open("3D/3dmodel.model", "w", force_zip64=True) as raw:
            f = io.TextIOWrapper(raw, "utf-8")
            f.write('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="de" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                    f'<metadata name="Title">{escape(title)}</metadata><resources><object id="1" type="model"><mesh><vertices>')
            f.writelines('<vertex x="%.5f" y="%.5f" z="%.5f"/>' % tuple(p) for p in pts.tolist())
            f.write("</vertices><triangles>")
            f.writelines('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t) for t in faces.tolist())
            f.write('</triangles></mesh></object></resources><build><item objectid="1" transform="1 0 0 0 1 0 0 0 1 128 128 0"/></build></model>')
            f.flush()
            f.detach()


# ---------------------------------------------------------------- G-Code
WORD = re.compile(r"([XYZEIJR])(-?\d*\.?\d+)")


def gcode_lines(path):
    if path.name.lower().endswith(".3mf"):
        with zipfile.ZipFile(path) as z:
            inner = sorted(n for n in z.namelist() if n.lower().endswith(".gcode"))
            if not inner:
                raise MeshError("Kein G-Code in der Datei")
            with z.open(inner[0]) as f:
                yield from io.TextIOWrapper(f, "utf-8", errors="replace")
    else:
        with open(path, encoding="utf-8", errors="replace") as f:
            yield from f


def load_gcode(path):
    x = y = z = e = 0.0
    absolute = abs_e = True
    seg = []
    for line in gcode_lines(path):
        cmd = line[:4].split(" ")[0].rstrip()
        if cmd in ("G1", "G0", "G2", "G3"):
            w = dict(WORD.findall(line.split(";", 1)[0]))
            nx, ny, nz = x, y, z
            if absolute:
                nx, ny, nz = float(w.get("X", x)), float(w.get("Y", y)), float(w.get("Z", z))
            else:
                nx, ny, nz = x + float(w.get("X", 0)), y + float(w.get("Y", 0)), z + float(w.get("Z", 0))
            de = 0.0
            if "E" in w:
                ne = float(w["E"])
                de = ne - e if abs_e else ne
                e = ne if abs_e else e
            if de > 0 and (nx != x or ny != y):
                if cmd in ("G2", "G3") and ("I" in w or "J" in w):
                    cx, cy = x + float(w.get("I", 0)), y + float(w.get("J", 0))
                    r = math.hypot(x - cx, y - cy)
                    a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                    if cmd == "G2" and a1 >= a0:
                        a1 -= 2 * math.pi
                    if cmd == "G3" and a1 <= a0:
                        a1 += 2 * math.pi
                    n = max(1, min(48, int(abs(a1 - a0) * max(r, 1) / 1.0)))
                    px, py = x, y
                    for k in range(1, n + 1):
                        a = a0 + (a1 - a0) * k / n
                        qx, qy = (nx, ny) if k == n else (cx + r * math.cos(a), cy + r * math.sin(a))
                        seg.append((px, py, nz, qx, qy, nz))
                        px, py = qx, qy
                else:
                    seg.append((x, y, z, nx, ny, nz))
                if len(seg) >= MAX_SEGMENTS:
                    break
            x, y, z = nx, ny, nz
        elif cmd == "G90":
            absolute = abs_e = True
        elif cmd == "G91":
            absolute = abs_e = False
        elif cmd == "M82":
            abs_e = True
        elif cmd == "M83":
            abs_e = False
        elif cmd == "G92":
            w = dict(WORD.findall(line.split(";", 1)[0]))
            e = float(w.get("E", 0 if not w else e))
            x, y, z = float(w.get("X", x)), float(w.get("Y", y)), float(w.get("Z", z))
    if not seg:
        raise MeshError("G-Code enthält keine Druckbahnen")
    return np.array(seg, dtype=np.float32)


def ribbons(seg, width=0.45, limit=250_000):
    """Druckbahnen als schmale Bänder, damit sie sich wie ein Modell zeichnen lassen."""
    seg = seg[:: max(1, math.ceil(len(seg) / limit))].astype(np.float64)
    a, b = seg[:, :3], seg[:, 3:]
    d = (b - a)[:, :2]
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    side = np.stack([-d[:, 1], d[:, 0], np.zeros(len(d))], 1) * width / 2
    down = np.array([0, 0, 0.25])
    return np.concatenate([np.stack([a - side, b - side, b + side], 1), np.stack([a - side, b + side, a + side], 1),
                           np.stack([a, b, b - down], 1), np.stack([a, b - down, a - down], 1)])


# ---------------------------------------------------------------- Vorschaubild
def _count_up(n):
    """0..n0-1, 0..n1-1, ... hintereinander."""
    total = np.cumsum(n)
    return np.arange(total[-1] if len(total) else 0) - np.repeat(total - n, n)


def render(tris, size=480, color=(255, 150, 40)):
    """Einfacher Tiefenpuffer in NumPy; liefert ein RGBA-Bild."""
    from PIL import Image

    s = size * 2
    pts = tris.astype(np.float64)
    lo, hi = pts.reshape(-1, 3).min(0), pts.reshape(-1, 3).max(0)
    pts = pts - (lo + hi) / 2
    az, el = math.radians(-35), math.radians(28)
    right = np.array([math.cos(az), math.sin(az), 0])
    toward = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    up = np.cross(toward, right)
    p = np.stack([pts @ right, pts @ up, pts @ toward], axis=-1)
    a, b = p[..., :2].reshape(-1, 2).min(0), p[..., :2].reshape(-1, 2).max(0)
    f = s * 0.88 / max(float((b - a).max()), 1e-9)
    p[..., :2] = (p[..., :2] - (a + b) / 2) * f + s / 2
    p[..., 2] *= f
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    n *= np.where(n[:, 2:] < 0, -1, 1)
    light = np.array([-0.45, 0.65, 0.61])
    shade = 0.30 + 0.62 * np.clip(n @ light, 0, 1) + 0.12 * n[:, 2]
    depth = np.full(s * s, -np.inf)
    img = np.zeros(s * s)
    p[..., 1] = s - p[..., 1]
    # Je Dreieck die Bildzeilen, je Zeile die Spanne der Pixel: Aufwand entspricht der sichtbaren Fläche
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    ok = np.abs(det) > 1e-6
    p, e1, e2, det, shade = p[ok], e1[ok], e2[ok], det[ok], shade[ok]
    zx = (e1[:, 2] * e2[:, 1] - e1[:, 1] * e2[:, 2]) / det
    zy = (e1[:, 0] * e2[:, 2] - e1[:, 2] * e2[:, 0]) / det
    top = np.ceil(p[..., 1].min(1) - 0.5).astype(int)
    rows = np.maximum(np.floor(p[..., 1].max(1) - 0.5).astype(int) - top + 1, 0)
    area = np.cumsum(np.abs(det) / 2 + rows)
    cuts = np.searchsorted(area, np.arange(3e6, area[-1] + 3e6, 3e6), side="right") if len(area) else []
    start = 0
    for stop in [*cuts, len(p)]:
        stop = max(min(int(stop), len(p)), min(start + 1, len(p)))
        t = np.repeat(np.arange(start, stop), rows[start:stop])
        if len(t):
            y = top[t] + _count_up(rows[start:stop])
            yc = y + 0.5
            left, right_ = np.full(len(t), np.inf), np.full(len(t), -np.inf)
            for i, j in ((0, 1), (1, 2), (2, 0)):
                ya, yb = p[t, i, 1], p[t, j, 1]
                hit = (np.minimum(ya, yb) <= yc) & (yc <= np.maximum(ya, yb)) & (ya != yb)
                x = p[t, i, 0] + (yc - ya) / np.where(ya == yb, 1, yb - ya) * (p[t, j, 0] - p[t, i, 0])
                left, right_ = np.where(hit, np.minimum(left, x), left), np.where(hit, np.maximum(right_, x), right_)
            good = right_ >= left
            t, y, left, right_ = t[good], y[good], left[good], right_[good]
            x0 = np.ceil(left - 0.5).astype(int)
            n_px = np.maximum(np.floor(right_ - 0.5).astype(int) - x0 + 1, 0)
            x = np.repeat(x0, n_px) + _count_up(n_px)
            t, y = np.repeat(t, n_px), np.repeat(y, n_px)
            z = p[t, 0, 2] + (x + 0.5 - p[t, 0, 0]) * zx[t] + (y + 0.5 - p[t, 0, 1]) * zy[t]
            idx = np.clip(y, 0, s - 1) * s + np.clip(x, 0, s - 1)
            order = np.argsort(z)
            idx, z, t = idx[order], z[order], t[order]
            last = np.zeros(s * s, dtype=np.int64) - 1
            np.maximum.at(last, idx, np.arange(len(idx)))
            px = np.nonzero(last >= 0)[0]
            sel = last[px]
            better = z[sel] > depth[px]
            depth[px[better]], img[px[better]] = z[sel[better]], shade[t[sel[better]]]
        start = stop
        if start >= len(p):
            break
    out = np.zeros((s * s, 4), np.uint8)
    hit = np.isfinite(depth)
    out[hit, :3] = np.clip(np.array(color)[None] * img[hit, None], 0, 255)
    out[hit, 3] = 255
    return Image.fromarray(out.reshape(s, s, 4)).resize((size, size), Image.Resampling.BOX)


# ---------------------------------------------------------------- Aufruf
def convert(src, ext, job, dst):
    src, dst = Path(src), Path(dst)
    if job == "gcode":
        seg = load_gcode(src)
        p = seg.reshape(-1, 3)
        write(dst, {"fmt": "l4", "n": len(seg), "min": p.min(0).tolist(), "max": p.max(0).tolist()},
              seg.astype("<f4").tobytes())
        render(ribbons(seg)).save(str(dst) + ".png")
        return
    tris = load(src, ext)
    info = {"tri": len(tris), "vol": volume(tris)}
    if job == "preview2":
        small = simplify(tris)
        write_mesh(dst, small, info, True)
        render(small).save(str(dst) + ".png")
    elif job == "full":
        write_mesh(dst, tris, info, False)
    elif job == "3mf":
        write_3mf(dst, tris, src.stem)


def limit_memory():
    """Grenze für diese eine Umwandlung, damit eine riesige Datei nicht den ganzen Server lahmlegt. Nur Linux."""
    if not sys.platform.startswith("linux"):
        return
    import resource
    mb = int(os.environ.get("PREVIEW_MEMORY_MB") or 0)
    if not mb:
        total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        try:
            total = min(total, int(Path("/sys/fs/cgroup/memory.max").read_text()))
        except (OSError, ValueError):
            pass  # keine Grenze für den Container
        mb = min(4096, max(1024, total // 2**21))  # höchstens die Hälfte
    hard = resource.getrlimit(resource.RLIMIT_DATA)[1]
    want = mb * 2**20
    resource.setrlimit(resource.RLIMIT_DATA, (want if hard == resource.RLIM_INFINITY else min(want, hard), hard))


if __name__ == "__main__":
    limit_memory()
    try:
        convert(*sys.argv[1:5])
    except MeshError as err:
        print(err, file=sys.stderr)
        sys.exit(3)
    except MemoryError:
        sys.exit(4)
    except OSError as err:
        if not temporary(err):
            raise
        print(err, file=sys.stderr)
        sys.exit(5)
