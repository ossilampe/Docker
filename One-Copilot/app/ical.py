"""Kalenderdateien (iCalendar, RFC 5545) lesen und ändern, ohne Unbekanntes darin zu verlieren."""
import re
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from . import google

# Outlook nennt Zeitzonen anders
WINDOWS = {"W. Europe Standard Time": "Europe/Berlin", "Central Europe Standard Time": "Europe/Budapest", "Romance Standard Time": "Europe/Paris",
           "Central European Standard Time": "Europe/Warsaw", "GMT Standard Time": "Europe/London", "E. Europe Standard Time": "Europe/Chisinau",
           "FLE Standard Time": "Europe/Kyiv", "GTB Standard Time": "Europe/Bucharest", "Eastern Standard Time": "America/New_York",
           "Central Standard Time": "America/Chicago", "Pacific Standard Time": "America/Los_Angeles"}
DURATION = re.compile(r"\+?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")


class Part:
    """Ein BEGIN…END-Block: Zeilen und weitere Blöcke in ihrer Reihenfolge."""

    def __init__(self, name, items=()):
        self.name, self.items = name, list(items)

    def parts(self, name):
        return [x for x in self.items if isinstance(x, Part) and x.name == name]

    def lines(self, name):
        """Alle Zeilen einer Eigenschaft als (Parameter, Wert)."""
        return [split(x)[1:] for x in self.items if isinstance(x, str) and split(x)[0] == name]

    def value(self, name):
        found = self.lines(name)
        return found[0][1] if found else None

    def put(self, name, *lines):
        """Ersetzt alle Zeilen der Eigenschaft; ohne neue Zeilen entfällt sie."""
        at = next((i for i, x in enumerate(self.items) if isinstance(x, str) and split(x)[0] == name), None)
        if at is None:
            at = next((i for i, x in enumerate(self.items) if isinstance(x, Part)), len(self.items))
        rest = [x for x in self.items[at:] if not (isinstance(x, str) and split(x)[0] == name)]
        self.items = self.items[:at] + list(lines) + rest

    def flat(self):
        yield "BEGIN:" + self.name
        for x in self.items:
            if isinstance(x, Part):
                yield from x.flat()
            else:
                yield x
        yield "END:" + self.name

    def text(self):
        return "".join(fold(x) + "\r\n" for x in self.flat())


@lru_cache(1000)
def split(line):
    """NAME;PARAMETER=WERT:INHALT; Doppelpunkte in Anführungszeichen zählen nicht."""
    quoted, marks = False, []
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif not quoted and ch == ";":
            marks.append(i)
        elif not quoted and ch == ":":
            cuts = [*marks, i]
            params = dict(line[a + 1:b].partition("=")[::2] for a, b in zip(cuts, cuts[1:]))
            return line[:cuts[0]].upper(), {k.upper(): v.strip('"') for k, v in params.items()}, line[i + 1:]
    raise ValueError("Zeile ohne Doppelpunkt")


def fold(line):
    """Zeilen dürfen höchstens 75 Byte lang sein; getrennt wird nie mitten in einem Zeichen."""
    out, size = [], 0
    for ch in line:
        n = len(ch.encode())
        if size + n > 74:
            out.append("\r\n ")
            size = 1
        out.append(ch)
        size += n
    return "".join(out)


def read(text):
    """Liest eine Datei als Part VCALENDAR."""
    stack, root = [], None
    for line in re.split(r"\r?\n", re.sub(r"\r?\n[ \t]", "", text)):
        if not line.strip():
            continue
        name, _, value = split(line)
        if name == "BEGIN":
            if len(stack) > 10:
                raise ValueError("zu tief verschachtelt")
            part = Part(value.strip().upper())
            if stack:
                stack[-1].items.append(part)
            stack.append(part)
        elif name == "END":
            if not stack or stack[-1].name != value.strip().upper():
                raise ValueError("END ohne BEGIN")
            root = stack.pop()
        elif stack:
            stack[-1].items.append(line)
    if stack or root is None or root.name != "VCALENDAR":
        raise ValueError("keine Kalenderdatei")
    return root


