import hashlib
import hmac
import json
import secrets
import threading
import time

from fastapi import HTTPException, Request

from . import db

COOKIE = "stl_copilot"
SESSION_DAYS = 30
TOKEN_DAYS = 90
ROLES = ("leser", "bearbeiter", "admin")
_fails, _lock = {}, threading.Lock()


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def hash_pw(pw):
    salt = secrets.token_bytes(16)
    return salt.hex() + "$" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def check_pw(pw, stored):
    salt, h = stored.split("$")
    return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), h)


_DUMMY = hash_pw(secrets.token_hex(8))


def login(name, pw, ip):
    """Prüft Name und Passwort; nach 8 Fehlversuchen je Adresse oder Name 10 Minuten Pause."""
    keys, now = (f"ip:{ip}", f"n:{name.lower()}"), time.time()
    with _lock:
        for k in list(_fails):
            _fails[k] = [t for t in _fails[k] if t > now - 600]
            if not _fails[k]:
                del _fails[k]
        if any(len(_fails.get(k, [])) >= 8 for k in keys):
            raise HTTPException(429, "zu_viele_versuche")
    user = db.one("SELECT * FROM users WHERE name=?", name)
    ok = check_pw(pw, user["pw"] if user else _DUMMY)
    if not (user and ok and user["active"]):
        with _lock:
            for k in keys:
                _fails.setdefault(k, []).append(now)
        raise HTTPException(401, "anmeldung_falsch")
    with _lock:
        for k in keys:
            _fails.pop(k, None)
    return user


def new_session(user_id):
    tok, now = secrets.token_urlsafe(32), int(time.time())
    db.run("DELETE FROM sessions WHERE expires<?", now)
    db.run("INSERT INTO sessions VALUES(?,?,?)", sha(tok), user_id, now + SESSION_DAYS * 86400)
    return tok


def new_token(user_id, name, scope, days):
    tok, now = "sc_" + secrets.token_urlsafe(32), int(time.time())
    cur = db.run("INSERT INTO tokens(user_id,name,hash,hint,scope,created,expires) VALUES(?,?,?,?,?,?,?)",
                 user_id, name, sha(tok), tok[:7] + "…" + tok[-4:], scope, now, now + days * 86400 if days else None)
    return cur.lastrowid, tok


def current(request: Request):
    """Angemeldeter Benutzer, per Sitzungs-Cookie oder API-Token."""
    now = int(time.time())
    head = request.headers.get("authorization", "")
    user = None
    if head:
        if head[:7].lower() == "bearer ":
            t = db.one("SELECT * FROM tokens WHERE hash=? AND (expires IS NULL OR expires>?)", sha(head[7:].strip()), now)
            if t:
                user = db.one("SELECT * FROM users WHERE id=? AND active=1", t["user_id"])
                if user:
                    user["via"], user["scope"] = "token", t["scope"]
                    if (t["last_used"] or 0) < now - 60:
                        db.run("UPDATE tokens SET last_used=? WHERE id=?", now, t["id"])
    elif request.cookies.get(COOKIE):
        user = db.one("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=? AND s.expires>? "
                      "AND u.active=1", sha(request.cookies[COOKIE]), now)
        if user:
            user["via"], user["scope"] = "session", "schreiben"
            # Schutz gegen fremde Webseiten: ändernde Aufrufe brauchen einen eigenen Header
            if request.method not in ("GET", "HEAD") and request.headers.get("x-stl-copilot") != "1":
                raise HTTPException(403, "header_fehlt")
    if not user:
        raise HTTPException(401, "nicht_angemeldet")
    # Mit einem Einmal-Passwort geht nur eines: ein neues vergeben
    if user["must_change"] and user["via"] == "session" and request.url.path not in (
            "/api/v1/me", "/api/v1/me/password", "/api/v1/logout"):
        raise HTTPException(403, "passwort_aendern")
    user["prefs"] = json.loads(user["prefs"])
    user["can_write"] = user["role"] in ("bearbeiter", "admin") and user["scope"] == "schreiben"
    return user


def session_only(request: Request):
    user = current(request)
    if user["via"] != "session":
        raise HTTPException(403, "nur_im_browser")
    return user


def admin(request: Request):
    user = session_only(request)
    if user["role"] != "admin":
        raise HTTPException(403, "nur_admin")
    return user
