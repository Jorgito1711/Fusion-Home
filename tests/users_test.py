import os, sys, tempfile
from pathlib import Path
t = Path(tempfile.mkdtemp())
os.environ["FUSION_DATA_DIR"], os.environ["FUSION_KEY_DIR"] = str(t / "data"), str(t / "keys")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient
from backend import auth, db
from backend.main import app


def ok(cond, msg):
    assert cond, "FALLO: " + msg
    print("OK ", msg)


def login(user, pw):
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    return c, r


PW = "clave-del-admin-1"
with TestClient(app) as admin:
    admin.post("/api/auth/setup", json={"username": "jorge", "display_name": "Jorge", "password": PW, "code": auth.SETUP_CODE})
    me = admin.get("/api/auth/state").json()["user"]
    ok(me["role"] == "admin" and "house.view" in me["permissions"] and "users.manage" in me["permissions"], "el administrador conserva todos los permisos tras la migración")
    admin.post("/api/demo")
    dev = [d for d in admin.get("/api/house").json()["devices"] if d["type"] == "light"][0]

    # crear
    r = admin.post("/api/users", json={"username": "Ana", "display_name": "Ana", "role": "member", "password": "provisional-ana-1"})
    ana = r.json()
    ok(r.status_code == 201 and ana["username"] == "ana" and ana["must_change_password"] and "password" not in str(ana).lower().replace("must_change_password", ""), "crear usuario: respuesta sin contraseña ni hash")
    ok(admin.post("/api/users", json={"username": "ana", "display_name": "X", "role": "guest", "password": "otra-clave-larga"}).status_code == 409, "usuario duplicado rechazado")
    ok(admin.post("/api/users", json={"username": "bob", "display_name": "Bob", "role": "guest", "password": "corta"}).status_code == 422, "contraseña corta rechazada")
    ok(admin.post("/api/users", json={"username": "bob", "display_name": "Bob", "role": "root", "password": "una-clave-larga"}).status_code == 422, "rol inexistente rechazado")
    with db.session() as q:
        ok("provisional" not in str(q.execute("SELECT * FROM users").fetchall()) and "provisional" not in str(q.execute("SELECT * FROM audit_log").fetchall()), "la contraseña no queda en claro ni en el historial")

    # contraseña provisional obligatoria
    a, r = login("ana", "provisional-ana-1")
    ok(r.status_code == 200 and a.get("/api/house").status_code == 403, "con contraseña provisional no se puede usar la app")
    ok(a.get("/api/auth/state").json()["user"]["must_change_password"], "el estado indica que debe cambiarla")
    ok(a.post("/api/auth/password", json={"current": "mala-mala-mala", "new": "nueva-clave-ana-2"}).status_code == 403, "cambio de contraseña con la actual incorrecta rechazado")
    ok(a.post("/api/auth/password", json={"current": "provisional-ana-1", "new": "provisional-ana-1"}).status_code == 422, "la nueva debe ser distinta")
    ok(a.post("/api/auth/password", json={"current": "provisional-ana-1", "new": "nueva-clave-ana-2"}).status_code == 204 and a.get("/api/house").status_code == 200, "cambiar la contraseña desbloquea la cuenta")
    other, _ = login("ana", "nueva-clave-ana-2")
    ok(a.post("/api/auth/password", json={"current": "nueva-clave-ana-2", "new": "tercera-clave-ana-3"}).status_code == 204 and other.get("/api/house").status_code == 401 and a.get("/api/house").status_code == 200, "cambiar la contraseña cierra las otras sesiones y conserva la actual")

    # permisos
    ok(a.get("/api/users").status_code == 403 and a.post("/api/users", json={}).status_code in (403, 422), "un miembro no puede gestionar usuarios")
    ok(a.patch(f"/api/users/{ana['id']}", json={"role": "admin"}).status_code == 403, "un miembro no puede subirse el rol")
    ok(a.put(f"/api/devices/{dev['id']}/state", json={"on": True}).status_code == 200, "un miembro controla dispositivos")
    ok(a.post("/api/rooms", json={"name": "Z"}).status_code == 403, "un miembro no configura la casa")
    ok(admin.patch(f"/api/users/{me['id']}", json={"role": "member"}).status_code == 403 and admin.patch(f"/api/users/{me['id']}", json={"active": False}).status_code == 403, "el administrador no puede quitarse el rol ni desactivarse")
    ok(admin.post(f"/api/users/{me['id']}/delete", json={"admin_password": PW}).status_code == 403, "nadie puede borrarse a sí mismo")
    ok(admin.post(f"/api/users/{me['id']}/password", json={"password": "otra-clave-larga"}).status_code == 403, "el reinicio de contraseña ajena no vale para uno mismo")

    # invitado
    g = admin.post("/api/users", json={"username": "invitado", "display_name": "Invitado", "role": "guest", "password": "clave-invitado-1"}).json()
    gc, _ = login("invitado", "clave-invitado-1")
    gc.post("/api/auth/password", json={"current": "clave-invitado-1", "new": "clave-invitado-2"})
    ok(gc.get("/api/house").status_code == 200 and gc.put(f"/api/devices/{dev['id']}/state", json={"on": False}).status_code == 403, "el invitado ve la casa pero no controla")
    ok(gc.post("/api/scenes/1/apply").status_code == 403, "el invitado no activa escenas")

    # cambio de rol y desactivación revocan sesiones
    ok(admin.patch(f"/api/users/{ana['id']}", json={"role": "guest"}).json()["role"] == "guest" and a.get("/api/house").status_code == 401, "cambiar el rol cierra las sesiones de esa persona")
    a, _ = login("ana", "tercera-clave-ana-3")
    ok(a.put(f"/api/devices/{dev['id']}/state", json={"on": True}).status_code == 403, "el nuevo rol se aplica de inmediato")
    admin.patch(f"/api/users/{g['id']}", json={"active": False})
    ok(gc.get("/api/house").status_code == 401 and login("invitado", "clave-invitado-2")[1].status_code == 401, "una cuenta desactivada pierde la sesión y no puede entrar")
    ok(admin.patch(f"/api/users/{g['id']}", json={"active": True}).json()["active"] and login("invitado", "clave-invitado-2")[1].status_code == 200, "reactivar la cuenta permite entrar de nuevo")
    admin.patch(f"/api/users/{g['id']}", json={"display_name": "Invitada", "username": "invitada"})
    ok(login("invitada", "clave-invitado-2")[1].status_code == 200, "editar nombre y usuario")

    # restablecer y revocar
    ok(admin.post(f"/api/users/{ana['id']}/password", json={"password": "reinicio-ana-4-xx"}).status_code == 204 and a.get("/api/house").status_code == 401, "restablecer la contraseña cierra sus sesiones")
    a, _ = login("ana", "reinicio-ana-4-xx")
    ok(a.get("/api/house").status_code == 403, "tras el reinicio debe elegir su propia contraseña")
    a.post("/api/auth/password", json={"current": "reinicio-ana-4-xx", "new": "definitiva-ana-5"})
    ok(admin.post(f"/api/users/{ana['id']}/sessions/revoke").status_code == 204 and a.get("/api/house").status_code == 401, "revocar sesiones")

    # borrado seguro
    ok(admin.post(f"/api/users/{ana['id']}/delete", json={"admin_password": PW}).status_code == 409, "no se borra una cuenta activa")
    admin.patch(f"/api/users/{ana['id']}", json={"active": False})
    ok(admin.post(f"/api/users/{ana['id']}/delete", json={"admin_password": "mal-mal-mal-1"}).status_code == 403, "borrar exige la contraseña del administrador")
    ok(admin.post(f"/api/users/{ana['id']}/delete", json={"admin_password": PW}).status_code == 204 and ana["id"] not in [u["id"] for u in admin.get("/api/users").json()], "borrado correcto tras desactivar y confirmar")

    # segundo administrador y último administrador
    admin.post("/api/users", json={"username": "marta", "display_name": "Marta", "role": "admin", "password": "clave-marta-1234"})
    m, _ = login("marta", "clave-marta-1234")
    m.post("/api/auth/password", json={"current": "clave-marta-1234", "new": "clave-marta-5678"})
    ok(m.patch(f"/api/users/{me['id']}", json={"active": False}).status_code == 200 and admin.get("/api/house").status_code == 401, "un administrador puede desactivar a otro y su sesión se cierra")
    ok(m.patch(f"/api/users/{me['id']}", json={"role": "member"}).status_code == 200 and m.get("/api/users").status_code == 200, "siempre queda un administrador activo")
    with db.session() as q:
        n = q.execute("SELECT COUNT(*) FROM users u JOIN roles r ON r.id=u.role_id WHERE r.name='admin' AND u.active=1").fetchone()[0]
    ok(n == 1, "exactamente un administrador activo")
    log = m.get("/api/audit").json()
    ok({"user.create", "user.edit", "password.reset", "user.delete", "password.change"} <= {x["action"] for x in log}, "el historial registra las acciones")
    ok(all(u["last_login_at"] for u in m.get("/api/users").json() if u["username"] in ("marta",)), "se guarda el último acceso")
