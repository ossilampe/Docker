"""Abgleich mit eigenen Kalenderservern, gegen einen nachgebauten CalDAV-Server."""
import base64
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import caldav, db, google, ical, main  # noqa: E402
from app.abgleich import SyncError  # noqa: E402

PW, HOME, CAL, ABO = "geheim-123", "/dav/cal/anna/", "/dav/cal/anna/familie/", "/dav/cal/anna/abo/"
AUTH = "Basic " + base64.b64encode(b"anna:server-pw").decode()


def day(n):
    return (date.today() + timedelta(n)).isoformat()


def d(n):
    return day(n).replace("-", "")


def ics(uid, *lines, extra=()):
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VEVENT", f"UID:{uid}", *lines, "END:VEVENT", *extra, "END:VCALENDAR", ""])


class Fake:
    def __init__(self):
        self.files, self.n, self.calls, self.down, self.expanded, self.before = {}, 1, [], None, {}, None
        self.write = {CAL: True, ABO: True}

    def put(self, path, text):
        self.n += 1
        self.files[path] = (f'"{self.n}"', text)

    def send(self, method, url, headers, data=None):
        if self.down:
            raise SyncError("caldav_netz", wait=True)
        assert url.startswith("http://dav.test:80/") and "server-pw" not in url
        path, body = url[len("http://dav.test:80"):], (data or b"").decode()
        self.calls.append((method, path))
        if headers["authorization"] != AUTH:
            return 401, {}, ""
        answer = lambda items: (207, {}, '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:s="http://calendarserver.org/ns/">' + "".join(
            f"<d:response><d:href>{h}</d:href><d:propstat><d:prop>{p}</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>" for h, p in items) + "</d:multistatus>")
        if method == "PROPFIND":
            if "principal" in body:
                if path == "/":
                    return 405, {}, ""
                if path == "/dav.php/":
                    return 301, {"location": "/dav/"}, ""
                return answer([(path, "<d:current-user-principal><d:href>http://boese.example/dav/p/anna/</d:href></d:current-user-principal>")])
            if "home-set" in body:
                assert path == "/dav/p/anna/"
                return answer([(path, f"<c:calendar-home-set><d:href>{HOME}</d:href></c:calendar-home-set>")])
            if "getctag" in body:
                return answer([(path, f"<s:getctag>{self.n}</s:getctag>")])
            kind = "<d:resourcetype><d:collection/><c:calendar/></d:resourcetype>"
            may = lambda p: "<d:current-user-privilege-set><d:privilege><d:read/></d:privilege>" + ("<d:privilege><d:write/></d:privilege>" if self.write[p] else "") + "</d:current-user-privilege-set>"
            return answer([(HOME, "<d:resourcetype><d:collection/></d:resourcetype>"), (CAL, f"{kind}<d:displayname>Familie</d:displayname>{may(CAL)}"),
                           (ABO, f"{kind}<d:displayname>Abo</d:displayname>{may(ABO)}"),
                           (HOME + "todo/", kind + '<c:supported-calendar-component-set><c:comp name="VTODO"/></c:supported-calendar-component-set>')])
        if method == "REPORT" and "calendar-query" in body:
            return answer([(h, f"<d:getetag>{e}</d:getetag>") for h, (e, _) in self.files.items() if h.startswith(path)])
        if method == "REPORT":
            esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;")
            return answer([(h, f"<d:getetag>{self.files[h][0]}</d:getetag><c:calendar-data>{esc(self.expanded[h] if 'expand' in body else self.files[h][1])}</c:calendar-data>")
                           for h in re.findall(r"<d:href>(.*?)</d:href>", body)])
        old = self.files.get(path)
        if method == "GET":
            return (200, {"etag": old[0]}, old[1]) if old else (404, {}, "")
        if self.before:
            self.before, go = None, self.before
            go()
            old = self.files.get(path)
        if not self.write[path.rpartition("/")[0] + "/"]:
            return 403, {}, ""
        if ("if-match" in headers and (not old or old[0] != headers["if-match"])) or ("if-none-match" in headers and old):
            return 412, {}, ""
        if method == "DELETE":
            self.n += 1
            return (204, {}, "") if self.files.pop(path, None) else (404, {}, "")
        ical.read(body)
        assert all(len(x.encode()) <= 75 for x in body.split("\r\n"))
        self.put(path, body)
        return 201, {"etag": self.files[path][0]}, ""


