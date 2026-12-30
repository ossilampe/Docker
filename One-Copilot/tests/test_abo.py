"""Kalender per Link abonnieren, gegen einen nachgebauten Anbieter."""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import abo, db, google, ical, main  # noqa: E402
from app.abgleich import SyncError  # noqa: E402

LINK = "https://abfall.test/kalender/geheim123.ics"
D = lambda n: (date.today() + timedelta(n)).strftime("%Y%m%d")
iso = lambda n: (date.today() + timedelta(n)).isoformat()


def ev(uid, title, start, *more):
    return "\r\n".join(["BEGIN:VEVENT", f"UID:{uid}", f"SUMMARY:{title}", start, *more, "BEGIN:VALARM", "TRIGGER:-PT15M", "END:VALARM", "END:VEVENT"])


def cal(*events, name="Abfall  Musterdorf"):
    return ("\ufeff" + "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", f"X-WR-CALNAME:{name}", *events, "END:VCALENDAR", ""])).encode()


BIO = ev("1", "Biomüll", f'DTSTART;TZID="W. Europe Standard Time":{D(3)}T060000', f'DTEND;TZID="W. Europe Standard Time":{D(3)}T061500')
REST = ev("2", "Restmüll", f"DTSTART;VALUE=DATE:{D(5)}")


@pytest.fixture
def s(tmp_path, monkeypatch):
    class Net:
        pages, calls = {LINK: (200, "", cal(BIO, REST))}, []
    net = Net()
    net.pages, net.calls = dict(Net.pages), []

    def get(url):
        net.calls.append(url)
        got = net.pages.get(url, (404, "", b""))
        if got is None:
            raise SyncError("abo_netz", wait=True)
        return got
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(abo, "get", get)
    with TestClient(main.app, headers={"x-notiz-copilot": "1"}) as c:
        c.post("/api/v1/setup", json={"name": "Anna", "password": "geheim-123"})
        net.c = c
        yield net


def add(s, url=LINK, **kw):
    return s.c.post("/api/v1/abos", json={"url": url, **kw})


def sync(s):
    return next(c for c in s.c.post("/api/v1/abos/sync").json() if c["host"])


def notes(s, archive=False):
    return {n["title"]: n for n in s.c.get("/api/v1/notes", params={"kind": "termin", "archive": archive}).json()}


def test_subscribe_and_follow(s):
    c = add(s, tool="termine").json()
    assert (c["name"], c["readonly"], c["count"], c["host"], c["sync_error"]) == ("Abfall Musterdorf", 1, 2, "abfall.test", None)
    n = notes(s)
    assert (n["Biomüll"]["starts"], n["Biomüll"]["ends"], n["Restmüll"]["starts"], n["Restmüll"]["all_day"]) == (iso(3) + "T06:00", iso(3) + "T06:15", iso(5), True)
    assert "geheim123" not in s.c.get("/api/v1/calendars").text + s.c.get("/api/v1/backup").text + s.c.get("/api/v1/overview").text
    assert add(s).status_code == 409 and s.c.delete(f"/api/v1/notes/{n['Biomüll']['id']}").status_code in (403, 405)
    s.c.patch(f"/api/v1/notes/{n['Biomüll']['id']}/listed", json={"listed": True})
    rev = n["Biomüll"]["rev"]
    assert sync(s)["sync_error"] is None and notes(s)["Biomüll"]["rev"] == rev and notes(s)["Biomüll"]["listed"]
    s.pages[LINK] = (200, "", cal(BIO.replace("T06", "T07"), ev("3", "Papier", f"DTSTART;VALUE=DATE:{D(9)}")))
    sync(s)
    n = notes(s)
    assert set(n) == {"Biomüll", "Papier"} and n["Biomüll"]["starts"][11:] == "07:00" and n["Biomüll"]["listed"]
    assert notes(s, True) == {} and db.all_("SELECT * FROM google_gone") == []  # Verschwundenes füllt das Archiv nicht


