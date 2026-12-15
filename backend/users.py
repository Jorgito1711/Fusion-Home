"""Family account management. Every route requires `users.manage`, checked in the backend."""
from typing import Literal, Optional

import bcrypt
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import auth, db
from .auth import Label, User, need

router = APIRouter(prefix="/api")
Role = Literal["admin", "member", "guest"]
COLS = ("u.id,u.username,u.display_name,r.name AS role,u.active,u.created_at,"
        "u.last_login_at,u.must_change_password")
SELF = "No puedes hacer esto con tu propia cuenta."


def row(r):
    d = dict(r)
    d["active"], d["must_change_password"] = bool(d["active"]), bool(d["must_change_password"])
    return d


def target(c, i):
    r = c.execute(f"SELECT {COLS} FROM users u JOIN roles r ON r.id=u.role_id WHERE u.id=?", (i,)).fetchone()
    if not r:
        raise HTTPException(404, "El usuario no existe.")
    return row(r)


def active_admins(c):
    return c.execute("SELECT COUNT(*) FROM users u JOIN roles r ON r.id=u.role_id "
                     "WHERE r.name='admin' AND u.active=1").fetchone()[0]


def revoke(c, i):
    c.execute("DELETE FROM sessions WHERE user_id=?", (i,))


@router.get("/users")
def list_users(me=Depends(need("users.manage"))):
    with db.session() as c:
        return [row(r) for r in c.execute(f"SELECT {COLS} FROM users u JOIN roles r ON r.id=u.role_id ORDER BY u.id")]


@router.get("/roles")
def list_roles(me=Depends(need("users.manage"))):
    with db.session() as c:
        out = {r["name"]: [] for r in c.execute("SELECT name FROM roles")}
        for r in c.execute("SELECT r.name,p.code FROM role_permissions rp JOIN roles r ON r.id=rp.role_id "
                           "JOIN permissions p ON p.id=rp.permission_id ORDER BY p.code"):
            out[r["name"]].append(r["code"])
        return out


class NewUser(BaseModel):
    username: User
    display_name: Label
    role: Role
    password: str


@router.post("/users", status_code=201)
def create(b: NewUser, me=Depends(need("users.manage"))):
    if auth.policy(b.password):
        raise HTTPException(422, auth.policy(b.password))
    with db.session() as c:
        with db.tx(c):
            rid = c.execute("SELECT id FROM roles WHERE name=?", (b.role,)).fetchone()[0]
            uid = c.execute("INSERT INTO users(username,display_name,password_hash,role_id,must_change_password) "
                            "VALUES(?,?,?,?,1)", (b.username, b.display_name, auth.hash_pw(b.password), rid)).lastrowid
            db.audit(c, me["id"], "user.create", uid, {"username": b.username, "role": b.role})
        return target(c, uid)


class Edit(BaseModel):
    username: Optional[User] = None
    display_name: Optional[Label] = None
    role: Optional[Role] = None
    active: Optional[bool] = None


@router.patch("/users/{i}")
def edit(i: int, b: Edit, me=Depends(need("users.manage"))):
    d = b.model_dump(exclude_none=True)
    if i == me["id"] and ("role" in d or "active" in d):
        raise HTTPException(403, "No puedes cambiar tu propio rol ni desactivar tu propia cuenta.")
    with db.session() as c:
        with db.tx(c):
            u = target(c, i)
            loses_admin = u["role"] == "admin" and u["active"] and (d.get("role", "admin") != "admin" or d.get("active", True) is False)
            if loses_admin and active_admins(c) <= 1:
                raise HTTPException(409, "Debe quedar al menos un administrador activo.")
            sets = {k: d[k] for k in ("username", "display_name") if k in d}
            if "active" in d:
                sets["active"] = int(d["active"])
            if "role" in d:
                sets["role_id"] = c.execute("SELECT id FROM roles WHERE name=?", (d["role"],)).fetchone()[0]
            if sets:
                c.execute("UPDATE users SET " + ", ".join(f"{k}=?" for k in sets) + ", updated_at=datetime('now') WHERE id=?",
                          [*sets.values(), i])
            if ("role" in d and d["role"] != u["role"]) or d.get("active") is False:
                revoke(c, i)
            db.audit(c, me["id"], "user.edit", i, {k: v for k, v in d.items()})
        return target(c, i)


class NewPassword(BaseModel):
    password: str


@router.post("/users/{i}/password", status_code=204)
def reset_password(i: int, b: NewPassword, me=Depends(need("users.manage"))):
    """Temporary password set by an admin: the person must choose their own at the next login."""
    if i == me["id"]:
        raise HTTPException(403, "Para tu propia contraseña usa «Cambiar mi contraseña».")
    if auth.policy(b.password):
        raise HTTPException(422, auth.policy(b.password))
    with db.session() as c, db.tx(c):
        target(c, i)
        c.execute("UPDATE users SET password_hash=?, must_change_password=1, updated_at=datetime('now') WHERE id=?",
                  (auth.hash_pw(b.password), i))
        revoke(c, i)
        db.audit(c, me["id"], "password.reset", i)


@router.post("/users/{i}/sessions/revoke", status_code=204)
def revoke_sessions(i: int, me=Depends(need("users.manage"))):
    with db.session() as c, db.tx(c):
        target(c, i)
        revoke(c, i)
        db.audit(c, me["id"], "sessions.revoke", i)


class Confirm(BaseModel):
    admin_password: str


@router.post("/users/{i}/delete", status_code=204)
def delete(i: int, b: Confirm, me=Depends(need("users.manage"))):
    """Only deactivated accounts can be deleted, and the admin must re-enter their own password."""
    if i == me["id"]:
        raise HTTPException(403, SELF)
    key = f"del|{me['id']}"
    auth.blocked(key)
    with db.session() as c:
        h = c.execute("SELECT password_hash FROM users WHERE id=?", (me["id"],)).fetchone()[0]
        if not bcrypt.checkpw(b.admin_password.encode()[:72], h.encode()):
            auth.failed(key)
            raise HTTPException(403, "Tu contraseña no es correcta.")
        auth.FAILS.pop(key, None)
        with db.tx(c):
            u = target(c, i)
            if u["active"]:
                raise HTTPException(409, "Desactiva la cuenta antes de borrarla.")
            c.execute("DELETE FROM users WHERE id=?", (i,))
            db.audit(c, me["id"], "user.delete", i, {"username": u["username"]})


@router.get("/audit")
def audit_log(me=Depends(need("users.manage"))):
    with db.session() as c:
        return [dict(r) for r in c.execute("SELECT id,at,actor_id,action,target_id,detail FROM audit_log ORDER BY id DESC LIMIT 100")]