@pytest.fixture
def s(tmp_path, monkeypatch):
    fake = Fake()
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(caldav, "send", fake.send)
    with TestClient(main.app, headers={"x-notiz-copilot": "1"}) as c:
        c.post("/api/v1/setup", json={"name": "Anna", "password": PW})
        fake.c = c
        yield fake


def join(s, cal=CAL, **kw):
    r = s.c.put("/api/v1/caldav", json={"url": "http://dav.test:80", "username": "anna", "password": "server-pw"})
    assert r.json() == {"url": "http://dav.test:80", "username": "anna"}, r.text
    r = s.c.post("/api/v1/caldav/calendars", json={"id": cal, **kw})
    assert r.status_code == 200 and r.json()["sync_error"] is None, r.text
    return r.json()


def sync(s):
    return {c["name"]: c["sync_error"] for c in s.c.post("/api/v1/caldav/sync").json()}


def notes(s, archive=False):
    return {n["title"]: n for n in s.c.get("/api/v1/notes", params={"kind": "termin", "archive": archive}).json()}


def change(s, who, **kw):
    n = s.c.get(f"/api/v1/notes/{notes(s)[who]['id']}").json()
    keys = ("kind", "title", "body", "calendar", "starts", "ends", "all_day", "freq", "every", "until", "place", "rev")
    return s.c.put(f"/api/v1/notes/{n['id']}", json={**{k: n[k] for k in keys}, **kw})


def new(s, cal, title="Neu", **kw):
    r = s.c.post("/api/v1/notes", json={"kind": "termin", "title": title, "calendar": cal, "starts": day(3) + "T18:00", "ends": day(3) + "T19:00", **kw})
    assert r.status_code == 200, r.text
    return r.json()


ARZT = ics("a", "DTSTART;TZID=Europe/Berlin:20270110T090000", "DURATION:PT45M", "SUMMARY:Zahnarzt\\, Dr. A", 'ATTENDEE;CN="A: B";X=1:mailto:a@example.com',
           "BEGIN:VALARM", "TRIGGER:-PT15M", "DESCRIPTION:Alarm", "END:VALARM")


def test_both_directions(s):
    s.put(CAL + "a.ics", ARZT)
    cal = join(s)
    n = notes(s)["Zahnarzt, Dr. A"]
    assert (n["starts"], n["ends"], cal["name"], cal["count"]) == ("2027-01-10T09:00", "2027-01-10T09:45", "Familie", 1)
    assert change(s, "Zahnarzt, Dr. A", title="Zahnarzt; neu", body="Eins\nZwei " + "ä" * 80, starts="2027-01-11T10:00", ends="2027-01-11T11:00").status_code == 200
    sync(s)
    text = s.files[CAL + "a.ics"][1]
    assert 'ATTENDEE;CN="A: B";X=1:mailto:a@example.com' in text and "TRIGGER:-PT15M" in text and "DURATION" not in text
    assert "DTSTART;TZID=Europe/Berlin:20270111T100000" in text and "BEGIN:VTIMEZONE" in text and "SUMMARY:Zahnarzt\\; neu" in text
    assert notes(s)["Zahnarzt; neu"]["body"] == "Eins\nZwei " + "ä" * 80
    new(s, cal["id"], freq="woche", every=2, until=day(60))
    sync(s)
    assert len(s.files) == 2 and "RRULE:FREQ=WEEKLY;INTERVAL=2;UNTIL=" in next(t for _, t in s.files.values() if "SUMMARY:Neu" in t)
    s.calls.clear()
    sync(s)
    assert s.calls == [("PROPFIND", CAL)]  # in Ruhe wird nur nach Neuem gefragt
    s.c.delete(f"/api/v1/notes/{notes(s)['Neu']['id']}")
    sync(s)
    assert list(s.files) == [CAL + "a.ics"]


def test_archive_and_restore_keep_everything(s):
    s.put(CAL + "a.ics", ARZT)
    join(s)
    n = notes(s)["Zahnarzt, Dr. A"]
    s.c.delete(f"/api/v1/notes/{n['id']}")
    sync(s)
    assert not s.files and "Zahnarzt, Dr. A" in notes(s, True)
    s.c.post(f"/api/v1/archive/{n['id']}/restore")
    sync(s)
    assert "ATTENDEE" in s.files[CAL + "a.ics"][1]
    del s.files[CAL + "a.ics"]  # auf dem Server gelöscht
    s.n += 1
    sync(s)
    s.put(CAL + "a.ics", ARZT)  # und dort zurückgeholt
    s.c.delete("/api/v1/archive")
    sync(s)
    assert list(s.files) == [CAL + "a.ics"] and "Zahnarzt, Dr. A" in notes(s)


