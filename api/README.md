# Store Intelligence System
### Purplle Tech Challenge 2026 — Round 2

An end-to-end AI-powered store intelligence pipeline built on raw CCTV footage. Detects, tracks, and analyses customer behaviour in real time — with production-ready APIs, event streaming, anomaly detection, and a live dashboard.

---

## Architecture Overview

```
CCTV Feeds / Video Files
    ↓
Frame Extractor (OpenCV / FFmpeg)
    ↓
Person Detector (YOLOv8n)  →  Multi-Object Tracker (ByteTrack)
    ↓                               ↓
Zone Classifier (Polygon ROI)   Dwell / Crowd Anomaly Detector
    ↓
Event Schema → Kafka / Redis Streams
    ↓
Event Enricher → Aggregation Engine → Time-Series DB (InfluxDB)
    ↓                                        ↓
Alert Publisher                       Heatmap Builder
    ↓                                        ↓
REST API  +  WebSocket  +  Dashboard  +  PagerDuty Alerts
```

---

## Technology Choices & Rationale

| Component | Choice | Why |
|---|---|---|
| Object Detection | YOLOv8n | Best latency/accuracy tradeoff at 30fps; nano variant fits on CPU |
| Tracking | ByteTrack | State-of-the-art multi-object tracking, handles occlusion well |
| Event Streaming | Redis Streams (dev) / Kafka (prod) | Redis for local dev simplicity; Kafka for at-scale durability |
| Time-Series DB | InfluxDB / TimescaleDB | Native time-series queries, downsampling, retention policies |
| API Framework | FastAPI | Async first, auto OpenAPI docs, WebSocket support built-in |
| Storage | PostgreSQL + S3/MinIO | Structured data + raw frames separately stored |
| Dashboard | React + Recharts | Live WebSocket updates, heatmap overlays |

---

## Project Structure

```
store-intelligence/
├── pipeline/
│   ├── ingestion/         Video source adapters (RTSP, file, webcam)
│   ├── detection/         YOLOv8 inference wrapper
│   ├── tracking/          ByteTrack multi-object tracker
│   ├── zones/             Polygon ROI zone classifier
│   └── anomaly/           Dwell time & crowd density anomaly detection
├── streaming/
│   ├── schema/            Pydantic event schemas + Avro definitions
│   ├── producer/          Async event publisher
│   └── consumer/          Stream consumers + processors
├── analytics/
│   ├── aggregator/        Hourly/zone metric rollups
│   └── heatmap/           Spatial occupancy grid builder
├── api/
│   ├── routes/            FastAPI routers (footfall, zones, alerts, heatmap)
│   ├── models/            SQLAlchemy models
│   └── middleware/        Auth, rate limiting, logging
├── dashboard/             React live dashboard
├── config/                Environment configs, zone definitions
├── tests/                 Unit + integration tests
└── docs/                  ADRs, event schema docs
```

---

## Quick Start

```bash
# 1. Clone and install
git clone <repo>
cd store-intelligence
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Start infrastructure
docker-compose up -d  # Redis, PostgreSQL, InfluxDB

# 3. Configure zones
cp config/zones.example.json config/zones.json
# Edit zones.json to define polygon ROIs for your store layout

# 4. Run the pipeline
python -m pipeline.main --source path/to/video.mp4

# 5. Start the API server
uvicorn api.main:app --reload --port 8000

# 6. Open dashboard
cd dashboard && npm install && npm run dev
```

---

## API Endpoints

### Footfall & Occupancy
```
GET  /api/v1/footfall?start=<iso>&end=<iso>&zone=<id>
GET  /api/v1/occupancy/current
GET  /api/v1/occupancy/history?interval=1h&lookback=24h
```

### Zone Analytics
```
GET  /api/v1/zones
GET  /api/v1/zones/{zone_id}/stats
GET  /api/v1/zones/{zone_id}/heatmap
```

### Dwell & Behaviour
```
GET  /api/v1/dwell?zone=<id>&percentile=90
GET  /api/v1/tracks/{track_id}/journey
```

### Alerts
```
GET  /api/v1/alerts?status=active&severity=high
POST /api/v1/alerts/{alert_id}/acknowledge
WS   /ws/alerts          Real-time alert stream
WS   /ws/occupancy       Real-time occupancy updates
```

### Heatmap
```
GET  /api/v1/heatmap?start=<iso>&end=<iso>&resolution=50
```

---

## Event Schema

Every detection event is published with this schema:

```json
{
  "event_id": "uuid",
  "event_type": "person_detected | zone_entered | zone_exited | dwell_alert | crowd_alert",
  "camera_id": "cam_01",
  "timestamp": "2026-05-30T10:23:45.123Z",
  "track_id": 42,
  "bbox": { "x": 120, "y": 80, "w": 60, "h": 140 },
  "confidence": 0.94,
  "zone_id": "beauty_zone",
  "zone_name": "Beauty & Skincare",
  "dwell_seconds": 45,
  "crowd_count": 3,
  "metadata": {}
}
```

---

## Anomaly Detection Rules

| Anomaly | Trigger | Severity |
|---|---|---|
| Long dwell | Person in zone > 5 min | Medium |
| Crowd buildup | > N persons in zone simultaneously | High |
| Abandoned object | Stationary bbox with no person nearby | High |
| Queue formation | Linear cluster of tracks near checkout | Medium |
| After-hours activity | Detection outside operating hours | Critical |

---

## Production Readiness

- **Structured logging** — JSON logs with correlation IDs, piped to stdout for log aggregator ingestion
- **Health checks** — `/health` (liveness), `/health/ready` (readiness with dependency checks)
- **Metrics endpoint** — Prometheus-compatible `/metrics` for scraping
- **Rate limiting** — Token bucket per API key via Redis
- **Auth** — JWT bearer tokens with role-based access (viewer / analyst / admin)
- **Docker / K8s** — Dockerfile + Helm chart included
- **Graceful shutdown** — Drains in-flight events before exit
- **Idempotent events** — `event_id` dedup prevents double-counting on replay

---

## Performance Profile

| Metric | Target | Achieved (test hardware) |
|---|---|---|
| Detection latency | < 100ms/frame | ~35ms (YOLOv8n, CPU) |
| End-to-end event lag | < 500ms | ~180ms |
| API p99 latency | < 200ms | ~85ms |
| Throughput | 4 cameras × 15fps | ✅ |

---

## Design Decisions (ADRs)

See `docs/adr/` for full Architecture Decision Records. Key choices:

1. **YOLOv8n over Faster-RCNN** — 3× faster inference; accuracy loss acceptable for counting/tracking (not fine-grained classification)
2. **ByteTrack over DeepSORT** — No appearance embeddings needed; simpler, faster, better occlusion handling
3. **Redis Streams for dev, Kafka for prod** — Same consumer interface, swap by env var; avoids Kafka overhead during development
4. **Polygon ROI zones over grid cells** — Aligns with real store layout; non-rectangular zones (e.g. curved aisles) require polygon support
5. **Async FastAPI over Flask** — WebSocket support, concurrent I/O without thread pool overhead
