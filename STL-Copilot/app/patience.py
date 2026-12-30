"""Zugriffe auf Laufwerke, die hängen bleiben können (Cloud-Ordner, Netzlaufwerke).

Ein hängender Zugriff lässt sich in Python nicht abbrechen. Er läuft deshalb in einem eigenen Thread, und nach einer
Wartezeit geht es ohne ihn weiter. Solange er hängt, wird dieselbe Stelle nicht noch einmal versucht.
"""
import errno
import threading
import time

WAIT = 30    # Sekunden ohne Fortschritt; eine schlafende Festplatte braucht zum Anlaufen gut 10
SHORT = 3    # so lange, wenn in derselben Bibliothek schon mehrere Zugriffe hängen
MANY = 3
MOST = 24    # ab hier gilt die Bibliothek als nicht erreichbar, bis sich etwas löst

_lock = threading.Lock()
_hanging = {}  # (Bibliothek, Stelle) -> Thread


class Stuck(OSError):
    def __init__(self):
        super().__init__(errno.ETIMEDOUT, "reagiert nicht")


def temporary(err):
    """Fehler vom Laufwerk; ohne Nummer (oder mit EINVAL) liegt es am Inhalt der Datei."""
    return isinstance(err, OSError) and err.errno not in (None, errno.EINVAL)


def hanging(group):
    """Stellen dieser Bibliothek, an denen gerade ein Zugriff hängt."""
    with _lock:
        for k in [k for k, t in _hanging.items() if not t.is_alive()]:
            del _hanging[k]
        return {k[1] for k in _hanging if k[0] == group}


def call(group, place, fn, *args, moved=None, wait=None):
    """fn(*args) mit Wartezeit, sonst Stuck. `moved` liefert einen Zähler: Solange er steigt, wird weiter gewartet.
    `place` ist die Stelle oder eine Funktion, die sie beim Hängenbleiben nennt."""
    stuck = hanging(group)
    if len(stuck) >= MOST or not callable(place) and place in stuck:
        raise Stuck
    limit = SHORT if len(stuck) >= MANY else wait or WAIT
    out = {}

    def work():
        try:
            out["value"] = fn(*args)
        except BaseException as err:
            out["error"] = err

    t = threading.Thread(target=work, daemon=True)
    t.start()
    last, since = moved and moved(), time.monotonic()
    while True:
        t.join(max(0.01, since + limit - time.monotonic()))
        if not t.is_alive():
            break
        now = moved and moved()
        if now != last:
            last, since = now, time.monotonic()
        elif time.monotonic() - since >= limit:
            with _lock:
                _hanging[(group, place() if callable(place) else place)] = t
            raise Stuck
    if "error" in out:
        raise out["error"]
    return out["value"]


def reads(group):
    """Lesen zählt getrennt: Hängende Inhalte sollen das Einlesen der Ordner nicht aufhalten."""
    return "inhalt", group


def _first_byte(path):
    with open(path, "rb") as f:
        f.read(1)


def check(group, path, wait=None):
    """OSError, wenn sich die Datei gerade nicht lesen lässt; Dateien nur in der Cloud fallen hier auf."""
    call(reads(group), str(path), _first_byte, path, wait=wait)