KURS = ics("k", "DTSTART;TZID=Europe/Berlin:20261005T100000", "DTEND;TZID=Europe/Berlin:20261005T110000", "RRULE:FREQ=WEEKLY", "SUMMARY:Kurs",
           "EXDATE;TZID=Europe/Berlin:20261012T100000", extra=["BEGIN:VEVENT", "UID:k", "RECURRENCE-ID;TZID=Europe/Berlin:20261019T100000", "SUMMARY:Verschoben",
           "DTSTART;TZID=Europe/Berlin:20261020T120000", "DTEND;TZID=Europe/Berlin:20261020T130000", "END:VEVENT"])
AUS = ics("k", "RECURRENCE-ID:20261005T080000Z", "DTSTART:20261005T080000Z", "DTEND:20261005T090000Z", extra=[
    "BEGIN:VEVENT", "UID:k", "RECURRENCE-ID:20261019T080000Z", "DTSTART:20261020T100000Z", "END:VEVENT",
    "BEGIN:VEVENT", "UID:k", "RECURRENCE-ID:20261026T090000Z", "DTSTART:20261026T090000Z", "END:VEVENT"])


def test_series(s):
    s.put(CAL + "k.ics", KURS)
    s.expanded[CAL + "k.ics"] = AUS
    join(s)
    found = [(e["title"], e["at"]) for e in s.c.get("/api/v1/events?start=2026-10-01&end=2026-10-31").json()]
    assert found == [("Kurs", "2026-10-05T10:00"), ("Verschoben", "2026-10-20T12:00"), ("Kurs", "2026-10-26T10:00")]
    assert change(s, "Kurs", title="Kurs neu", starts="2027-01-01T10:00", ends="2027-01-01T11:00").json()["starts"] == "2026-10-05T10:00"
    sync(s)
    assert "SUMMARY:Kurs neu" in s.files[CAL + "k.ics"][1] and "RRULE:FREQ=WEEKLY\r\n" in s.files[CAL + "k.ics"][1]
    i = notes(s)["Verschoben"]["id"]
    s.c.delete(f"/api/v1/notes/{i}")
    caldav.service.sync(1, False)
    text = s.files[CAL + "k.ics"][1]
    assert "Verschoben" not in text and "EXDATE;TZID=Europe/Berlin:20261019T100000" in text
    s.c.post(f"/api/v1/archive/{i}/restore")  # noch vor dem nächsten Holen zurück
    caldav.service.sync(1, False)
    text = s.files[CAL + "k.ics"][1]
    assert "RECURRENCE-ID;TZID=Europe/Berlin:20261019T100000" in text and "EXDATE;TZID=Europe/Berlin:20261019T100000" not in text and "EXDATE;TZID=Europe/Berlin:20261012T100000" in text


def test_also_under_appointments(s):
    s.put(ABO + "k.ics", KURS)
    s.expanded[ABO + "k.ics"] = AUS
    join(s, ABO, readonly=True)
    found = lambda tool="termine": [e["title"] for e in s.c.get(f"/api/v1/events?start=2026-10-01&end=2026-10-31&tool={tool}").json()]
    count = lambda: s.c.get("/api/v1/overview").json()["tools"]["termine"]["count"]
    mark = lambda i, on: s.c.patch(f"/api/v1/notes/{i}/listed", json={"listed": on}).status_code
    kurs, einzeln = notes(s)["Kurs"], notes(s)["Verschoben"]
    assert found() == [] and count() == 0 and mark(einzeln["id"], True) == 200
    assert found() == ["Verschoben"] and count() == 1
    assert mark(kurs["id"], True) == 200 and mark(einzeln["id"], False) == 200
    assert found() == found("kalender") == ["Kurs", "Verschoben", "Kurs"] and count() == 2  # die Serie nimmt ihre Ausnahmen mit
    assert notes(s)["Kurs"]["rev"] == kurs["rev"] and notes(s)["Kurs"]["listed"]
    s.put(ABO + "k.ics", KURS.replace("SUMMARY:Kurs", "SUMMARY:Kurs B"))
    sync(s)
    assert "Kurs B" in found() and not {m for m, _ in s.calls} & {"PUT", "DELETE"}  # das Häkchen übersteht den Abgleich
    saved = s.c.get("/api/v1/backup").json()
    assert {e["title"]: e["listed"] for e in saved["entries"]} == {"Kurs B": 1, "Verschoben": 0}
    s.c.delete("/api/v1/caldav")
    db.run("DELETE FROM notes")
    assert s.c.post("/api/v1/backup", json=saved).json()["added"] == 2 and "Kurs B" in found()
    i = s.c.post("/api/v1/notes", json={"kind": "notiz", "title": "N"}).json()["id"]
    assert mark(i, True) == 400


