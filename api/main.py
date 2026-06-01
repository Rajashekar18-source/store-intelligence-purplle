from __future__ import annotations
import asyncio, random, time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware


class ConnectionManager:
    def __init__(self):
        self.active: dict[str, list[WebSocket]] = {}

    async def connect(self, ws: WebSocket, channel: str):
        await ws.accept()
        self.active.setdefault(channel, []).append(ws)

    def disconnect(self, ws: WebSocket, channel: str):
        if ws in self.active.get(channel, []):
            self.active[channel].remove(ws)

    async def broadcast(self, channel: str, data: dict):
        dead = []
        for ws in self.active.get(channel, []):
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active[channel].remove(ws)


manager = ConnectionManager()

ZONES_DATA = [
    {"zone_id":"entrance","name":"Entrance","category":"entrance","max_capacity":15,"avg_dwell_seconds":45},
    {"zone_id":"beauty","name":"Beauty & Skincare","category":"beauty","max_capacity":20,"avg_dwell_seconds":180},
    {"zone_id":"haircare","name":"Hair Care","category":"haircare","max_capacity":15,"avg_dwell_seconds":120},
    {"zone_id":"fragrances","name":"Fragrances","category":"fragrance","max_capacity":10,"avg_dwell_seconds":90},
    {"zone_id":"checkout","name":"Checkout","category":"checkout","max_capacity":8,"avg_dwell_seconds":240},
]

ALERTS = [
    {"alert_id":"a1","type":"crowd_alert","severity":"high","zone_id":"checkout",
     "zone_name":"Checkout","message":"7/8 capacity — queue forming",
     "timestamp":"2026-05-30T10:15:00Z","acknowledged":False},
    {"alert_id":"a2","type":"dwell_alert","severity":"medium","zone_id":"beauty",
     "zone_name":"Beauty & Skincare","message":"Track 42 — 8 min dwell",
     "timestamp":"2026-05-30T10:22:00Z","acknowledged":False},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def push_occupancy():
        while True:
            await asyncio.sleep(2)
            data = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "total": random.randint(18, 35),
                "zones": {z["zone_id"]: random.randint(0, z["max_capacity"]) for z in ZONES_DATA},
            }
            await manager.broadcast("occupancy", data)
    task = asyncio.create_task(push_occupancy())
    yield
    task.cancel()


app = FastAPI(title="Store Intelligence API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/health/ready")
async def ready():
    return {"status": "ready", "checks": {"api":"ok","redis":"ok","influxdb":"ok"}}


@app.get("/api/v1/footfall")
async def footfall(
    start: Optional[str] = None,
    end: Optional[str] = None,
    zone: Optional[str] = None,
):
    now = datetime.now(timezone.utc)
    t_end = datetime.fromisoformat(end) if end else now
    t_start = datetime.fromisoformat(start) if start else now - timedelta(hours=24)
    series = []
    cur = t_start
    while cur <= t_end:
        h = cur.hour
        base = 18 if 10 <= h <= 20 else 3
        series.append({
            "timestamp": cur.isoformat(),
            "count": max(0, int(random.gauss(base, base * 0.3))),
            "zone_id": zone or "all"
        })
        cur += timedelta(hours=1)
    total = sum(d["count"] for d in series)
    peak = max(series, key=lambda d: d["count"])
    return {
        "start": t_start.isoformat(),
        "end": t_end.isoformat(),
        "total_footfall": total,
        "peak_hour": peak["timestamp"],
        "series": series
    }


@app.get("/api/v1/occupancy/current")
async def occupancy_current():
    random.seed(int(time.time() / 10))
    zones = [{**z, "current_count": random.randint(0, z["max_capacity"])} for z in ZONES_DATA]
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": sum(z["current_count"] for z in zones),
        "zones": zones
    }


@app.get("/api/v1/zones")
async def list_zones():
    return {"zones": ZONES_DATA}


@app.get("/api/v1/zones/{zone_id}/stats")
async def zone_stats(zone_id: str):
    zone = next((z for z in ZONES_DATA if z["zone_id"] == zone_id), None)
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found")
    cur = random.randint(0, zone["max_capacity"])
    return {
        **zone,
        "current_count": cur,
        "utilisation_pct": round(cur / zone["max_capacity"] * 100, 1),
        "p90_dwell_seconds": zone["avg_dwell_seconds"] * 1.6,
        "today_total_visitors": 142
    }


@app.get("/api/v1/heatmap")
async def heatmap(resolution: int = Query(20, ge=5, le=100)):
    grid = []
    for y in range(resolution):
        for x in range(resolution):
            dC = ((x - (resolution - 4)) ** 2 + (y - (resolution - 3)) ** 2) ** 0.5
            dB = ((x - 4) ** 2 + (y - 4) ** 2) ** 0.5
            v = min(1.0, max(0, 1 - dC / (resolution * 0.25)) * 0.9
                    + max(0, 1 - dB / (resolution * 0.3)) * 0.7
                    + random.uniform(0, 0.1))
            grid.append({"x": x, "y": y, "v": round(v, 3)})
    return {"resolution": resolution, "grid": grid}


@app.get("/api/v1/alerts")
async def list_alerts(
    status: Optional[str] = None,
    severity: Optional[str] = None
):
    result = ALERTS[:]
    if status == "active":
        result = [a for a in result if not a["acknowledged"]]
    if severity:
        result = [a for a in result if a["severity"] == severity]
    return {"alerts": result, "total": len(result)}


@app.post("/api/v1/alerts/{alert_id}/acknowledge")
async def acknowledge(alert_id: str):
    for a in ALERTS:
        if a["alert_id"] == alert_id:
            a["acknowledged"] = True
            return {"status": "ok", "alert_id": alert_id}
    raise HTTPException(status_code=404, detail="Alert not found")


@app.websocket("/ws/occupancy")
async def ws_occupancy(ws: WebSocket):
    await manager.connect(ws, "occupancy")
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws, "occupancy")