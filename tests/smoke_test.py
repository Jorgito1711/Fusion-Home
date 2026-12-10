import os, sys, tempfile
from pathlib import Path
t = Path(tempfile.mkdtemp())
os.environ["FUSION_DATA_DIR"], os.environ["FUSION_KEY_DIR"] = str(t / "data"), str(t / "keys")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient
from backend import auth, crypto, db
from backend.main import app


def ok(cond, msg):
    assert cond, "FALLO: " + msg
    print("OK ", msg)


with TestClient(app) as c:
    ok(c.get("/api/house").status_code == 401 and c.get("/api/system").status_code == 401, "sin sesión la API devuelve 401")
    ok(c.get("/api/status").status_code == 200 and c.get("/api/auth/state").json()["setup_needed"], "estado público y configuración inicial pendiente")
    adm = {"username": "Jorge", "display_name": "Jorge", "password": "una-clave-larga-1"}
    ok(c.post("/api/auth/setup", json={**adm, "code": "malo"}).status_code == 403, "el código de configuración es obligatorio")
    ok(c.post("/api/auth/setup", json={**adm, "password": "corta", "code": auth.SETUP_CODE}).status_code == 422, "contraseña corta rechazada")
    r = c.post("/api/auth/setup", json={**adm, "code": auth.SETUP_CODE})
    ok(r.status_code == 201 and "httponly" in r.headers["set-cookie"].lower() and "samesite=lax" in r.headers["set-cookie"].lower(), "cuenta creada con cookie HttpOnly")
    ok(c.post("/api/auth/setup", json={**adm, "code": auth.SETUP_CODE}).status_code == 409, "no se puede crear un segundo administrador")
    with db.session() as q:
        ok("$2b$" in q.execute("SELECT password_hash FROM users").fetchone()[0] and "una-clave" not in str(q.execute("SELECT * FROM users").fetchall()), "contraseña guardada con bcrypt")
    ok(c.post("/api/rooms", json={"name": "X"}, headers={"Origin": "http://malo.example"}).status_code == 403, "se rechaza un origen distinto")
    h = c.get("/api/house").json()
    ok(h["rooms"] == [] and not h["demo"], "una instalación nueva empieza con la casa vacía")
    ok(c.post("/api/demo").status_code == 200 and c.post("/api/demo").status_code == 409, "la demostración se carga una sola vez")
    h = c.get("/api/house").json()
    lights = [d for d in h["devices"] if d["type"] == "light"]
    ok(len(h["rooms"]) == 4 and len(lights) == 4 and all(d["simulated"] for d in h["devices"]), "dispositivos de demo marcados como simulados")
    ok(c.put(f"/api/devices/{lights[1]['id']}/state", json={"on": True}).json()["state"]["on"], "un dispositivo de demo cambia de estado")
    ok(c.put(f"/api/devices/{lights[1]['id']}/state", json={"on": "sí"}).status_code == 422, "se rechazan valores no válidos")
    sc = [s for s in h["scenes"] if s["name"] == "Buenas noches"][0]
    c.post(f"/api/scenes/{sc['id']}/apply")
    h = c.get("/api/house").json()
    ok(not any(d["state"].get("on") for d in h["devices"] if d["type"] == "light"), "la escena apaga las luces")
    salon = [r for r in h["rooms"] if r["name"] == "Salón"][0]
    ok(c.delete(f"/api/rooms/{salon['id']}").status_code == 409, "no se puede borrar una habitación con dispositivos")
    bano = c.post("/api/rooms", json={"name": " Baño ", "icon": "bath"}).json()
    ok(bano["name"] == "Baño" and c.post("/api/rooms", json={"name": "Baño"}).status_code == 409, "crear habitación y rechazar duplicados")
    d = c.post("/api/devices", json={"name": "Enchufe", "type": "plug", "room_id": salon["id"]}).json()
    ok(c.put(f"/api/devices/{d['id']}/state", json={"on": True}).status_code == 409, "un dispositivo no conectado NO se puede controlar")
    c.patch(f"/api/devices/{d['id']}", json={"room_id": bano["id"]})
    ok(c.delete(f"/api/rooms/{bano['id']}").status_code == 409, "mover un dispositivo cambia de habitación")
    c.patch(f"/api/devices/{d['id']}", json={"room_id": salon["id"]})
    ok(c.delete(f"/api/rooms/{bano['id']}").status_code == 204, "una habitación vacía se borra")
    c.delete("/api/demo")
    h = c.get("/api/house").json()
    ok([r["name"] for r in h["rooms"]] == ["Salón"] and [x["name"] for x in h["devices"]] == ["Enchufe"], "quitar la demo conserva los datos del usuario")
    ok(c.post("/api/backups").status_code == 201 and len(c.get("/api/backups").json()) == 1, "copia de seguridad manual")

with TestClient(app) as c:
    ok(c.post("/api/auth/login", json={"username": "jorge", "password": "otra"}).status_code == 401, "contraseña incorrecta rechazada")
    ok(c.post("/api/auth/login", json={"username": "jorge", "password": adm["password"]}).status_code == 200, "el inicio de sesión funciona tras reiniciar")
    ok([r["name"] for r in c.get("/api/house").json()["rooms"]] == ["Salón"], "los datos persisten tras reiniciar")

with TestClient(app) as c:
    codes = [c.post("/api/auth/login", json={"username": "nadie", "password": "x"}).status_code for _ in range(6)]
    ok(codes[:5] == [401] * 5 and codes[5] == 429, "bloqueo temporal tras 5 intentos fallidos")
    c.post("/api/auth/login", json={"username": "jorge", "password": adm["password"]})
    with db.session() as q:
        q.execute("INSERT INTO users(username,display_name,password_hash,role_id) VALUES('hija','Hija',?,(SELECT id FROM roles WHERE name='member'))", (auth.hash_pw("clave-de-la-hija"),))
    c.post("/api/auth/logout")
    ok(c.get("/api/house").status_code == 401, "cerrar sesión invalida la cookie")
    c.post("/api/auth/login", json={"username": "hija", "password": "clave-de-la-hija"})
    ok(c.get("/api/house").status_code == 200 and c.post("/api/rooms", json={"name": "Y"}).status_code == 403, "un miembro ve la casa pero no puede configurarla")

key = crypto.KEY.read_bytes()
ok(crypto.decrypt(crypto.encrypt("token")) == "token" and oct(crypto.KEY.stat().st_mode)[-3:] == "600", "cifrado correcto y clave con permisos 600")
with db.session() as c:
    c.execute("INSERT INTO integrations(kind,token_enc) VALUES('homeassistant',?)", (crypto.encrypt("x"),))
    crypto.KEY.unlink()
    try:
        crypto.ensure(c); ok(False, "debe negarse a crear otra clave")
    except RuntimeError:
        ok(not crypto.KEY.exists(), "si falta la clave y hay secretos, no crea una nueva")
    crypto.KEY.write_bytes(key)

m = db.MIGRATIONS / "0003_prueba.sql"
m.write_text("CREATE TABLE prueba(x);")
try:
    db.migrate()
    ok(any(db.BACKUPS.glob("premigration-v2-*.db")), "se hace copia antes de migrar")
    with db.session() as c:
        ok(c.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 1, "la migración conserva los datos")
finally:
    m.unlink()
try:
    db.migrate(); ok(False, "debe rechazar una base más nueva")
except RuntimeError:
    ok(True, "rechaza arrancar con una base de datos más nueva que el código")