def escape(text):
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")


def plain(value):
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], value or "")


# ---------------------------------------------------------------- Zeiten
@lru_cache(500)
def zone(name):
    """Zeitzone zu einer TZID oder None; manche Programme stellen einen Pfad davor."""
    for key in (name, "/".join(name.split("/")[-2:]), WINDOWS.get(name, "")):
        try:
            return ZoneInfo(key)
        except (ValueError, OSError, KeyError):
            pass
    return None


def moment(params, value, tz):
    """date (ganztägig) oder datetime mit Zone. Zeiten ohne Zone gelten in der Zone des Kalenders."""
    if len(value) == 8:
        return datetime.strptime(value, "%Y%m%d").date()
    d = datetime.strptime(value.rstrip("Z"), "%Y%m%dT%H%M%S")
    return d.replace(tzinfo=UTC if value.endswith("Z") else zone(params.get("TZID", "")) or ZoneInfo(tz))


def local(d, tz):
    return d.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%dT%H:%M") if isinstance(d, datetime) else d.isoformat()


def key(d):
    """Eindeutiger Name einer Wiederholung, egal in welcher Zone sie notiert ist."""
    return d.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ") if isinstance(d, datetime) else d.strftime("%Y%m%d")


def when(ev, name, tz):
    found = ev.lines(name)
    return moment(*found[0], tz) if found else None


def event_key(ev, tz):
    """None für den Termin oder die Serie selbst, sonst der Name der geänderten Wiederholung."""
    d = when(ev, "RECURRENCE-ID", tz)
    return key(d) if d else None


def fields(ev, tz, exceptions=False):
    """Unsere Felder für einen VEVENT und ob seine Wiederholung mehr kann als sie."""
    a, b = when(ev, "DTSTART", tz), when(ev, "DTEND", tz)
    if a is None:
        raise ValueError("ohne Beginn")
    all_day = not isinstance(a, datetime)
    if b is None:
        m = DURATION.fullmatch(ev.value("DURATION") or "")
        w, d, *hms = (int(x or 0) for x in m.groups()) if m else (0, int(all_day), 0, 0, 0)
        length = timedelta(days=7 * w + d, hours=hms[0], minutes=hms[1], seconds=hms[2])
        b = a + length if all_day else (a.astimezone(UTC) + length).astimezone(a.tzinfo)
    starts, ends = local(a, tz), local(b, tz)
    if all_day:
        ends = (date.fromisoformat(ends[:10]) - timedelta(1)).isoformat()  # die Datei nennt den Tag danach
    out = {"title": plain(ev.value("SUMMARY"))[:300], "body": plain(ev.value("DESCRIPTION"))[:200_000], "place": plain(ev.value("LOCATION"))[:300],
           "starts": starts, "ends": max(starts, ends), "all_day": int(all_day), "freq": "", "every": 1, "until": None}
    rules = [v for _, v in ev.lines("RRULE")]
    if not rules and not ev.lines("RDATE"):
        return out, False
    simple = None
    if not exceptions and not any(ev.lines(x) for x in ("RDATE", "EXDATE", "EXRULE")) and (all_day or str(a.tzinfo) == tz):
        try:
            simple = google.simple_rule(["RRULE:" + r.upper() for r in rules], starts, tz)
        except ValueError:
            pass
    if simple:
        out["freq"], out["every"], out["until"] = simple
    return out, simple is None


# ---------------------------------------------------------------- Wiederholungen ausrechnen
def by_day(text):
    """"-1SU,MO" als [(-1, 6), (0, 0)]"""
    found = [re.fullmatch(r"([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)", x) for x in text.split(",")]
    if not all(found):
        raise ValueError("BYDAY")
    return [(int(m[1] or 0), google.DAYS.index(m[2])) for m in found]


