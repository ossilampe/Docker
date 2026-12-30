"""Abgleich mit Google Kalender und Sicherung, gegen einen nachgebauten Google-Server."""
import base64
import json
import sys
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import auth, db, google, main  # noqa: E402

PW, H = "geheim-123", {"x-notiz-copilot": "1"}
KEY = rsa.generate_private_key(65537, 2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
MAIL = "abgleich@mein-projekt.iam.gserviceaccount.com"
CAL, HOLIDAY = "ich@gmail.com", "de.german#holiday@group.v.calendar.google.com"


def day(n):
    return (date.today() + timedelta(n)).isoformat()


class Fake:
    """Verhält sich wie die benutzten Teile der Calendar API, auch bei Merkzetteln und Fehlern."""

    def __init__(self):
        self.cals = {CAL: {"role": "writer", "events": {}}, HOLIDAY: {"role": "reader", "events": {}}}
        self.seq, self.calls, self.down, self.oldest, self.instances = 1, [], None, 0, {}

    def put(self, e, cal=CAL):
        self.seq += 1
        old = self.cals[cal]["events"].get(e["id"], {})
        e = {"status": "confirmed", "updated": "2099-01-01T00:00:00Z", **old, **e, "seq": self.seq}
        self.cals[cal]["events"][e["id"]] = e

    def send(self, method, url, headers, data=None):
        if self.down:
            if self.down == "netz":
                raise google.GoogleError("google_netz", wait=True)
            return self.down
        if url == google.TOKEN_URL:
            jwt = urllib.parse.parse_qs(data.decode())["assertion"][0]
            head, claims, sig = jwt.split(".")
            un = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
            try:
                KEY.public_key().verify(un(sig), f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
            except Exception:
                return 400, '{"error":"invalid_grant"}'
            assert json.loads(un(claims))["scope"].endswith("calendar.events")
            return 200, '{"access_token":"kurz","expires_in":3600}'
        assert url.startswith(google.API) and headers["authorization"] == "Bearer kurz"
        path, _, query = url[len(google.API):].partition("?")
        cal, _, rest = path.partition("/events")
        cal, gid, q = self.cals.get(urllib.parse.unquote(cal)), urllib.parse.unquote(rest.strip("/")), dict(urllib.parse.parse_qsl(query))
        body = json.loads(data) if data else None
        self.calls.append((method, gid, body))
        if not cal:
            return 404, "{}"
        if method == "GET" and gid.endswith("/instances"):
            return 200, json.dumps({"items": self.instances[gid.split("/")[0]]})
        if method == "GET":
            assert not ("syncToken" in q and "timeMin" in q)
            since = int(q.get("syncToken", 0))
            if since and since < self.oldest:
                return 410, "{}"
            items = [e for e in cal["events"].values() if e["seq"] > since and (since or e["status"] != "cancelled" or "recurringEventId" in e)]
            return 200, json.dumps({"summary": "Mein Google", "timeZone": "Europe/Berlin", "accessRole": cal["role"], "items": items, "nextSyncToken": str(self.seq)})
        if cal["role"] != "writer":
            return 403, '{"reason":"requiredAccessLevel"}'
        old = cal["events"].get(gid)
        if method == "POST":
            if body["id"] in cal["events"]:
                return 409, "{}"
            self.put(body)
        elif not old:
            return 404, "{}"
        elif method == "DELETE":
            if old["status"] == "cancelled":
                return 410, "{}"
            self.put({"id": gid, "status": "cancelled"})
        else:
            self.put({"id": gid, **body})
        return 200, "{}"

    @property
    def live(self):
        return {e["summary"]: e for e in self.cals[CAL]["events"].values() if e["status"] != "cancelled"}


@pytest.fixture
def g(tmp_path, monkeypatch):
    fake = Fake()
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(google, "send", fake.send)
    google._tokens.clear()
    auth._fails.clear() if hasattr(auth, "_fails") else None
    with TestClient(main.app, headers=H) as c:
        c.post("/api/v1/setup", json={"name": "Anna", "password": PW})
        fake.c = c
        yield fake


def key(**kw):
    return json.dumps({"type": "service_account", "client_email": MAIL, "private_key": PEM, "token_uri": "https://boese.example/", **kw})


def join(g, gid=CAL, **kw):
    assert g.c.put("/api/v1/google", json={"key": key()}).json() == {"email": MAIL}
    r = g.c.post("/api/v1/google/calendars", json={"google_id": gid, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def sync(g):
    return {x["name"]: x for x in g.c.post("/api/v1/google/sync").json()}


def event(g, cal, title="Neu", **kw):
    r = g.c.post("/api/v1/notes", json={"kind": "termin", "title": title, "calendar": cal, "starts": day(3) + "T18:00", "ends": day(3) + "T19:00", **kw})
    assert r.status_code == 200, r.text
    return r.json()


def found(g, a=-30, b=60):
    return [(e["title"], e["at"]) for e in g.c.get("/api/v1/events", params={"start": day(a), "end": day(b)}).json()]


def change(g, n, **kw):
    return g.c.put(f"/api/v1/notes/{n['id']}", json={**g.c.get(f"/api/v1/notes/{n['id']}").json(), **kw})


def test_key(g):
    put = lambda k: g.c.put("/api/v1/google", json={"key": k}).json().get("detail")
    small = rsa.generate_private_key(65537, 1024).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    other = rsa.generate_private_key(65537, 2048).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    for bad in ("", "x", "[]", key(type="authorized_user"), key(client_email="a@boese.de"), key(private_key="x"), key(private_key=small)):
        assert put(bad) == "google_datei"
    assert put(key(private_key=other)) == "google_schluessel" and g.c.get("/api/v1/google").json() == {"email": None}
    join(g)
    tok = g.c.post("/api/v1/tokens", json={"name": "x", "scope": "schreiben", "days": 30}).json()["token"]
    everything = "".join(g.c.get(p).text for p in ("/api/v1/google", "/api/v1/me", "/api/v1/calendars", "/api/v1/overview", "/api/v1/backup", "/api/v1/notes"))
    assert "PRIVATE KEY" not in everything and MAIL not in g.c.get("/api/v1/backup").text
    with TestClient(main.app, headers={"authorization": "Bearer " + tok}) as x:
        assert {x.get("/api/v1/google").status_code, x.put("/api/v1/google", json={"key": key()}).status_code, x.delete("/api/v1/google").status_code} == {403}


def test_import_and_changes(g):
    g.put({"id": "a1", "summary": "Zahnarzt", "location": "Markt", "start": {"dateTime": day(2) + "T08:00:00Z"}, "end": {"dateTime": day(2) + "T09:00:00Z"}})
    g.put({"id": "a2", "summary": "Urlaub", "start": {"date": day(5)}, "end": {"date": day(8)}})
    cal = join(g)
    assert cal["name"] == "Mein Google" and cal["count"] == 2 and not cal["readonly"] and cal["sync_error"] is None
    e = {x["title"]: x for x in g.c.get("/api/v1/events", params={"start": day(0), "end": day(20)}).json()}
    assert e["Zahnarzt"]["at"][11:] in ("09:00", "10:00") and e["Zahnarzt"]["place"] == "Markt" and e["Urlaub"]["till"] == day(7)
    before = g.c.get(f"/api/v1/notes/{e['Urlaub']['id']}").json()["rev"]
    g.put({"id": "a1", "summary": "Zahnarzt neu"})
    g.put({"id": "a2", "colorId": "5"})
    sync(g)
    assert {t for t, _ in found(g)} == {"Zahnarzt neu", "Urlaub"}
    assert g.c.get(f"/api/v1/notes/{e['Urlaub']['id']}").json()["rev"] == before  # unverändert, kein falscher Konflikt
    g.put({"id": "a1", "status": "cancelled"})
    sync(g)
    assert {t for t, _ in found(g)} == {"Urlaub"} and [n["title"] for n in g.c.get("/api/v1/notes?archive=true").json()] == ["Zahnarzt neu"]
    assert not [x for x in g.calls if x[0] != "GET"]  # Lesen hat bei Google nichts verändert


def test_send(g):
    cal = join(g)["id"]
    n = event(g, cal, body="Text", freq="woche", every=2, until=day(40))
    sync(g)
    e = g.live["Neu"]
    assert e["start"] == {"dateTime": day(3) + "T18:00:00", "timeZone": "Europe/Berlin"} and e["description"] == "Text"
    assert e["recurrence"][0].startswith("RRULE:FREQ=WEEKLY;INTERVAL=2;UNTIL=")
    n = g.c.get(f"/api/v1/notes/{n['id']}").json()
    assert (n["freq"], n["every"], n["until"], n["series"]) == ("woche", 2, day(40), False)
    count = len([x for x in g.calls if x[0] != "GET"])
    sync(g)
    assert len([x for x in g.calls if x[0] != "GET"]) == count
    g.put({"id": e["id"], "attendees": [{"email": "x@y.de"}]})
    assert change(g, n, title="Ganztags", all_day=True, starts=day(4), ends=day(5), freq="").status_code == 200
    sync(g)
    e = g.live["Ganztags"]
    assert e["start"]["date"] == day(4) and e["end"]["date"] == day(6) and e["start"]["dateTime"] is None and e["recurrence"] == [] and e["attendees"]
    g.c.delete(f"/api/v1/notes/{n['id']}")
    sync(g)
    assert g.live == {}
    g.c.post(f"/api/v1/archive/{n['id']}/restore")
    sync(g)
    assert set(g.live) == {"Ganztags"} and len(found(g)) == 1
    g.c.delete(f"/api/v1/notes/{n['id']}")
    g.c.delete(f"/api/v1/archive/{n['id']}")  # endgültig gelöscht, bevor abgeglichen wurde
    sync(g)
    assert g.live == {} and db.one("SELECT 1 FROM google_gone") is None


def test_conflict(g):
    g.put({"id": "a1", "summary": "Alt", "start": {"date": day(1)}, "end": {"date": day(2)}})
    join(g)
    n = g.c.get("/api/v1/notes?kind=termin").json()[0]
    change(g, n, title="Hier")
    sync(g)
    assert set(g.live) == {"Hier"}
    # beide ändern, Google ist unerreichbar; danach gilt die eigene, denn sie geht zuerst hinaus
    g.down = "netz"
    change(g, n, title="Hier 2")
    assert sync(g)["Mein Google"]["sync_error"] == "google_netz"
    g.down = None
    assert sync(g)["Mein Google"]["sync_error"] is None and set(g.live) == {"Hier 2"} and found(g)[0][0] == "Hier 2"


def test_move_between_calendars(g):
    cal = join(g)["id"]
    mine = next(x["id"] for x in g.c.get("/api/v1/calendars").json() if x["tool"] == "kalender" and not x["google_id"])
    n = event(g, mine, "Umzug")
    sync(g)
    assert g.live == {}  # eigene Kalender gehen nie zu Google
    change(g, n, calendar=cal)
    sync(g)
    assert set(g.live) == {"Umzug"}
    change(g, n, calendar=mine)
    sync(g)
    assert g.live == {} and found(g)[0][0] == "Umzug"


def test_series(g):
    s = lambda n: {"start": {"dateTime": day(n) + "T10:00:00+00:00"}, "end": {"dateTime": day(n) + "T11:00:00+00:00"}}
    g.put({"id": "s", "summary": "Kurs", **s(1), "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=MO,TH"]})
    g.put({"id": "s_2", "summary": "Kurs anders", "recurringEventId": "s", **s(8)})
    g.instances["s"] = [{"id": "s_1", **s(1)}, {"id": "s_2", **s(8)}, {"id": "s_3", **s(15)}]
    join(g)
    assert [t for t, _ in found(g)] == ["Kurs", "Kurs anders", "Kurs"]
    n = next(x for x in g.c.get("/api/v1/notes?kind=termin").json() if x["title"] == "Kurs")
    assert n["series"] and "dates" not in n
    assert change(g, n, title="Kurs 2", starts=day(30) + "T10:00", ends=day(30) + "T11:00", freq="tag").status_code == 200
    sync(g)
    e = g.live["Kurs 2"]
    assert e["recurrence"] == ["RRULE:FREQ=WEEKLY;BYDAY=MO,TH"] and e["start"]["dateTime"].startswith(day(1))
    mine = next(x["id"] for x in g.c.get("/api/v1/calendars").json() if x["tool"] == "kalender" and not x["google_id"])
    assert change(g, n, calendar=mine).json()["detail"] == "google_serie"
    # einfache Serie, bei der später ein Termin ausfällt
    g.put({"id": "e", "summary": "Tee", **s(1), "recurrence": ["RRULE:FREQ=DAILY"]})
    sync(g)
    assert len([1 for t, _ in found(g, 1, 6) if t == "Tee"]) == 5
    g.put({"id": "e_2", "recurringEventId": "e", "status": "cancelled"})
    g.instances["e"] = [{"id": "e_1", **s(1)}, {"id": "e_3", **s(3)}]
    sync(g)
    assert [a[:10] for t, a in found(g) if t == "Tee"] == [day(1), day(3)]


@pytest.mark.parametrize("rule,starts,want", [
    ("FREQ=WEEKLY;BYDAY=MO", "2027-01-04T18:00", ("woche", 1, None)), ("FREQ=WEEKLY;BYDAY=TU", "2027-01-04T18:00", None),
    ("FREQ=MONTHLY;BYDAY=1MO", "2027-01-04T18:00", None), ("FREQ=DAILY;COUNT=5", "2027-01-04", None), ("FREQ=YEARLY;INTERVAL=2", "2027-01-04", ("jahr", 2, None)),
    ("FREQ=DAILY;UNTIL=20270110T170000Z", "2027-01-04T18:00", ("tag", 1, "2027-01-10")), ("FREQ=DAILY;UNTIL=20270110T165959Z", "2027-01-04T18:00", ("tag", 1, "2027-01-09")),
    ("FREQ=DAILY;UNTIL=20270110", "2027-01-04", ("tag", 1, "2027-01-10")), ("FREQ=HOURLY", "2027-01-04T18:00", None), ("FREQ=MONTHLY;BYMONTHDAY=4", "2027-01-04", ("monat", 1, None))])
def test_rules(rule, starts, want):
    assert google.simple_rule(["RRULE:" + rule], starts, "Europe/Berlin") == want


def test_token_expired_and_gone(g):
    g.put({"id": "a1", "summary": "Eins", "start": {"date": day(1)}, "end": {"date": day(2)}})
    g.put({"id": "a2", "summary": "Zwei", "start": {"date": day(1)}, "end": {"date": day(2)}})
    join(g)
    del g.cals[CAL]["events"]["a1"]
    g.seq += 5
    g.oldest = g.seq
    assert sync(g)["Mein Google"]["sync_error"] is None
    assert [t for t, _ in found(g)] == ["Zwei"]
    g.calls.clear()
    g.c.delete("/api/v1/archive")
    sync(g)
    assert not [x for x in g.calls if x[0] != "GET"]  # Aufräumen hier löscht dort nichts


def test_old_series_survives_full_sync(g):
    old = lambda n: {"start": {"date": day(n)}, "end": {"date": day(n + 1)}}
    g.put({"id": "alt", "summary": "Alte Serie", **old(-500), "recurrence": [f"RRULE:FREQ=WEEKLY;UNTIL={day(-400).replace('-', '')}"]})
    join(g)
    del g.cals[CAL]["events"]["alt"]  # Google nennt sie wegen des Zeitfensters nicht mehr
    g.seq += 5
    g.oldest = g.seq
    sync(g)
    assert [n["title"] for n in g.c.get("/api/v1/notes?kind=termin").json()] == ["Alte Serie"]


def test_read_only(g):
    g.put({"id": "f", "summary": "Neujahr", "start": {"date": day(3)}, "end": {"date": day(4)}}, HOLIDAY)
    cal = join(g, HOLIDAY)
    n = g.c.get("/api/v1/notes?kind=termin").json()[0]
    assert cal["readonly"] and change(g, n, title="x").json()["detail"] == "kalender_nur_lesen"
    assert g.c.delete(f"/api/v1/notes/{n['id']}").status_code == 403
    assert g.c.post("/api/v1/notes", json={"kind": "termin", "calendar": cal["id"], "starts": day(1), "all_day": True}).status_code == 403


def test_own_calendar_can_go(g):
    rows = lambda: [c for c in g.c.get("/api/v1/calendars").json() if c["tool"] == "kalender"]
    own = rows()[0]["id"]
    n = event(g, own)
    holiday = join(g, HOLIDAY)
    assert g.c.delete(f"/api/v1/calendars/{own}").json()["detail"] == "letzter_kalender"  # nur lesen reicht nicht
    cal = g.c.post("/api/v1/google/calendars", json={"google_id": CAL}).json()
    assert g.c.delete(f"/api/v1/calendars/{own}").status_code == 200 and {c["id"] for c in rows()} == {holiday["id"], cal["id"]}
    assert g.c.post(f"/api/v1/archive/{n['id']}/restore").status_code == 200  # findet im Google Kalender Platz
    sync(g)
    assert set(g.live) == {"Neu"}
    g.cals[CAL]["role"] = "reader"
    sync(g)
    assert [c["name"] for c in rows() if not c["readonly"]] == ["Kalender"]  # es gibt immer einen zum Schreiben
    g.cals[CAL]["role"] = "writer"
    g.c.delete(f"/api/v1/calendars/{[c for c in rows() if not c['google_id']][0]['id']}")


def test_errors(g):
    cal = join(g)
    assert g.c.post("/api/v1/google/calendars", json={"google_id": CAL}).json()["detail"] == "google_doppelt"
    assert g.c.post("/api/v1/google/calendars", json={"google_id": "fremd@gmail.com"}).json()["detail"] == "google_fehlt"
    assert g.c.post("/api/v1/google/calendars", json={"google_id": "../x"}).status_code == 422
    for reply, code in (((403, '{"reason":"accessNotConfigured"}'), "google_api_aus"), ((403, '{"reason":"rateLimitExceeded"}'), "google_spaeter"), ((500, ""), "google_spaeter"), ((403, "{}"), "google_rechte"), ((401, "{}"), "google_schluessel")):
        g.down = reply
        google._tokens[1] = (PEM, "kurz", 9e12)
        assert sync(g)["Mein Google"]["sync_error"] == code
    g.down = None
    event(g, cal["id"])
    g.down = (500, "")
    sync(g)
    g.down = None
    sync(g)
    assert set(g.live) == {"Neu"}  # nichts verloren, nichts doppelt


def test_disconnect_keeps_google(g):
    g.put({"id": "a1", "summary": "Bleibt", "start": {"date": day(1)}, "end": {"date": day(2)}})
    cal = join(g)
    assert g.c.delete(f"/api/v1/calendars/{cal['id']}").status_code == 200 and found(g) == []
    sync(g)
    assert set(g.live) == {"Bleibt"} and g.c.get("/api/v1/notes?archive=true").json() == []
    join(g)
    assert g.c.delete("/api/v1/google").status_code == 200 and found(g) == [("Bleibt", day(1))]
    sync(g)
    n = g.c.get("/api/v1/notes?kind=termin").json()[0]
    g.c.delete(f"/api/v1/notes/{n['id']}")
    g.c.delete("/api/v1/archive")
    assert set(g.live) == {"Bleibt"} and db.one("SELECT 1 FROM google_gone") is None and db.one("SELECT 1 FROM google_keys") is None


def test_user_deletion_keeps_google(g):
    g.c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    g.put({"id": "a1", "summary": "Bleibt", "start": {"date": day(1)}, "end": {"date": day(2)}})
    with TestClient(main.app, headers=H) as b:
        b.post("/api/v1/login", json={"name": "Bert", "password": PW})
        g.c, admin = b, g.c
        join(g)
        assert admin.get("/api/v1/google").json() == {"email": None} and [x for x in admin.get("/api/v1/calendars").json() if x["google_id"]] == []
    assert admin.delete("/api/v1/users/2").status_code == 200
    assert set(g.live) == {"Bleibt"} and db.one("SELECT 1 FROM google_gone") is None and db.one("SELECT 1 FROM google_keys") is None


# ---------------------------------------------------------------- Sicherung
def everything(c):
    c.post("/api/v1/categories", json={"name": "Haus", "color": "#112233"})
    cat = c.get("/api/v1/overview").json()["categories"][-1]["id"]
    c.post("/api/v1/calendars", json={"name": "Familie", "tool": "kalender"})
    cal = c.get("/api/v1/calendars").json()[-1]["id"]
    for n in ({"title": "Notiz", "body": "Text äöü", "category": cat, "pinned": True}, {"kind": "link", "url": "https://a.de/", "title": "Link"},
              {"kind": "todo", "title": "Tun", "items": [{"text": "x", "due": "2027-01-01", "star": True}]}, {"kind": "liste", "title": "Liste", "items": [{"text": "y", "done": True}]},
              {"kind": "termin", "title": "Termin", "calendar": cal, "starts": day(1), "all_day": True, "freq": "woche"}, {"title": "Weg"}):
        assert c.post("/api/v1/notes", json=n).status_code == 200
    c.delete(f"/api/v1/notes/{next(n['id'] for n in c.get('/api/v1/notes').json() if n['title'] == 'Weg')}")


def plain(c):
    drop = ("id", "category", "calendar", "rev", "delete_at")
    return sorted((json.dumps({k: v for k, v in n.items() if k not in drop}, sort_keys=True) for a in ("true", "false") for n in c.get("/api/v1/notes?archive=" + a).json()))


def test_backup_round_trip(g):
    everything(g.c)
    r = g.c.get("/api/v1/backup")
    assert "attachment" in r.headers["content-disposition"]
    assert g.c.post("/api/v1/backup", content=r.content).json() == {"added": 0, "skipped": 6}
    g.c.post("/api/v1/users", json={"name": "Bert", "password": PW})
    with TestClient(main.app, headers=H) as b:
        b.post("/api/v1/login", json={"name": "Bert", "password": PW})
        assert b.post("/api/v1/backup", content=r.content).json() == {"added": 6, "skipped": 0}
        assert plain(b) == plain(g.c) and b.get("/api/v1/overview").json()["categories"][0]["count"] == 1
        assert [x["name"] for x in b.get("/api/v1/calendars").json()] == ["Termine", "Kalender", "Familie"]
        assert len(b.get("/api/v1/events", params={"start": day(0), "end": day(20)}).json()) == 3
    for tool, count in (("links", 1), ("kalender", 1), ("termine", 0), ("notizen", 2)):
        assert len(g.c.get("/api/v1/backup?tool=" + tool).json()["entries"]) == count


def test_backup_bad_files(g):
    everything(g.c)
    good = g.c.get("/api/v1/backup").json()
    before = plain(g.c)
    evil = lambda **kw: {**good, "entries": [{**good["entries"][0], "uid": "neu-neu-1"}, {**good["entries"][1], "uid": "neu-neu-2", **kw}]}
    for bad in (b"", b"x", b"[]", b"\xff\xfe", {**good, "app": "x"}, {**good, "format": 2}, evil(url="javascript:alert(1)"), evil(kind="boese"), evil(kind="termin", starts="x"),
                evil(uid=""), evil(created="x"), evil(category="x" * 9, title="x" * 400)):
        r = g.c.post("/api/v1/backup", content=bad if isinstance(bad, bytes) else json.dumps(bad))
        assert r.status_code == 400 and r.json()["detail"] == "sicherung_ungueltig", bad
    assert plain(g.c) == before  # alles oder nichts


def test_backup_does_not_touch_google(g):
    g.put({"id": "a1", "summary": "Bei Google", "start": {"date": day(1)}, "end": {"date": day(2)}})
    cal = join(g)
    saved = g.c.get("/api/v1/backup").content
    g.put({"id": "a1", "status": "cancelled"})
    sync(g)
    g.c.delete("/api/v1/archive")
    assert g.c.post("/api/v1/backup", content=saved).json() == {"added": 0, "skipped": 1}
    g.c.delete(f"/api/v1/calendars/{cal['id']}")  # ohne Verbindung landet die Kopie in einem eigenen Kalender
    assert g.c.post("/api/v1/backup", content=saved).json() == {"added": 1, "skipped": 0}
    sync(g)
    assert g.live == {} and found(g) == [("Bei Google", day(1))]