def test_both_sides_changed(s):
    s.put(CAL + "a.ics", ARZT)
    join(s)
    change(s, "Zahnarzt, Dr. A", title="Von hier")
    s.before = lambda: s.put(CAL + "a.ics", ARZT.replace("DURATION", "LOCATION:Von dort\r\nDURATION"))  # genau zwischen Holen und Schreiben
    sync(s)
    sync(s)
    text = s.files[CAL + "a.ics"][1]
    assert "SUMMARY:Von hier" in text and "LOCATION:Von dort" in text and notes(s)["Von hier"]["place"] == "Von dort"
    change(s, "Von hier", title="Alt")
    s.put(CAL + "a.ics", ARZT.replace("DURATION", "LAST-MODIFIED:20990101T000000Z\r\nDURATION"))
    sync(s)
    assert list(notes(s)) == ["Zahnarzt, Dr. A"]  # die jüngere Änderung vom Server gilt


def test_read_only_never_writes(s):
    s.put(ABO + "a.ics", ARZT)
    s.write[CAL] = False
    cal = join(s, ABO, readonly=True)
    n = notes(s)["Zahnarzt, Dr. A"]
    assert cal["readonly"] and change(s, "Zahnarzt, Dr. A", title="x").status_code == 403 and s.c.delete(f"/api/v1/notes/{n['id']}").status_code == 403
    assert s.c.post("/api/v1/caldav/calendars", json={"id": CAL}).json()["readonly"]  # der Server erlaubt dort nichts
    assert s.c.post("/api/v1/caldav/calendars", json={"id": CAL}).json()["detail"] == "caldav_doppelt"
    s.c.delete(f"/api/v1/calendars/{cal['id']}")
    sync(s)
    assert ABO + "a.ics" in s.files and not {m for m, _ in s.calls} & {"PUT", "DELETE"}


def test_move_and_disconnect(s):
    s.put(CAL + "a.ics", ARZT)
    join(s)
    abo = s.c.post("/api/v1/caldav/calendars", json={"id": ABO}).json()
    change(s, "Zahnarzt, Dr. A", calendar=abo["id"])
    sync(s)
    assert len(s.files) == 1 and next(iter(s.files)).startswith(ABO) and "ATTENDEE" in next(iter(s.files.values()))[1]
    google.service.sync(1)  # rührt Kalender eigener Server nicht an
    own = next(c["id"] for c in s.c.get("/api/v1/calendars").json() if c["tool"] == "kalender" and not c["google_id"])
    change(s, "Zahnarzt, Dr. A", calendar=own)
    sync(s)
    assert not s.files
    change(s, "Zahnarzt, Dr. A", calendar=abo["id"])
    sync(s)
    assert len(s.files) == 1 and s.c.delete("/api/v1/caldav").status_code == 200
    s.c.delete(f"/api/v1/notes/{notes(s)['Zahnarzt, Dr. A']['id']}")
    s.c.delete("/api/v1/archive")
    assert len(s.files) == 1 and not caldav.service.waiting(1) and s.c.get("/api/v1/caldav").json() == {"url": None, "username": None}


def test_errors_and_broken_files(s):
    s.put(CAL + "kaputt.ics", "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nEND:VCALENDAR")
    s.put(CAL + "ohne.ics", ics("o", "SUMMARY:Ohne Beginn"))
    s.put(CAL + "abgesagt.ics", ics("x", "DTSTART;VALUE=DATE:20270101", "STATUS:CANCELLED"))
    s.put(CAL + "gut.ics", ics("g", "DTSTART;VALUE=DATE:20270101", "SUMMARY:Gut \\n& schön"))
    cal = join(s)
    assert [(n["title"], n["starts"], n["ends"]) for n in notes(s).values()] == [("Gut \n& schön", "2027-01-01", "2027-01-01")]
    s.down = True
    new(s, cal["id"])
    assert sync(s)["Familie"] == "caldav_netz" and caldav.service.waiting(1)
    s.down = None
    assert sync(s)["Familie"] is None and len(s.files) == 5
    s.write[CAL] = False
    change(s, "Neu", title="Darf nicht")
    assert sync(s)["Familie"] == "caldav_rechte"
    db.run("UPDATE dav_accounts SET password='falsch'")
    assert sync(s)["Familie"] == "caldav_anmeldung" and s.c.get("/api/v1/caldav/calendars").json()["detail"] == "caldav_anmeldung"
    assert "Neu" not in notes(s)  # nichts verschwindet durch Fehler
    assert "Darf nicht" in notes(s)


