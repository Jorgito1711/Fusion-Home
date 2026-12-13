import json

from . import db

ROOMS = [("Salón", "sofa"), ("Cocina", "cooking-pot"), ("Dormitorio", "bed-double"), ("Entrada", "door-closed")]
SENSORS = {"Salón": (20.1, 46), "Cocina": (19.8, 52), "Dormitorio": (18.6, 49), "Entrada": (18.2, 50)}
LIGHTS = [("Lámpara", "Salón", True), ("Techo", "Salón", False), ("Encimera", "Cocina", True), ("Mesilla", "Dormitorio", False)]


def load(c):
    if c.execute("SELECT 1 FROM rooms WHERE is_demo=1").fetchone():
        raise ValueError("La demostración ya está cargada.")
    with db.tx(c):
        pos = c.execute("SELECT COALESCE(MAX(position),-1)+1 FROM rooms").fetchone()[0]
        room = {n: c.execute("INSERT INTO rooms(name,icon,position,is_demo) VALUES(?,?,?,1)",
                             (n, i, pos + k)).lastrowid for k, (n, i) in enumerate(ROOMS)}
        ids = {}

        def add(name, kind, where, state):
            i = c.execute("INSERT INTO devices(name,type,room_id,source,external_id) VALUES(?,?,?,'demo',?)",
                          (name, kind, room[where], f"demo:{kind}:{name}:{where}")).lastrowid
            c.execute("INSERT INTO demo_state VALUES(?,?)", (i, json.dumps(state)))
            ids[name] = i

        for n, r, on in LIGHTS:
            add(n, "light", r, {"on": on})
        add("Puerta principal", "lock", "Entrada", {"locked": True})
        add("Termostato", "thermostat", "Salón", {"target": 21.0, "current": 19.5})
        for r, (t, h) in SENSORS.items():
            add(f"Sensor {r}", "sensor", r, {"temperature": t, "humidity": h})
        off = [{"device_id": ids[n], "state": {"on": False}} for n, _, _ in LIGHTS]
        cine = [{"device_id": ids["Lámpara"], "state": {"on": True}}] + off[1:]
        noche = off + [{"device_id": ids["Puerta principal"], "state": {"locked": True}}]
        for k, (n, i, d, a) in enumerate([("Cine", "clapperboard", "Solo la lámpara del salón", cine),
                                          ("Buenas noches", "moon", "Apaga las luces y cierra la puerta", noche)]):
            c.execute("INSERT INTO scenes(name,icon,description,actions,position,is_demo) VALUES(?,?,?,?,?,1)",
                      (n, i, d, json.dumps(a), k))
