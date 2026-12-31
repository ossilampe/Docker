"""Vorschau auf dem PC mit Beispieldaten: python tests/demo.py ORDNER [PORT]. Anmeldung: Demo / demo-demo"""
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

os.environ.update(DATA_DIR=sys.argv[1], ADMIN_USER="Demo", ADMIN_PASSWORD="demo-demo")
sys.path.insert(0, str(Path(__file__).parent.parent))
import uvicorn  # noqa: E402
from app import db, kalender, main, notes  # noqa: E402

db.init()
if not db.one("SELECT 1 FROM users"):
    main.add_user("Demo", "demo-demo", "admin")
    u = {**db.one("SELECT * FROM users"), "prefs": {}, "can_write": True}
    c = {t + n: notes.create_category(notes.NewCategory(name=n, color=f, tool=t), u)["id"] for t, n, f in
         (("notizen", "Haushalt", "#4caf6e"), ("notizen", "Werkstatt", "#f28c1e"), ("notizen", "Garten", "#1fa3a3"),
          ("listen", "Haushalt", "#4caf6e"), ("listen", "Reisen", "#3b8eea"), ("todo", "Haushalt", "#4caf6e"), ("todo", "Werkstatt", "#f28c1e"))}
    links = notes.create_category(notes.NewCategory(name="Unterwegs", color="#8b6be8", tool="links"), u)["id"]
    day = lambda n: date.today() + timedelta(n)
    todo = lambda *t: [{"text": x.lstrip("x "), "done": x.startswith("x ")} for x in t]
    for kw in (
        dict(title="Wocheneinkauf", kind="liste", shop=True, category=c["listenHaushalt"], pinned=True, due=day(1),
             items=todo("2 l Milch", "6 Brötchen", "x Kaffee", "Äpfel", "x Spülmittel", "Nudeln", "Tomaten", "Käse", "Butter")),
        dict(title="Müllabfuhr", category=c["notizenHaushalt"], body="Papier jeden zweiten Mittwoch.\nBiotonne **freitags** rausstellen."),
        dict(title="Regal bauen", kind="todo", category=c["todoWerkstatt"], due=day(-2),
             items=todo("x Maße nehmen", "Bretter zuschneiden", "Kanten schleifen", "Ölen")),
        dict(title="Maße Werkbank", category=c["notizenWerkstatt"], body="- Breite 180 cm\n- Tiefe 70 cm\n- Höhe 92 cm\n\nPlatte: Buche, 40 mm"),
        dict(title="Pflanzplan Frühjahr", category=c["notizenGarten"], body="# Beet links\nZucchini, Salat, Radieschen\n# Beet rechts\nTomaten unter das Dach"),
        dict(title="Packliste", kind="liste", category=c["listenReisen"], due=day(20), items=todo("Ausweis", "Ladekabel", "Regenjacke")),
        dict(title="Haus", kind="todo", category=c["todoHaushalt"], items=[
            {"text": "Heizungswartung anrufen", "due": day(0), "star": True}, {"text": "Rauchmelder prüfen", "due": day(4)}, {"text": "Steuerunterlagen sortieren"}]),
        dict(title="Beispielseite", kind="link", url="https://example.com/", body="Nur zum Ausprobieren"),
        dict(title="Python-Doku", kind="link", url="https://docs.python.org/3/", pinned=True),
        dict(title="Wetter", kind="link", url="https://www.dwd.de/", category=links),
        dict(body="Idee: Klingel mit Bild aufs Tablet legen"),
    ):
        notes.create_note(notes.NoteIn(**kw), u)
    cal = {x["name"]: x["id"] for x in kalender.listing(u)}
    for tool, name, color in (("termine", "Müllabfuhr", "#4caf6e"), ("kalender", "Familie", "#f28c1e")):
        cal[name] = kalender.create(kalender.NewCalendar(tool=tool, name=name, color=color), u)["id"]
    for name, title, n, a, b, kw in (
        ("Termine", "Zahnarzt", 2, "09:30", "10:15", dict(place="Hauptstraße 5")), ("Termine", "Auto zum Service", 9, "08:00", "08:30", {}),
        ("Müllabfuhr", "Papiertonne", 1, "", "", dict(freq="woche", every=2)), ("Müllabfuhr", "Biotonne", 3, "", "", dict(freq="woche")),
        ("Kalender", "Besprechung", 0, "14:00", "15:00", {}), ("Kalender", "Sport", 1, "18:30", "20:00", dict(freq="woche")),
        ("Familie", "Geburtstag Oma", 6, "", "", dict(freq="jahr")), ("Familie", "Nachtfahrt", 4, "22:00", "+06:00", {})):
        end = day(n + b.startswith("+"))
        notes.create_note(notes.NoteIn(kind="termin", title=title, calendar=cal[name], all_day=not a, starts=f"{day(n)}T{a}" if a else str(day(n)),
                                       ends=f"{end}T{b.lstrip('+')}" if a else None, **kw), u)
    for t, d in (("Alte Einkaufsliste", 3), ("Angebot Dachrinne", 26)):
        n = notes.create_note(notes.NoteIn(title=t, body="Nicht mehr nötig.", category=c["notizenHaushalt"]), u)["id"]
        db.run("UPDATE notes SET archived=? WHERE id=?", int(time.time()) - d * 86400, n)
uvicorn.run(main.app, host="127.0.0.1", port=int(sys.argv[2]) if len(sys.argv) > 2 else 8098)