def test_password_stays_secret(s):
    join(s)
    token = s.c.post("/api/v1/tokens", json={"name": "App", "scope": "schreiben"}).json()["token"]
    for path in ("/caldav", "/calendars", "/backup", "/me", "/caldav/calendars"):
        assert "server-pw" not in s.c.get("/api/v1" + path).text
    with TestClient(main.app) as other:
        for call in (other.get("/api/v1/caldav", headers={"authorization": "Bearer " + token}), other.get("/api/v1/caldav")):
            assert call.status_code in (401, 403)
    s.c.post("/api/v1/users", json={"name": "Ben", "password": PW})
    with TestClient(main.app, headers={"x-notiz-copilot": "1"}) as ben:
        ben.post("/api/v1/login", json={"name": "Ben", "password": PW})
        assert ben.get("/api/v1/caldav").json()["url"] is None and ben.get("/api/v1/caldav/calendars").status_code == 400


def test_addresses(monkeypatch):
    assert caldav.address("192.168.1.5:6769/dav.php") == ("http://192.168.1.5:6769", "/dav.php")
    assert caldav.address("kalender.example.org") == ("https://kalender.example.org", "/")
    for bad in ("ftp://x/", "http://a:b@x/", "http://", "http://x y/", "file:///etc/passwd", "http://x:99999/"):
        with pytest.raises(SyncError):
            caldav.address(bad)
    for ip, good in (("127.0.0.1", 0), ("169.254.169.254", 0), ("::1", 0), ("::ffff:127.0.0.1", 0), ("0.0.0.0", 0), ("192.168.1.5", 1), ("10.0.0.1", 1)):
        monkeypatch.setattr(caldav.socket, "getaddrinfo", lambda *a, ip=ip, **k: [(0, 0, 0, "", (ip, 80))])
        if good:
            caldav.reachable("http://x/")
        else:
            with pytest.raises(SyncError, match="caldav_adresse"):
                caldav.reachable("http://x/")
    with pytest.raises(SyncError):
        caldav.answers('<!DOCTYPE x [<!ENTITY a "b">]><x/>')
    # Umleitung auf einen fremden Rechner: der Zugang geht nicht mit
    hosts = []
    monkeypatch.setattr(caldav, "send", lambda m, url, *a: (hosts.append(url.split("/")[2]), (301, {"location": "http://fremd.example/dav/"}, ""))[1])
    with pytest.raises(SyncError, match="caldav_adresse"):
        caldav.discover("http://dav.test/", "a", "b")
    assert set(hosts) == {"dav.test"}


def test_calendar_files():
    text = ics("u", "SUMMARY:a\u2028b\x85c", "X-LANG:" + "€" * 200, "DTSTART;TZID=W. Europe Standard Time:20270701T100000")
    root = ical.read(text.replace("€€€€", "€€\r\n €€"))
    assert ical.read(root.text()).text() == root.text() and "€" * 200 in "".join(root.flat())
    ev = root.parts("VEVENT")[0]
    out, hard = ical.fields(ev, "Europe/Berlin")
    assert out["title"] == "a\u2028b\x85c" and out["starts"] == out["ends"] == "2027-07-01T10:00" and not hard
    for rule, simple in (("FREQ=WEEKLY", ("woche", 1, None)), ("FREQ=WEEKLY;BYDAY=TH", ("woche", 1, None)), ("FREQ=DAILY;COUNT=3", None), ("FREQ=MONTHLY;BYDAY=1MO", None), ("FREQ=WEEKLY;UNTIL=quatsch", None)):
        ev.put("RRULE", "RRULE:" + rule)
        out, hard = ical.fields(ev, "Europe/Berlin")
        assert hard == (simple is None) and (hard or (out["freq"], out["every"], out["until"]) == simple), rule
        assert ical.fields(ev, "America/New_York")[1]  # Serien aus einer anderen Zeitzone rechnet der Server aus
    assert "RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU" in ical.zone_lines("America/New_York", 2027).text()
    assert "TZOFFSETTO:+0530" in ical.zone_lines("Asia/Kolkata", 2027).text() and "RRULE" not in ical.zone_lines("Asia/Kolkata", 2027).text()
    for bad in ("", "BEGIN:VCALENDAR", "END:VCALENDAR", "Hallo", "BEGIN:VCALENDAR\nohne\nEND:VCALENDAR"):
        with pytest.raises(ValueError):
            ical.read(bad)
