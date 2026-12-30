import io
import json
import logging
import mimetypes
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import segno
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import NAME, VERSION, abo, auth, caldav, db, einkauf, google, kalender, links, notes, notizen_yaml, sicherung, symbole, update

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
STATIC = Path(__file__).parent / "static"
for _ext, _t in {".js": "text/javascript", ".svg": "image/svg+xml", ".css": "text/css"}.items():
    mimetypes.add_type(_t, _ext)


def cleaner(stop):
    """Räumt beim Start und danach stündlich das Archiv auf."""
    while True:
        try:
            notes.purge()
            symbole.purge()
        except Exception:
            logging.exception("Aufräumen des Archivs fehlgeschlagen")
        if stop.wait(3600):
            return


@asynccontextmanager
async def lifespan(_app):
    db.init()
    for u in db.all_("SELECT id FROM users"):
        kalender.defaults(u["id"])
    name, pw = os.environ.get("ADMIN_USER"), os.environ.get("ADMIN_PASSWORD")
    if name and pw and not db.one("SELECT 1 FROM users"):
        add_user(name, pw, "admin")
    stop = threading.Event()
    threading.Thread(target=cleaner, args=(stop,), daemon=True).start()
    for s in (google.service, caldav.service, abo.service):
        threading.Thread(target=s.worker, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="One Copilot API", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None,
              openapi_url="/api/openapi.json")
api = APIRouter(prefix="/api/v1")
User = Depends(auth.current)
Session = Depends(auth.session_only)
Admin = Depends(auth.admin)


@app.middleware("http")
async def headers(request: Request, call_next):
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                            "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers.setdefault("Cache-Control", "no-store" if request.url.path.startswith("/api/") else "no-cache")
    return r


