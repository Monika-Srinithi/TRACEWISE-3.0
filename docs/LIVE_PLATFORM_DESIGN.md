# TRACEWISE 3.0 – Live Operational Data Platform Design & Execution Guide

## 1. Service Topology

Six independent FastAPI microservices communicate over HTTP with W3C `traceparent` distributed trace propagation:

| Service | Default Port | Responsibility | Storage |
|---|---|---|---|
| `producer` | `8001` | Accepts `POST /events` & runs continuous shipment lifecycle generator | Stateless |
| `broker` | `8002` | Persistent stream queue (`publish`, `consume`, `ack`, `DEAD_LETTER`) | SQLite WAL (`broker.db`) / Redis Streams |
| `consumer` | `8003` | Polls broker, calls validator & processor, ACKs or dead-letters | Stateless |
| `schema_validator` | `8004` | Validates shipment event schema, status enum, weight, schema version | Stateless |
| `processor` | `8005` | Persists `shipments` & `processing_events` via SQLAlchemy | SQLite WAL (`operational.db`) / PostgreSQL |
| `telemetry` | `8006` | Scrapes `/health` & `/metrics`, ingests structured JSON logs & OTel spans | SQLite WAL (`telemetry.db`) |

## 2. Running Locally (Native Multi-Process Mode)

```powershell
python scripts/run_local_platform.py
```

Optional flags:
- `--data-dir data/platform` — directory for SQLite WAL databases and `.jsonl` logs
- `--port-offset 100` — shift all ports (e.g., 8101–8106)
- `--duration 10` — run for 10 seconds and shut down cleanly

Press `Ctrl+C` to gracefully terminate all 6 child processes.

## 3. Running with Docker Compose (Docker-enabled hosts)

```bash
docker compose -f logistics_platform/docker-compose.yml up --build
```