def test_problems_keep_the_appointments(s):
    add(s)
    for page, code in ((None, "abo_netz"), ((404, "", b""), "abo_ungueltig"), ((200, "", b"<html>"), "abo_ungueltig"), ((503, "", b""), "abo_netz"),
                       ((302, "http://abfall.test/x.ics", b""), "abo_adresse")):
        s.pages[LINK] = page
        assert sync(s)["sync_error"] == code and len(notes(s)) == 2
    s.pages[LINK] = (302, "/neu.ics", b"")
    s.pages["https://abfall.test/neu.ics"] = (200, "", cal(BIO))
    assert sync(s)["sync_error"] is None and set(notes(s)) == {"Biomüll"}


def test_remove(s):
    c = add(s).json()
    assert s.c.delete(f"/api/v1/calendars/{c['id']}").status_code == 200
    assert notes(s) == notes(s, True) == {} and db.all_("SELECT * FROM abos") == [] and db.all_("SELECT * FROM google_gone") == []
    assert add(s).status_code == 200


def test_links(s):
    a = abo.address
    assert a("webcal://x.test/a.ics") == a("x.test/a.ics") == a("https://x.test/a.ics#oben") == "https://x.test/a.ics"
    assert a("https://calendar.google.com/calendar/r?cid=webcal%3A%2F%2Fx.test%2Fa.ics%3Fb%3D1") == "https://x.test/a.ics?b=1"
    assert a("http://192.168.1.5/ü.ics?a=%20") == "http://192.168.1.5/%C3%BC.ics?a=%20"
    for bad in ("file:///etc/passwd", "ftp://x.test/a", "https://", "https://a:b@x.test/", "https://x.test/a b", "https://x.test:99999/", "https://[x/"):
        with pytest.raises(SyncError):
            a(bad)
    assert add(s, "https://abfall.test/nix").json()["detail"] == "abo_ungueltig" and s.c.get("/api/v1/overview").json()["tools"]["kalender"]["count"] == 0


def test_never_the_own_computer():
    for url in ("http://127.0.0.1:8080/", "http://localhost/", "http://169.254.169.254/", "http://[::1]/"):
        with pytest.raises(SyncError) as err:
            abo.get(url)
        assert err.value.code == "abo_adresse"


def test_google_and_own_server_leave_it_alone(s):
    add(s)
    google.service.sync(1)
    main.caldav.service.sync(1)
    assert [c["sync_error"] for c in s.c.get("/api/v1/calendars").json() if c["host"]] == [None]


def test_series(s):
    serie = ev("s", "Training", f"DTSTART;TZID=Europe/Berlin:{D(1)}T180000", "DURATION:PT1H", "RRULE:FREQ=DAILY;COUNT=5", f"EXDATE;TZID=Europe/Berlin:{D(2)}T180000")
    other = ev("s", "Training Halle 2", f"DTSTART;TZID=Europe/Berlin:{D(3)}T190000", "DURATION:PT1H", f"RECURRENCE-ID;TZID=Europe/Berlin:{D(3)}T180000")
    off = ev("s", "Training", f"DTSTART;TZID=Europe/Berlin:{D(4)}T180000", f"RECURRENCE-ID;TZID=Europe/Berlin:{D(4)}T180000", "STATUS:CANCELLED")
    year = ev("j", "Neujahr", "DTSTART;VALUE=DATE:20200101", "RRULE:FREQ=YEARLY")
    s.pages[LINK] = (200, "", cal(serie, other, off, year, ev("alt", "Uralt", "DTSTART;VALUE=DATE:20150101")))
    assert add(s).status_code == 200 and notes(s)["Neujahr"]["freq"] == "jahr" and "Uralt" not in notes(s)
    found = lambda: [(e["title"], e["at"]) for e in s.c.get(f"/api/v1/events?start={iso(0)}&end={iso(8)}").json() if e["title"] != "Neujahr"]
    want = [("Training", iso(1) + "T18:00"), ("Training Halle 2", iso(3) + "T19:00"), ("Training", iso(5) + "T18:00")]
    assert found() == want
    sync(s)
    assert found() == want


def setting(s, c, **kw):
    return s.c.put(f"/api/v1/calendars/{c['id']}", json={"name": c["name"], "color": c["color"], **kw})