# ---------------------------------------------------------------- Anmeldung
class Credentials(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class NewUser(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^\S(.*\S)?$")
    password: str = Field(min_length=8, max_length=200)
    role: Literal["benutzer", "admin"] = "benutzer"


def add_user(name, pw, role):
    if db.one("SELECT 1 FROM users WHERE name=?", name):
        raise HTTPException(409, "name_vergeben")
    uid = db.run("INSERT INTO users(name,pw,role,created) VALUES(?,?,?,?)",
                 name, auth.hash_pw(pw), role, int(time.time())).lastrowid
    kalender.defaults(uid)
    return uid


def set_cookie(request, response, user_id):
    response.set_cookie(auth.COOKIE, auth.new_session(user_id), max_age=auth.SESSION_DAYS * 86400, httponly=True,
                        samesite="lax", secure=request.url.scheme == "https")


def client_ip(request):
    return request.client.host if request.client else "?"


@api.get("/status", tags=["Anmeldung"])
def status():
    """Ohne Anmeldung abrufbar: Version und ob die Ersteinrichtung noch fehlt."""
    return {"name": NAME, "version": VERSION, "setup": not db.one("SELECT 1 FROM users")}


_setup_lock = threading.Lock()


@api.post("/setup", tags=["Anmeldung"])
def setup(body: NewUser, request: Request, response: Response):
    with _setup_lock:
        if db.one("SELECT 1 FROM users"):
            raise HTTPException(403, "schon_eingerichtet")
        uid = add_user(body.name, body.password, "admin")
    set_cookie(request, response, uid)
    return {"ok": True}


@api.post("/login", tags=["Anmeldung"])
def login(body: Credentials, request: Request, response: Response):
    set_cookie(request, response, auth.login(body.name, body.password, client_ip(request))["id"])
    return {"ok": True}


class AppLogin(Credentials):
    device: str = Field("App", min_length=1, max_length=60)


@api.post("/app-login", tags=["Anmeldung"])
def app_login(body: AppLogin, request: Request):
    """Für Apps: tauscht Name und Passwort gegen einen API-Token. Er gilt 90 Tage und bis zum nächsten Passwortwechsel."""
    user = auth.login(body.name, body.password, client_ip(request))
    if user["must_change"]:
        raise HTTPException(403, "passwort_aendern")
    tid, tok = auth.new_token(user["id"], body.device, "schreiben", auth.TOKEN_DAYS)
    return {"id": tid, "token": tok, "days": auth.TOKEN_DAYS}


@api.post("/logout", tags=["Anmeldung"])
def logout(request: Request, response: Response, user=Session):
    db.run("DELETE FROM sessions WHERE hash=?", auth.sha(request.cookies[auth.COOKIE]))
    response.delete_cookie(auth.COOKIE)
    return {"ok": True}


# ---------------------------------------------------------------- Eigenes Konto
@api.get("/me", tags=["Konto"])
def me(user=User):
    return {**{k: user[k] for k in ("id", "name", "role", "prefs", "can_write", "via")},
            "must_change": bool(user["must_change"])}


@api.patch("/me/prefs", tags=["Konto"])
def save_prefs(body: dict, user=User):
    if not user["can_write"]:
        raise HTTPException(403, "keine_schreibrechte")
    if body.get("archiveDays", 0) not in notes.ARCHIVE_CHOICES:
        raise HTTPException(400, "eingabe")
    prefs = {**user["prefs"], **body}
    text = json.dumps(prefs)
    if len(text) > 8000:
        raise HTTPException(400, "zu_gross")
    db.run("UPDATE users SET prefs=? WHERE id=?", text, user["id"])
    return prefs


class PasswordChange(BaseModel):
    old: str = Field("", max_length=200, description="Entfällt nach einem Einmal-Passwort")
    new: str = Field(min_length=8, max_length=200)


@api.post("/me/password", tags=["Konto"])
def change_password(body: PasswordChange, request: Request, user=Session):
    if not user["must_change"]:
        auth.login(user["name"], body.old, client_ip(request))
    elif auth.check_pw(body.new, user["pw"]):
        raise HTTPException(400, "passwort_gleich")
    pw = auth.hash_pw(body.new)
    with db.transaction() as c:
        c.execute("UPDATE users SET pw=?, must_change=0 WHERE id=?", (pw, user["id"]))
        c.execute("DELETE FROM sessions WHERE user_id=? AND hash<>?", (user["id"], auth.sha(request.cookies[auth.COOKIE])))
        c.execute("DELETE FROM tokens WHERE user_id=?", (user["id"],))
    return {"ok": True}


class NewToken(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    scope: Literal["lesen", "schreiben"] = "lesen"
    days: int | None = Field(auth.TOKEN_DAYS, ge=1, le=3650, description="Gültigkeit in Tagen, null für unbegrenzt")


@api.get("/tokens", tags=["Konto"])
def tokens(user=Session):
    return db.all_("SELECT id,name,hint,scope,created,expires,last_used FROM tokens WHERE user_id=? ORDER BY id DESC",
                   user["id"])


@api.post("/tokens", tags=["Konto"])
def create_token(body: NewToken, request: Request, user=Session):
    """Der Token wird nur dieses eine Mal gezeigt. Der QR-Code enthält Adresse und Token als JSON."""
    tid, tok = auth.new_token(user["id"], body.name, body.scope, body.days)
    buf = io.BytesIO()
    segno.make(json.dumps({"app": "notiz-copilot", "url": str(request.base_url).rstrip("/"), "token": tok}), error="m").save(
        buf, kind="svg", scale=5, border=3, dark="#000", light="#fff", xmldecl=False)
    return {"id": tid, "token": tok, "qr": buf.getvalue().decode()}


@api.delete("/tokens/{tid}", tags=["Konto"])
def delete_token(tid: int, user=Session):
    db.run("DELETE FROM tokens WHERE id=? AND user_id=?", tid, user["id"])
    return {"ok": True}


# ---------------------------------------------------------------- Verwaltung
class UserPatch(BaseModel):
    role: Literal["benutzer", "admin"] | None = None
    active: bool | None = None
    password: str | None = Field(None, min_length=8, max_length=200)


@api.get("/users", tags=["Verwaltung"])
def users(user=Admin):
    return db.all_("SELECT id,name,role,active,created,(SELECT COUNT(*) FROM tokens t WHERE t.user_id=users.id) "
                   "AS tokens FROM users ORDER BY name COLLATE NOCASE")


@api.post("/users", tags=["Verwaltung"])
def create_user(body: NewUser, user=Admin):
    return {"id": add_user(body.name, body.password, body.role)}


def need_other_admin(c, uid):
    if not c.execute("SELECT 1 FROM users WHERE role='admin' AND active=1 AND id<>?", (uid,)).fetchone():
        raise HTTPException(409, "letzter_admin")


@api.patch("/users/{uid}", tags=["Verwaltung"])
def patch_user(uid: int, body: UserPatch, user=Admin):
    with db.transaction() as c:
        if (body.role and body.role != "admin") or body.active is False:
            need_other_admin(c, uid)
        if body.role:
            c.execute("UPDATE users SET role=? WHERE id=?", (body.role, uid))
        if body.active is not None:
            c.execute("UPDATE users SET active=? WHERE id=?", (int(body.active), uid))
        if body.password:
            c.execute("UPDATE users SET pw=?, must_change=? WHERE id=?",
                      (auth.hash_pw(body.password), int(uid != user["id"]), uid))
        if (body.password and uid != user["id"]) or body.active is False:
            c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        if body.password:
            c.execute("DELETE FROM tokens WHERE user_id=?", (uid,))
    return {"ok": True}


@api.delete("/users/{uid}", tags=["Verwaltung"])
def delete_user(uid: int, user=Admin):
    with db.transaction() as c:
        need_other_admin(c, uid)
        c.execute("DELETE FROM users WHERE id=?", (uid,))
    return {"ok": True}


api.include_router(notizen_yaml.router)  # vor notes, sonst hielte /notes/{nid} „yaml“ für eine Nummer
api.include_router(notes.router)
api.include_router(einkauf.router)
api.include_router(kalender.router)
api.include_router(google.router)
api.include_router(caldav.router)
api.include_router(abo.router)
api.include_router(sicherung.router)
api.include_router(symbole.router)
api.include_router(links.router)
api.include_router(update.router)
app.include_router(api)


@app.get("/api/{rest:path}", include_in_schema=False)
def no_api(rest: str):
    return JSONResponse({"detail": "nicht_gefunden"}, 404)


@app.get("/{name:path}", include_in_schema=False)
def static(name: str):
    p = (STATIC / (name or "index.html")).resolve()
    if STATIC.resolve() not in p.parents or not p.is_file():
        raise HTTPException(404, "nicht_gefunden")
    return FileResponse(p)
