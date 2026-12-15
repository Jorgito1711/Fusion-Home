import asyncio
import json
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal, Optional

import psutil
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from . import auth, crypto, db, seed, users
from .auth import need

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Kind = Literal["light", "switch", "plug", "sensor", "thermostat", "blind", "lock", "other"]
ALLOWED = {"light": {"on", "brightness", "color_temp"}, "switch": {"on"}, "plug": {"on"},
           "thermostat": {"target"}, "lock": {"locked"}, "blind": {"position"}}
NOT_REAL = "Este dispositivo todavía no está conectado a ningún sistema real, así que no se puede controlar."


async def nightly():
    while True:
        last = max((p.stat().st_mtime for p in db.BACKUPS.glob("daily-*.db")), default=0)
        await asyncio.sleep(max(60, 86400 - (time.time() - last)))
        await asyncio.to_thread(db.backup, "daily")
        db.prune("daily", 14)


@asynccontextmanager
async def lifespan(_):
    db.migrate()
    with db.session() as c:
        c.execute("DELETE FROM sessions WHERE expires_at<=datetime('now')")
        if not c.execute("SELECT 1 FROM users").fetchone():
            print(f"FUSIÓN HOME: código de configuración inicial: {auth.SETUP_CODE}", flush=True)
    with db.session() as c:
        crypto.ensure(c)
    task = asyncio.create_task(nightly())
    yield
    task.cancel()


