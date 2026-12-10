import os, sys, tempfile
from pathlib import Path
t = Path(tempfile.mkdtemp())
os.environ["FUSION_DATA_DIR"], os.environ["FUSION_KEY_DIR"] = str(t / "data"), str(t / "keys")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient
from backend import crypto, db
from backend.main import app


def ok(cond, msg):
    assert cond, "FALLO: " + msg
    print("OK ", msg)


with TestClient(app) as c:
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
    ok([r["name"] for r in c.get("/api/house").json()["rooms"]] == ["Salón"], "los datos persisten tras reiniciar")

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

m = db.MIGRATIONS / "0002_prueba.sql"
m.write_text("CREATE TABLE prueba(x);")
try:
    db.migrate()
    ok(any(db.BACKUPS.glob("premigration-v1-*.db")), "se hace copia antes de migrar")
    with db.session() as c:
        ok(c.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 1, "la migración conserva los datos")
finally:
    m.unlink()
try:
    db.migrate(); ok(False, "debe rechazar una base más nueva")
except RuntimeError:
    ok(True, "rechaza arrancar con una base de datos más nueva que el código")
