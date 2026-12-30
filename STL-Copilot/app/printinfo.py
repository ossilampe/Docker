"""Druckangaben aus 3MF- und G-Code-Dateien: Zeit, Gewicht, Filamente, Einstellungen, Platten.

Zeit und Mengen gibt es nur in geslicten Dateien. Projektdateien nennen Filamente und Einstellungen, mehr nicht.
"""
import json
import logging
import re
import zipfile
from collections import Counter

from lxml import etree

from . import db, desktop, patience, scanner

log = logging.getLogger("stl-copilot.print")
VERSION = 1  # hochzählen, wenn sich die Auswertung ändert
EXTS = (".3mf", ".gcode.3mf", ".gcode", ".gco", ".g")
COLOR = re.compile(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?")
MAX_PART = 60_000_000
MAX_PAINT = 1_000_000_000


# ---------------------------------------------------------------- Hilfen
def _num(v):
    try:
        n = float(str(v).strip().rstrip("%"))
    except ValueError:
        return None
    return n if 0 < n < 1e12 else None


def _list(v):
    if isinstance(v, list):
        return [str(x).strip() for x in v]
    v = str(v or "").strip()
    return [x.strip().strip('"') for x in re.split(r"[;,]" if ";" not in v else ";", v)] if v else []


def _first(v):
    return next((x for x in _list(v) if x), None)


def _at(items, i):
    return (items[i] or None) if 0 <= i < len(items) else None


def _color(v):
    return v[:7].upper() if v and COLOR.fullmatch(v) else None


def seconds(text):
    """"1d 2h 3m 4s" in Sekunden."""
    part = {u: int(n) for n, u in re.findall(r"(\d+)\s*([dhms])", text)}
    return part.get("d", 0) * 86400 + part.get("h", 0) * 3600 + part.get("m", 0) * 60 + part.get("s", 0) or None


def _settings(conf):
    """Einheitliche Namen für Bambu Studio, OrcaSlicer und PrusaSlicer."""
    def get(*names):
        return next((x for x in (_first(conf.get(n)) for n in names) if x and x != "nil"), None)
    support = get("enable_support", "support_material")
    walls = _num(get("wall_loops", "perimeters"))
    return {"printer": get("printer_model", "printer_settings_id"), "process": get("print_settings_id"),
            "nozzle": _num(get("nozzle_diameter")), "layer": _num(get("layer_height")),
            "infill": get("sparse_infill_density", "fill_density"),
            "pattern": get("sparse_infill_pattern", "fill_pattern"), "walls": int(walls) if walls else None,
            "support": None if support is None else support not in ("0", "false"), "bed": get("curr_bed_type")}


def _filament(conf, i):
    """Filament Nummer i (ab 0) aus den Einstellungen."""
    def at(*names):
        return next((x for x in (_at(_list(conf.get(n)), i) for n in names) if x), None)
    name = at("filament_settings_id")
    return {"n": i + 1, "type": at("filament_type"), "color": _color(at("filament_colour", "extruder_colour")),
            "name": re.sub(r"\s*@.*$", "", name) if name else None, "vendor": at("filament_vendor"),
            "temp": _num(at("nozzle_temperature", "temperature")), "g": None, "m": None}


def _sum(values):
    values = [v for v in values if v]
    return round(sum(values), 2) if values else None


# ---------------------------------------------------------------- 3MF
def paint_states(code):
    """Filamente (ab 1) aus einer Farbbemalung. Der Text beschreibt einen Baum aus geteilten Dreiecken, von hinten gelesen."""
    digits = iter(code[::-1])
    out, todo = set(), 1
    try:
        while todo:
            todo -= 1
            d = int(next(digits), 16)
            if d & 3:
                todo += (d & 3) + 1
            else:
                state = d >> 2
                if state == 3:
                    more = int(next(digits), 16)
                    while more == 15:
                        state += 15
                        more = int(next(digits), 16)
                    state += more
                out.add(state)
    except (StopIteration, ValueError):
        pass
    return out - {0}


def _painted(z):
    codes, left = set(), MAX_PAINT
    for i in z.infolist():
        if not i.filename.lower().endswith(".model") or i.file_size > left:
            continue
        left -= i.file_size
        with z.open(i) as f:
            tail = b""
            while chunk := f.read(4_000_000):
                chunk = tail + chunk
                codes.update(re.findall(rb'paint_color="([0-9A-Fa-f]+)"', chunk))
                # ein angeschnittenes Attribut am Ende mit in den nächsten Block nehmen
                cut = chunk.rfind(b"<")
                tail = chunk[cut:] if cut >= 0 and len(chunk) - cut < 1_000_000 else b""
    used = set()
    for c in codes:
        used |= paint_states(c.decode())
    return used


def _xml(z, name, names):
    if name not in names or z.getinfo(names[name]).file_size > MAX_PART:
        return None
    try:
        return etree.fromstring(z.read(names[name]), etree.XMLParser(resolve_entities=False, no_network=True, recover=True))
    except etree.XMLSyntaxError:
        return None


def _meta(node):
    return {m.get("key"): m.get("value") for m in node.findall("metadata") if m.get("key")}


def _count(names):
    return [{"name": n, "count": c} for n, c in list(Counter(names).items())[:200]]


def _extruders(obj):
    """Filamente eines Objekts: Teile ohne eigene Angabe übernehmen die des Objekts."""
    own = _meta(obj).get("extruder") or "1"
    vals = [(_meta(p).get("extruder") or own) for p in obj.findall("part")
            if p.get("subtype", "normal_part") == "normal_part"] or [own]
    return {max(int(v), 1) for v in vals if v.isdigit()}


def _gcode_layers(z, name):
    with z.open(name) as f:
        m = re.search(rb"; total layer number: (\d+)", f.read(4000))
    return int(m[1]) if m else None


def from_3mf(path):
    with zipfile.ZipFile(path) as z:
        names = {n.lower().lstrip("/"): n for n in z.namelist()}
        conf = {}
        cfg = names.get("metadata/project_settings.config")
        if cfg and z.getinfo(cfg).file_size < MAX_PART:
            try:
                conf = json.loads(z.read(cfg))
            except ValueError:
                conf = {}
        slices, model = _xml(z, "metadata/slice_info.config", names), _xml(z, "metadata/model_settings.config", names)
        objects, plate_names, layout = {}, {}, []
        if model is not None:
            for o in model.findall("object"):
                objects[o.get("id")] = (_meta(o).get("name") or "", _extruders(o))
            for p in model.findall("plate"):
                m = _meta(p)
                n = int(m.get("plater_id") or len(layout) + 1)
                plate_names[n] = m.get("plater_name") or None
                layout.append((n, [_meta(i).get("object_id") for i in p.findall("model_instance")]))
        plates, fil = [], {}
        for p in slices.findall("plate") if slices is not None else []:
            m, used = _meta(p), []
            n = int(m.get("index") or len(plates) + 1)
            for f in p.findall("filament"):
                i = int(f.get("id") or 1)
                row = fil.setdefault(i, _filament(conf, i - 1))
                row["type"], row["color"] = f.get("type") or row["type"], _color(f.get("color")) or row["color"]
                g, length = _num(f.get("used_g")), _num(f.get("used_m"))
                row["g"], row["m"] = _sum([row["g"], g]), _sum([row["m"], length])
                used.append({"n": i, "g": g, "m": length})
            gcode = names.get(f"metadata/plate_{n}.gcode")
            plates.append({"n": n, "name": plate_names.get(n), "time": _num(m.get("prediction")), "g": _num(m.get("weight")),
                           "layers": _gcode_layers(z, gcode) if gcode else None, "filaments": used,
                           "objects": _count(o.get("name") or "" for o in p.findall("object"))})
        sliced = any(p["time"] or p["g"] for p in plates)
        if not sliced:
            plates, fil = [], {}
            for n, ids in layout:
                known = [objects[i] for i in ids if i in objects]
                plates.append({"n": n, "name": plate_names.get(n), "time": None, "g": None, "layers": None, "filaments": [],
                               "objects": _count(o[0] for o in known)})
            if _list(conf.get("filament_type")):
                on_plate = {i for _, ids in layout for i in ids if i in objects}
                used = set().union(*(objects[i][1] for i in on_plate or objects)) or {1}
                if len(_list(conf.get("filament_type"))) > 1:
                    used |= _painted(z)
                fil = {i: _filament(conf, i - 1) for i in used if i <= len(_list(conf.get("filament_type")))}
        for p in plates:
            p["image"] = f"metadata/plate_{p['n']}.png" in names
        title = {}
        main = names.get("3d/3dmodel.model")
        if main:
            with z.open(main) as f:
                head = f.read(200_000)
            root = etree.fromstring(head, etree.XMLParser(resolve_entities=False, no_network=True, recover=True))
            for m in root.iterfind("{*}metadata") if root is not None else []:
                title[m.get("name")] = (m.text or "").strip()[:200]
        out = {"sliced": sliced, "app": title.get("Application") or None, "title": title.get("ProfileTitle") or title.get("Title") or None,
               "designer": title.get("Designer") or None, **_settings(conf), "time": _sum(p["time"] for p in plates),
               "g": _sum(p["g"] for p in plates), "m": _sum(f["m"] for f in fil.values()),
               "layers": plates[0]["layers"] if len(plates) == 1 else None,
               "filaments": [fil[i] for i in sorted(fil)], "plates": plates}
        return out if sliced or conf else None


# ---------------------------------------------------------------- G-Code
def from_gcode(path):
    with open(path, "rb") as f:
        head = f.read(400_000)
        f.seek(0, 2)
        f.seek(max(len(head), f.tell() - 400_000))
        text = (head + b"\n" + f.read()).decode("utf-8", "replace")
    conf = dict(re.findall(r"^; ([a-z][a-z0-9_]*) = (.*?)\s*$", text, re.M))

    def find(pattern):
        m = re.search(pattern, text, re.M | re.I)
        return m[1].strip() if m else None
    time = find(r"^;\s*TIME:(\d+)")
    time = int(time) if time else seconds(find(r"total estimated time:\s*([^\n;]+)") or
                                          find(r"^; estimated printing time \(normal mode\) = (.+)$") or "")
    grams = _list(find(r"^; (?:total filament weight|filament used) \[g\]\s*[:=]\s*(.+)$"))
    length = _list(find(r"^; (?:total filament length|filament used) \[mm\]\s*[:=]\s*(.+)$"))
    metres = [(_num(x) or 0) / 1000 for x in length]
    cura = find(r"^;Filament used:\s*(.+)$")
    if cura and not metres:
        metres = [_num(x.strip().rstrip("m")) or 0 for x in cura.split(",")]
    fil = []
    for i in range(max(len(grams), len(metres))):
        g, m = _num(_at(grams, i) or 0), metres[i] if i < len(metres) else 0
        if g or m:
            fil.append({**_filament(conf, i), "g": g, "m": round(m, 2) or None})
    if not fil and _list(conf.get("filament_type")):
        fil = [_filament(conf, 0)]
    out = {"sliced": True, "app": find(r"^;\s*(?:generated (?:by|with)) ([^\n]+?)(?: on \d.*)?$") or find(r"^; ((?:BambuStudio|OrcaSlicer) \S+)"),
           "title": None, "designer": None, **_settings(conf), "time": time, "g": _sum(f["g"] for f in fil),
           "m": _sum(f["m"] for f in fil), "layers": None, "filaments": fil, "plates": []}
    layers = find(r"total layers? (?:number|count)\s*[:=]\s*(\d+)") or find(r"^;LAYER_COUNT:(\d+)")
    out["layers"] = int(layers) if layers else None
    out["layer"] = out["layer"] or _num(find(r"^;Layer height:\s*([\d.]+)") or 0)
    return out if time or fil or conf else None


# ---------------------------------------------------------------- Speicher
def short(info):
    """Das Wichtigste für Kacheln und Listen."""
    if not info:
        return None
    return {**{k: info[k] for k in ("sliced", "time", "g", "layer")}, "plates": len(info["plates"]) or 1,
            "filaments": [{"type": f["type"], "color": f["color"]} for f in info["filaments"]]}


def stored(entry):
    return db.one("SELECT data FROM print_info WHERE entry_id=? AND mtime=? AND size=? AND v=?",
                  entry["id"], entry["stamp"], entry["size"], VERSION)


def get(path, entry):
    """Vollständige Angaben oder None; das Ergebnis wird je Dateistand gemerkt."""
    if entry["ext"] not in EXTS or not entry["size"]:
        return None
    row = stored(entry)
    if row:
        return json.loads(row["data"])
    try:
        info = from_3mf(path) if entry["ext"].endswith(".3mf") else from_gcode(path)
    except OSError as err:
        # Laufwerk gerade nicht erreichbar: nicht merken
        log.warning("Nicht lesbar: %s (%s)", entry["rel"], err)
        return None
    except Exception as err:
        log.warning("Keine Druckangaben für %s: %r", entry["rel"], err)
        info = None
    db.run("INSERT OR REPLACE INTO print_info(entry_id,mtime,size,v,data,short) SELECT id,?,?,?,?,? FROM entries WHERE id=?",
           entry["stamp"], entry["size"], VERSION, json.dumps(info), json.dumps(short(info)), entry["id"])
    return info


def prepare(stop, roots):
    marks = ",".join("?" * len(EXTS))
    names = {r["id"]: r for r in db.all_("SELECT id,name FROM libraries")}
    for e in db.all_("SELECT e.* FROM entries e LEFT JOIN print_info p ON p.entry_id=e.id AND p.mtime=e.stamp AND p.size=e.size "
                     f"AND p.v=? WHERE e.is_dir=0 AND e.size>0 AND p.entry_id IS NULL AND e.ext IN ({marks})", VERSION, *EXTS):
        if stop.is_set():
            return
        if e["lib"] in roots and not desktop.cloud_only(f"{roots[e['lib']]}/{e['rel']}"):
            path = f"{roots[e['lib']]}/{e['rel']}"
            try:
                patience.check(e["lib"], path)
            except OSError as err:
                scanner.note(names[e["lib"]], e["rel"], err)
                continue
            get(path, e)


def plate_image(path, n):
    with zipfile.ZipFile(path) as z:
        want = f"metadata/plate_{n}.png"
        name = next((x for x in z.namelist() if x.lower().lstrip("/") == want), None)
        return z.read(name) if name and z.getinfo(name).file_size < 30_000_000 else None