app = FastAPI(title="FUSIÓN HOME", version="0.5.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(users.router)


@app.exception_handler(sqlite3.IntegrityError)
async def integrity(_, exc):
    return JSONResponse({"detail": "No se pudo guardar: el nombre ya existe o falta una referencia válida."}, 409)


DEVICES = "SELECT d.*, s.state AS demo_state FROM devices d LEFT JOIN demo_state s ON s.device_id=d.id"


def dev(r):
    return {"id": r["id"], "name": r["name"], "type": r["type"], "room_id": r["room_id"], "source": r["source"],
            "favourite": bool(r["favourite"]), "capabilities": json.loads(r["capabilities"]),
            "state": json.loads(r["demo_state"] or "{}"), "simulated": r["source"] == "demo"}


def get_dev(c, i):
    r = c.execute(DEVICES + " WHERE d.id=?", (i,)).fetchone()
    if not r:
        raise HTTPException(404, "El dispositivo no existe.")
    return r


def update(c, table, i, data):
    if "capabilities" in data:
        data["capabilities"] = json.dumps(data["capabilities"])
    if data and c.execute(f"UPDATE {table} SET " + ", ".join(f"{k}=?" for k in data) + " WHERE id=?",
                          [*data.values(), i]).rowcount == 0:
        raise HTTPException(404, "No existe.")


def set_state(c, r, new):
    allowed = ALLOWED.get(r["type"], set())
    for k, v in new.items():
        flag = k in ("on", "locked")
        if k not in allowed or (flag != isinstance(v, bool)) or (not flag and not isinstance(v, (int, float))):
            raise HTTPException(422, f"Valor no válido para {r['name']}.")
    state = {**json.loads(r["demo_state"] or "{}"), **new}
    if "target" in state:
        state["target"] = min(30, max(5, state["target"]))
    c.execute("INSERT OR REPLACE INTO demo_state VALUES(?,?)", (r["id"], json.dumps(state)))
    return state


@app.get("/api/house", dependencies=[Depends(need("house.view"))])
def house():
    with db.session() as c:
        return {
            "rooms": [dict(r) for r in c.execute("SELECT id,name,icon,image,position,is_demo FROM rooms ORDER BY position,id")],
            "devices": [dev(r) for r in c.execute(DEVICES + " ORDER BY d.position,d.id")],
            "cameras": [dict(r) for r in c.execute("SELECT id,name,room_id,source FROM cameras ORDER BY id")],
            "scenes": [dict(r) for r in c.execute("SELECT id,name,icon,description FROM scenes ORDER BY position,id")],
            "demo": bool(c.execute("SELECT 1 FROM devices WHERE source='demo'").fetchone()),
        }


class RoomIn(BaseModel):
    name: Name
    icon: Annotated[str, StringConstraints(max_length=40)] = "door-closed"


class RoomPatch(BaseModel):
    name: Optional[Name] = None
    icon: Optional[Annotated[str, StringConstraints(max_length=40)]] = None


class Order(BaseModel):
    ids: list[int]


@app.post("/api/rooms", status_code=201, dependencies=[Depends(need("house.configure"))])
def room_create(b: RoomIn):
    with db.session() as c:
        pos = c.execute("SELECT COALESCE(MAX(position),-1)+1 FROM rooms").fetchone()[0]
        i = c.execute("INSERT INTO rooms(name,icon,position) VALUES(?,?,?)", (b.name, b.icon, pos)).lastrowid
        return dict(c.execute("SELECT id,name,icon,image,position,is_demo FROM rooms WHERE id=?", (i,)).fetchone())


@app.put("/api/rooms/order", status_code=204, dependencies=[Depends(need("house.configure"))])
def room_order(b: Order):
    with db.session() as c, db.tx(c):
        for pos, i in enumerate(b.ids):
            c.execute("UPDATE rooms SET position=? WHERE id=?", (pos, i))


@app.patch("/api/rooms/{i}", dependencies=[Depends(need("house.configure"))])
def room_edit(i: int, b: RoomPatch):
    with db.session() as c:
        update(c, "rooms", i, b.model_dump(exclude_unset=True, exclude_none=True))
        return dict(c.execute("SELECT id,name,icon,image,position,is_demo FROM rooms WHERE id=?", (i,)).fetchone())


@app.delete("/api/rooms/{i}", status_code=204, dependencies=[Depends(need("house.configure"))])
def room_delete(i: int):
    with db.session() as c:
        n = c.execute("SELECT (SELECT COUNT(*) FROM devices WHERE room_id=?)+(SELECT COUNT(*) FROM cameras WHERE room_id=?)",
                      (i, i)).fetchone()[0]
        if n:
            raise HTTPException(409, f"La habitación tiene {n} elementos. Muévelos o elimínalos antes de borrarla.")
        c.execute("DELETE FROM rooms WHERE id=?", (i,))


class DeviceIn(BaseModel):
    name: Name
    type: Kind
    room_id: int
    capabilities: dict = {}
    favourite: bool = False


class DevicePatch(BaseModel):
    name: Optional[Name] = None
    type: Optional[Kind] = None
    room_id: Optional[int] = None
    capabilities: Optional[dict] = None
    favourite: Optional[bool] = None


@app.post("/api/devices", status_code=201, dependencies=[Depends(need("house.configure"))])
def device_create(b: DeviceIn):
    with db.session() as c:
        i = c.execute("INSERT INTO devices(name,type,room_id,source,capabilities,favourite) VALUES(?,?,?,'manual',?,?)",
                      (b.name, b.type, b.room_id, json.dumps(b.capabilities), int(b.favourite))).lastrowid
        return dev(get_dev(c, i))


@app.patch("/api/devices/{i}", dependencies=[Depends(need("house.configure"))])
def device_edit(i: int, b: DevicePatch):
    with db.session() as c:
        update(c, "devices", i, b.model_dump(exclude_unset=True, exclude_none=True))
        return dev(get_dev(c, i))


@app.delete("/api/devices/{i}", status_code=204, dependencies=[Depends(need("house.configure"))])
def device_delete(i: int):
    with db.session() as c:
        c.execute("DELETE FROM devices WHERE id=?", (i,))


@app.put("/api/devices/{i}/state", dependencies=[Depends(need("devices.control"))])
def device_state(i: int, body: dict):
    with db.session() as c:
        r = get_dev(c, i)
        if r["source"] != "demo":
            raise HTTPException(409, NOT_REAL)
        return {"state": set_state(c, r, body)}


@app.post("/api/scenes/{i}/apply", dependencies=[Depends(need("devices.control"))])
def scene_apply(i: int):
    with db.session() as c:
        s = c.execute("SELECT actions FROM scenes WHERE id=?", (i,)).fetchone()
        if not s:
            raise HTTPException(404, "La escena no existe.")
        with db.tx(c):
            for a in json.loads(s["actions"]):
                r = c.execute(DEVICES + " WHERE d.id=?", (a["device_id"],)).fetchone()
                if r and r["source"] == "demo":
                    set_state(c, r, a["state"])
    return {"ok": True}


@app.post("/api/demo", dependencies=[Depends(need("house.configure"))])
def demo_load():
    with db.session() as c:
        try:
            seed.load(c)
        except ValueError as e:
            raise HTTPException(409, str(e))
    return {"ok": True}


@app.delete("/api/demo", status_code=204, dependencies=[Depends(need("house.configure"))])
def demo_remove():
    """Removes demo devices and scenes. Rooms are kept if they hold anything that is not demo data."""
    with db.session() as c, db.tx(c):
        c.execute("DELETE FROM devices WHERE source='demo'")
        c.execute("DELETE FROM scenes WHERE is_demo=1")
        c.execute("DELETE FROM rooms WHERE is_demo=1 AND id NOT IN (SELECT room_id FROM devices) "
                  "AND id NOT IN (SELECT room_id FROM cameras)")


@app.get("/api/backups", dependencies=[Depends(need("house.configure"))])
def backups():
    return [{"name": p.name, "bytes": p.stat().st_size} for p in sorted(db.BACKUPS.glob("*.db"), reverse=True)]


@app.post("/api/backups", status_code=201, dependencies=[Depends(need("house.configure"))])
def backup_now():
    return {"name": db.backup("manual").name}


@app.get("/api/status")
async def status():
    return {"assistant": "FUSIÓN", "status": "ready", "timestamp": datetime.now().isoformat()}


@app.get("/api/system", dependencies=[Depends(need("house.view"))])
def system():
    memory, disk = psutil.virtual_memory(), psutil.disk_usage("/")
    try:
        temperature = round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000, 1)
    except (OSError, ValueError):
        temperature = None
    gb = 1024**3
    return {"cpu": psutil.cpu_percent(interval=0.2),
            "ram": {"used": round(memory.used / gb, 2), "total": round(memory.total / gb, 2), "percent": memory.percent},
            "temperature": temperature,
            "disk": {"used": round(disk.used / gb, 2), "total": round(disk.total / gb, 2), "percent": disk.percent},
            "uptime": round(datetime.now().timestamp() - psutil.boot_time())}


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
