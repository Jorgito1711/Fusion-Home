import hashlib
import secrets
import time
from typing import Annotated
from urllib.parse import urlparse

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from . import db

router = APIRouter(prefix="/api/auth")
COOKIE, DAYS = "fusion_session", 30
SETUP_CODE = secrets.token_hex(4)  # new on every start; printed in the container log while no user exists
FAILS: dict = {}
User = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


def hash_pw(pw): return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode()
def policy(pw): return "La contraseña debe tener entre 10 y 72 caracteres." if not 10 <= len(pw) or len(pw.encode()) > 72 else None
def th(tok): return hashlib.sha256(tok.encode()).hexdigest()


DUMMY = hash_pw("contraseña-ficticia")  # keeps the response time equal for unknown users


def blocked(key):
    if FAILS.get(key, (0, 0))[1] > time.time():
        raise HTTPException(429, "Demasiados intentos. Espera cinco minutos.")


def failed(key):
    n = FAILS.get(key, (0, 0))[0] + 1
    FAILS[key] = (n, time.time() + 300 if n >= 5 else 0)


def user_info(c, uid):
    u = c.execute("SELECT u.id,u.username,u.display_name,r.id rid,r.name role,u.must_change_password mcp FROM users u "
                  "JOIN roles r ON r.id=u.role_id WHERE u.id=?", (uid,)).fetchone()
    perms = [r[0] for r in c.execute("SELECT p.code FROM role_permissions rp JOIN permissions p "
                                     "ON p.id=rp.permission_id WHERE rp.role_id=?", (u["rid"],))]
    return {"id": u["id"], "username": u["username"], "display_name": u["display_name"], "role": u["role"], "permissions": perms,
            "must_change_password": bool(u["mcp"])}


def start(c, uid, req, resp):
    tok = secrets.token_urlsafe(32)
    c.execute("INSERT INTO sessions(user_id,token_hash,expires_at) VALUES(?,?,datetime('now',?))",
              (uid, th(tok), f"+{DAYS} days"))
    https = req.url.scheme == "https" or req.headers.get("x-forwarded-proto") == "https"
    resp.set_cookie(COOKIE, tok, max_age=DAYS * 86400, httponly=True, samesite="lax", secure=https)


def need(perm=None):
    """Dependency: requires a valid session and, optionally, a permission."""
    def dep(req: Request):
        origin = req.headers.get("origin")
        if req.method not in ("GET", "HEAD") and origin and urlparse(origin).netloc != req.headers.get("host"):
            raise HTTPException(403, "Origen no permitido.")
        tok = req.cookies.get(COOKIE)
        if not tok:
            raise HTTPException(401, "Inicia sesión.")
        with db.session() as c:
            r = c.execute("SELECT s.id,s.user_id FROM sessions s JOIN users u ON u.id=s.user_id "
                          "WHERE s.token_hash=? AND s.expires_at>datetime('now') AND u.active=1", (th(tok),)).fetchone()
            if not r:
                raise HTTPException(401, "La sesión ha caducado.")
            c.execute("UPDATE sessions SET expires_at=datetime('now',?) WHERE id=? AND expires_at<datetime('now','+29 days')",
                      (f"+{DAYS} days", r["id"]))
            u = user_info(c, r["user_id"])
        if u["must_change_password"] and req.url.path not in ("/api/auth/password", "/api/auth/state", "/api/auth/logout"):
            raise HTTPException(403, "Debes cambiar tu contraseña antes de continuar.")
        if perm and perm not in u["permissions"]:
            raise HTTPException(403, "No tienes permiso para hacer esto.")
        return u
    return dep


class SetupIn(BaseModel):
    username: User
    display_name: Label
    password: str
    code: str


class LoginIn(BaseModel):
    username: str
    password: str


@router.get("/state")
def state(req: Request):
    with db.session() as c:
        empty = c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    try:
        user = need()(req)
    except HTTPException:
        user = None
    return {"setup_needed": empty, "user": user}


@router.post("/setup", status_code=201)
def setup(b: SetupIn, req: Request, resp: Response):
    key = f"setup|{req.client.host}"
    blocked(key)
    if not secrets.compare_digest(b.code.strip().lower(), SETUP_CODE):
        failed(key)
        raise HTTPException(403, "Código de configuración incorrecto.")
    if policy(b.password):
        raise HTTPException(422, policy(b.password))
    with db.session() as c:
        with db.tx(c):
            if c.execute("SELECT 1 FROM users").fetchone():
                raise HTTPException(409, "Ya existe una cuenta de administrador.")
            rid = c.execute("SELECT id FROM roles WHERE name='admin'").fetchone()[0]
            uid = c.execute("INSERT INTO users(username,display_name,password_hash,role_id) VALUES(?,?,?,?)",
                            (b.username, b.display_name, hash_pw(b.password), rid)).lastrowid
        start(c, uid, req, resp)
        c.execute("UPDATE users SET last_login_at=datetime('now') WHERE id=?", (uid,))
        return {"user": user_info(c, uid)}


@router.post("/login")
def login(b: LoginIn, req: Request, resp: Response):
    key = f"{req.client.host}|{b.username.strip().lower()}"
    blocked(key)
    with db.session() as c:
        u = c.execute("SELECT id,password_hash FROM users WHERE username=? AND active=1", (b.username.strip().lower(),)).fetchone()
        good = bcrypt.checkpw(b.password.encode()[:72], (u["password_hash"] if u else DUMMY).encode())
        if not (u and good):
            failed(key)
            raise HTTPException(401, "Usuario o contraseña incorrectos.")
        FAILS.pop(key, None)
        start(c, u["id"], req, resp)
        c.execute("UPDATE users SET last_login_at=datetime('now') WHERE id=?", (u["id"],))
        return {"user": user_info(c, u["id"])}


@router.post("/logout", status_code=204)
def logout(req: Request, resp: Response):
    tok = req.cookies.get(COOKIE)
    if tok:
        with db.session() as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (th(tok),))
    resp.delete_cookie(COOKIE)


class PwChange(BaseModel):
    current: str
    new: str


@router.post("/password", status_code=204)
def change_password(b: PwChange, req: Request, user=Depends(need())):
    """Changes the caller's own password and closes every other session."""
    key = f"pw|{user['id']}"
    blocked(key)
    if policy(b.new):
        raise HTTPException(422, policy(b.new))
    if b.new == b.current:
        raise HTTPException(422, "La nueva contraseña debe ser distinta de la actual.")
    with db.session() as c:
        h = c.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()[0]
        if not bcrypt.checkpw(b.current.encode()[:72], h.encode()):
            failed(key)
            raise HTTPException(403, "La contraseña actual no es correcta.")
        FAILS.pop(key, None)
        with db.tx(c):
            c.execute("UPDATE users SET password_hash=?, must_change_password=0, updated_at=datetime('now') WHERE id=?",
                      (hash_pw(b.new), user["id"]))
            c.execute("DELETE FROM sessions WHERE user_id=? AND token_hash!=?", (user["id"], th(req.cookies[COOKIE])))
            db.audit(c, user["id"], "password.change", user["id"])
