from datetime import datetime
from pathlib import Path

import psutil
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app = FastAPI(title="FUSIÓN HOME", version="0.4.0")


@app.get("/api/status")
async def status():
    return {"assistant": "FUSIÓN", "status": "ready", "timestamp": datetime.now().isoformat()}


@app.get("/api/system")
def system():
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    try:
        temperature = round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000, 1)
    except (OSError, ValueError):
        temperature = None
    gb = 1024**3
    return {
        "cpu": psutil.cpu_percent(interval=0.2),
        "ram": {"used": round(memory.used / gb, 2), "total": round(memory.total / gb, 2), "percent": memory.percent},
        "temperature": temperature,
        "disk": {"used": round(disk.used / gb, 2), "total": round(disk.total / gb, 2), "percent": disk.percent},
        "uptime": round(datetime.now().timestamp() - psutil.boot_time()),
    }


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