def rule_days(p, start, first, last):
    """Tage einer Regel ab start bis last. Ohne COUNT beginnt die Suche erst kurz vor first."""
    freq, every = p.get("FREQ"), int(p.get("INTERVAL", 1))
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY") or not 1 <= every <= 1000 or set(p) - {
            "FREQ", "INTERVAL", "COUNT", "UNTIL", "WKST", "BYDAY", "BYMONTH", "BYMONTHDAY", "BYSETPOS"}:
        raise ValueError("Regel nicht unterstützt")
    numbers = lambda name: [int(x) for x in p[name].split(",")] if p.get(name) else []
    months, mdays, setpos, wdays = numbers("BYMONTH"), numbers("BYMONTHDAY"), numbers("BYSETPOS"), by_day(p["BYDAY"]) if p.get("BYDAY") else []
    if freq == "WEEKLY" and not wdays:
        wdays = [(0, start.weekday())]
    if freq in ("MONTHLY", "YEARLY") and not wdays and not mdays:
        mdays = [start.day]
        if freq == "YEARLY" and not months:
            months = [start.month]
    in_year = freq == "YEARLY" and not months

    def nth(d, n):
        if not n or freq in ("DAILY", "WEEKLY"):
            return True
        a = date(d.year, 1, 1) if in_year else d.replace(day=1)
        b = date(d.year, 12, 31) if in_year else (a + timedelta(31)).replace(day=1) - timedelta(1)
        return n == (d - a).days // 7 + 1 or n == -((b - d).days // 7 + 1)

    def fits(d):
        if months and d.month not in months:
            return False
        if mdays and d.day not in mdays and d.day - ((d.replace(day=28) + timedelta(4)).replace(day=1) - timedelta(1)).day - 1 not in mdays:
            return False
        return not wdays or any(w == d.weekday() and nth(d, n) for n, w in wdays)

    def period(k):
        if freq == "DAILY":
            a = start + timedelta(k * every)
            return a, a + timedelta(1)
        if freq == "WEEKLY":
            a = start - timedelta((start.weekday() - google.DAYS.index(p.get("WKST", "MO"))) % 7) + timedelta(7 * k * every)
            return a, a + timedelta(7)
        if freq == "MONTHLY":
            y, m = divmod(start.year * 12 + start.month - 1 + k * every, 12)
            return date(y, m + 1, 1), date(y + (m == 11), (m + 1) % 12 + 1, 1)
        return date(start.year + k * every, 1, 1), date(start.year + k * every + 1, 1, 1)
    left = int(p["COUNT"]) if p.get("COUNT") else None
    length = {"DAILY": 1, "WEEKLY": 7, "MONTHLY": 31, "YEARLY": 366}[freq] * every
    k = max(0, (first - start).days // length - 1) if left is None else 0
    while left != 0:
        a, b = period(k)
        k += 1
        if a > last:
            return
        days = [d for d in (a + timedelta(i) for i in range((b - a).days)) if fits(d)]
        if setpos:
            days = sorted({days[i - 1 if i > 0 else i] for i in setpos if i and -len(days) <= i <= len(days)})
        for d in days:
            if d >= start:
                yield d
                if left is not None:
                    left -= 1
                    if not left:
                        return


def repeats(ev, tz, first, last):
    """Beginn aller Wiederholungen von first bis last nach RRULE, RDATE und EXDATE."""
    a = when(ev, "DTSTART", tz)
    timed = isinstance(a, datetime)
    start, found = a.date() if timed else a, {key(a): a}
    for _, rule in ev.lines("RRULE"):
        p = dict(x.split("=", 1) for x in rule.upper().split(";") if "=" in x)
        until = moment({}, p["UNTIL"], str(a.tzinfo) if timed and isinstance(a.tzinfo, ZoneInfo) else tz) if p.get("UNTIL") else None
        if isinstance(until, datetime) and not timed:
            until = until.date()
        for d in rule_days(p, start, first, last):
            at = datetime.combine(d, a.time(), tzinfo=a.tzinfo) if timed else d
            if until and (at > until if isinstance(until, datetime) or not timed else d > until):
                break
            found[key(at)] = at
    for params, value in ev.lines("RDATE"):
        for v in value.split(","):
            at = moment(params, v.partition("/")[0], tz)
            found[key(at)] = at
    for params, value in ev.lines("EXDATE"):
        for v in value.split(","):
            found.pop(key(moment(params, v, tz)), None)
    return [d for d in found.values() if first <= (d.date() if isinstance(d, datetime) else d) <= last]


def changed(ev):
    """Zeitpunkt der letzten Änderung in Sekunden, 0 wenn unbekannt."""
    try:
        return when(ev, "LAST-MODIFIED", "UTC").timestamp()
    except (AttributeError, ValueError):
        return 0


# ---------------------------------------------------------------- Ändern
def stamp(name, text, all_day, tz):
    if all_day:
        return f"{name};VALUE=DATE:{text.replace('-', '')}"
    value = text.replace("-", "").replace(":", "") + "00"
    return f"{name}:{value}Z" if tz == "UTC" else f"{name};TZID={tz}:{value}"


def now():
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def apply(root, ev, n, tz, old):
    """Schreibt nur, was sich gegenüber old unterscheidet. Liefert, ob sich etwas geändert hat."""
    touched = False
    for prop, name in (("SUMMARY", "title"), ("DESCRIPTION", "body"), ("LOCATION", "place")):
        if n[name] != old[name]:
            ev.put(prop, *([f"{prop}:{escape(n[name])}"] if n[name] else []))
            touched = True
    times = any(n[k] != old[k] for k in ("starts", "ends", "all_day"))
    rule = any(n[k] != old[k] for k in ("freq", "every", "until"))
    if n["dates"] is None and (times or rule):
        touched = True
        if times:
            last = (date.fromisoformat(n["ends"]) + timedelta(1)).isoformat() if n["all_day"] else n["ends"]
            ev.put("DURATION")
            ev.put("DTSTART", stamp("DTSTART", n["starts"], n["all_day"], tz))
            ev.put("DTEND", stamp("DTEND", last, n["all_day"], tz))
            if not n["all_day"]:
                add_zone(root, tz)
        if not ev.lines("RECURRENCE-ID"):
            ev.put("RRULE", *google.rule_lines(n, tz))
        ev.put("SEQUENCE", f"SEQUENCE:{int(ev.value('SEQUENCE') or 0) + 1}")
    if touched:
        ev.put("DTSTAMP", "DTSTAMP:" + now())
        ev.put("LAST-MODIFIED", "LAST-MODIFIED:" + now())
    return touched


EMPTY = {"title": "", "body": "", "place": "", "starts": "", "ends": "", "all_day": 0, "freq": "", "every": 1, "until": None}


def new(uid):
    ev = Part("VEVENT", [f"UID:{uid}", f"CREATED:{now()}"])
    return Part("VCALENDAR", ["VERSION:2.0", "PRODID:-//One Copilot//One Copilot//DE", ev]), ev


def drop(root, recurrence, tz):
    """Nimmt eine einzeln geänderte Wiederholung heraus. None: es bliebe kein Termin übrig."""
    ev = next((e for e in root.parts("VEVENT") if event_key(e, tz) == recurrence), None)
    if ev is None:
        return False
    root.items.remove(ev)
    master = next((e for e in root.parts("VEVENT") if event_key(e, tz) is None), None)
    if master is None:
        return True if root.parts("VEVENT") else None
    params, value = ev.lines("RECURRENCE-ID")[0]
    extra = "".join(f";{k}={v}" for k, v in params.items() if k in ("VALUE", "TZID"))
    master.items.insert(next((i for i, x in enumerate(master.items) if isinstance(x, Part)), len(master.items)), f"EXDATE{extra}:{value}")
    master.put("LAST-MODIFIED", "LAST-MODIFIED:" + now())
    return True


# ---------------------------------------------------------------- Zeitzone beschreiben
@lru_cache(50)
def zone_lines(tz, year):
    """VTIMEZONE mit den Umstellungen dieses Jahres als jährliche Regel."""
    z = ZoneInfo(tz)

    def shifts(y):
        t, out = datetime(y, 1, 1, tzinfo=UTC), []
        while t.year == y:
            a, b = t.astimezone(z).utcoffset(), (t + timedelta(hours=1)).astimezone(z).utcoffset()
            if a != b:
                at = (t + timedelta(hours=1) + a).replace(tzinfo=None)  # Ortszeit vor der Umstellung
                out.append((at, a, b, (t + timedelta(hours=1)).astimezone(z)))
            t += timedelta(hours=1)
        return out

    def yearly(at):
        last = (at + timedelta(7)).month != at.month
        return at.month, -1 if last else (at.day - 1) // 7 + 1, google.DAYS[at.weekday()], at.hour, at.minute
    offset = lambda d: f"{'-' if d < timedelta(0) else '+'}{int(abs(d).total_seconds()) // 3600:02d}{int(abs(d).total_seconds()) % 3600 // 60:02d}"
    found = shifts(year)
    out = Part("VTIMEZONE", [f"TZID:{tz}"])
    if len(found) != 2 or any([yearly(x[0]) for x in shifts(year + k)] != [yearly(x[0]) for x in found] for k in (1, 2)):
        t = datetime(year, 1, 1, tzinfo=UTC).astimezone(z)
        found = [(datetime(1970, 1, 1), t.utcoffset(), t.utcoffset(), t)]
    for at, a, b, t in found:
        lines = [f"TZOFFSETFROM:{offset(a)}", f"TZOFFSETTO:{offset(b)}", f"TZNAME:{t.tzname()}"]
        if a != b:
            month, nth, day, hour, minute = yearly(at)
            hits = [d for d in (date(1970, month, 1) + timedelta(i) for i in range(31)) if d.month == month and d.weekday() == at.weekday()]
            first = hits[nth if nth < 0 else nth - 1]
            lines += [f"DTSTART:{first:%Y%m%d}T{hour:02d}{minute:02d}00", f"RRULE:FREQ=YEARLY;BYMONTH={month};BYDAY={nth}{day}"]
        else:
            lines.append("DTSTART:19700101T000000")
        out.items.append(Part("DAYLIGHT" if b > a else "STANDARD", lines))
    return out


def add_zone(root, tz):
    if tz != "UTC" and not any(z.value("TZID") == tz for z in root.parts("VTIMEZONE")):
        at = next((i for i, x in enumerate(root.items) if isinstance(x, Part)), len(root.items))
        root.items.insert(at, zone_lines(tz, date.today().year))


def add_exception(root, recurrence, tz):
    """Legt eine einzeln geänderte Wiederholung (wieder) an."""
    master = next(e for e in root.parts("VEVENT") if event_key(e, tz) is None)
    params, _ = master.lines("DTSTART")[0]
    if len(recurrence) == 8:
        line = "RECURRENCE-ID;VALUE=DATE:" + recurrence
    else:
        at = datetime.strptime(recurrence, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        own = zone(params.get("TZID", ""))
        line = f"RECURRENCE-ID;TZID={params['TZID']}:{at.astimezone(own):%Y%m%dT%H%M%S}" if own else "RECURRENCE-ID:" + recurrence
    dates = []
    for p, value in master.lines("EXDATE"):
        left = [v for v in value.split(",") if key(moment(p, v, tz)) != recurrence]
        if left:
            dates.append("EXDATE" + "".join(f";{k}={v}" for k, v in p.items()) + ":" + ",".join(left))
    master.put("EXDATE", *dates)
    ev = Part("VEVENT", [f"UID:{master.value('UID')}", line])
    root.items.append(ev)
    return ev