def test_whole_days_and_back(s):
    night = ev("n", "Nacht", f"DTSTART;TZID=Europe/Berlin:{D(6)}T220000", f"DTEND;TZID=Europe/Berlin:{D(7)}T020000")
    trip = ev("r", "Reise", f"DTSTART;TZID=Europe/Berlin:{D(10)}T000000", f"DTEND;TZID=Europe/Berlin:{D(12)}T000000")
    serie = ev("s", "Serie", f"DTSTART;TZID=Europe/Berlin:{D(1)}T180000", "DURATION:PT1H", "RRULE:FREQ=DAILY;COUNT=3")
    s.pages[LINK] = (200, "", cal(BIO, REST, night, trip, serie))
    c = add(s).json()
    at = lambda: {(e["title"], e["at"], e["till"]) for e in s.c.get(f"/api/v1/events?start={iso(0)}&end={iso(20)}").json()}
    before = at()
    assert setting(s, c, all_day=True).status_code == 200
    days = {("Biomüll", iso(3), iso(3)), ("Restmüll", iso(5), iso(5)), ("Nacht", iso(6), iso(6)), ("Reise", iso(10), iso(11))} | {("Serie", iso(i), iso(i)) for i in (1, 2, 3)}
    assert at() == days
    rev = notes(s)["Biomüll"]["rev"]
    sync(s)
    assert at() == days and notes(s)["Biomüll"]["rev"] == rev
    setting(s, {**c, "name": "Müll"})  # ohne Angabe bleibt der Schalter
    assert sync(s)["all_day"] == 1 and at() == days
    setting(s, c, all_day=False)
    assert at() == before
    own = next(x for x in s.c.get("/api/v1/calendars").json() if not x["host"] and x["tool"] == "kalender")
    assert setting(s, own, all_day=True).status_code == 400


def test_calendar_always_under_appointments(s):
    c = add(s).json()
    found = lambda: {e["title"] for e in s.c.get(f"/api/v1/events?start={iso(0)}&end={iso(20)}&tool=termine").json()}
    count = lambda: s.c.get("/api/v1/overview").json()["tools"]["termine"]["count"]
    assert found() == set() and setting(s, c, listed=True).status_code == 200
    assert found() == {"Biomüll", "Restmüll"} and count() == 2
    s.pages[LINK] = (200, "", cal(BIO, REST, ev("9", "Neu", f"DTSTART;VALUE=DATE:{D(8)}")))
    sync(s)
    assert "Neu" in found() and count() == 3  # auch alles, was später dazukommt
    saved = s.c.get("/api/v1/backup").json()
    s.c.delete(f"/api/v1/calendars/{c['id']}")
    assert found() == set() and s.c.post("/api/v1/backup", json=saved).json()["added"] == 3
    assert found() == {"Biomüll", "Restmüll", "Neu"}


@pytest.mark.parametrize("rule,start,want", [
    ("FREQ=MONTHLY;BYDAY=-1FR", "20270101", ["20270101", "20270129", "20270226", "20270326"]),
    ("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", "20270129", ["20270129", "20270226", "20270331"]),
    ("FREQ=WEEKLY;INTERVAL=2;BYDAY=TU,SU;WKST=SU;COUNT=4", "20270105", ["20270105", "20270117", "20270119", "20270131"]),
    ("FREQ=MONTHLY;BYMONTHDAY=31;UNTIL=20270401", "20270131", ["20270131", "20270331"]),
    ("FREQ=YEARLY;BYMONTH=3;BYDAY=2SU", "20250309", ["20270314"]),
])
def test_rules(rule, start, want):
    e = ical.read("\n".join(["BEGIN:VCALENDAR", "BEGIN:VEVENT", "DTSTART;VALUE=DATE:" + start, "RRULE:" + rule, "END:VEVENT", "END:VCALENDAR"])).parts("VEVENT")[0]
    assert sorted(ical.key(d) for d in ical.repeats(e, "UTC", date(2027, 1, 1), date(2027, 4, 5))) == want
