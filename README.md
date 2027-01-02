# NetSentinel
### Network Traffic Analytics & Anomaly Detection

[Open the interactive HTTPS dashboard](https://netsentinel-dashboard-s9oh.onrender.com) · [API and worker health](https://netsentinel-dashboard-s9oh.onrender.com/api/health)

Choose **Replay demo traffic**, then open **Threat alerts** and select a flow to inspect its model and feature contributions. Render may take a minute to wake after inactivity. The free PostgreSQL preview expires **1 February 2027 at 05:09 UTC**. Local Docker remains available independently.

[![CI](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/workflows/ci.yml)

A working network-security research platform with a React SOC console, persistent investigations, asynchronous traffic processing, and explainable hybrid detection. Built for a MacBook M1 and ordinary CPU containers.

**Research status:** the bundled versioned models are trained on explicitly synthetic flows. Official CICIDS2017 acquisition is blocked by its registration form; independent CSE-CIC-IDS2018 evaluation therefore remains pending. The application refuses to report a synthetic model as a CIC benchmark. A real 2018 prefix was used to validate ingestion, not model accuracy. [Evidence and limitations](docs/VALIDATION.md).

![SOC overview](docs/screenshots/overview.png)

[Alert investigation screenshot](docs/screenshots/investigation.png) · [Verification evidence](docs/VALIDATION.md) · [Recovery log](HANDOFF.md)

## Start the complete application

```bash
docker compose up --build -d --wait
```

Open **http://localhost:8080** and choose **Replay demo traffic**. Five services start: frontend, API, worker, PostgreSQL and Redis. The worker scores the replay, stores flows and detections, and updates pipeline progress. The interface polls every five seconds. No credentials or datasets are required for the synthetic demonstration.

```bash
docker compose ps
docker compose logs --tail=100 api worker
docker compose down                 # preserves database volumes
```

Only the frontend binds to localhost. PostgreSQL and Redis remain on the private Compose network. The demo retains the most recent 20,000 flows. Do not use `down -v` unless intentionally deleting the demo database.

## Working capabilities

- Traffic timeline, address search, severity filters, pagination and event-level investigation.
- XGBoost attack probability and multiclass classification, benign-only Isolation Forest, rolling source activity, and transparent risk ranking.
- Exact native TreeSHAP explanations in log-odds space, linked to flow evidence and model version.
- Persistent alert acknowledgements/resolution with an audit trail; protected operator mutations.
- Database-backed jobs with transactional progress, stale-job recovery, Redis Streams notifications and database polling fallback.
- CSV, Parquet, Zeek TSV/JSON and Suricata EVE **flow** ingestion. PCAP is converted by external Zeek; packet payloads never enter the dashboard.
- Streaming file readers, bounded batches, SQLite deduplication ledger, atomic compressed Parquet chunks and resume guards.
- Chronological 60/20/20 development splits with a 60-second embargo, train-only anomaly fitting, validation-only threshold selection, held-out reporting and independent-dataset commands.
- Immutable model directories, artifact integrity hashes, atomic active-model pointer, model comparison, optional MLflow tracking and feature-distribution monitoring.

## Operator mode

Guest users can read synthetic data and enqueue bounded demo replays. They cannot upload flows, run arbitrary predictions or change alert states. For a private sensor deployment, generate an operator secret and set `DEMO_MODE=false` and `API_KEY` in an untracked `.env` file. Also replace the development database password before first initialization. Never place secrets in frontend environment variables or Git.

```bash
docker compose down  # free the loopback port and preserve the demo volumes
cp -n .env.example .env
# Edit .env locally: DEMO_MODE=false, API_KEY=<32 or more random characters>, POSTGRES_PASSWORD=<unique password>
docker compose -p netsentinel-private up -d --build --wait
```

Use **Guest analyst → Operator access** to enter the bearer token in tab memory. Private mode requires the token for reads as well as writes; demo replay is disabled. Upload small sensor CSV/JSONL batches in **Data pipelines**, or use `POST /api/ingest`. For research files larger than 5 MB or 2,000 records, use the offline CLI below. API documentation is at `/docs` on a direct API development instance; OpenAPI JSON is `/openapi.json`.

This is single-workspace operator authentication, not multi-tenant RBAC or enterprise SSO. See [security boundaries](SECURITY.md).

## Reproduce training and evaluation

Python 3.12 is required. Linux uses the CPU-only XGBoost wheel; macOS uses the native wheel.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
pip install --no-deps .

# Reproduce a synthetic model in a separate registry:
netsentinel demo --rows 7000 --output artifacts/reproduced

# Acquire GeneratedLabelledFlows from the official CICIDS2017 source first.
# Repeat for each day's CSV. Never use timestamp-free MachineLearningCSV for chronological splits.
netsentinel ingest data/raw/2017/Tuesday.csv --dataset cicids2017 --source cic
netsentinel train --lake data/lake --max-rows 100000 --output artifacts/research-models

# Resume the official Wednesday 2018 CSV download (358 MB); no AWS credentials:
python scripts/download_2018.py
netsentinel ingest data/raw/Wednesday-14-02-2018.csv --dataset cicids2018 --source cic
netsentinel evaluate --lake data/lake --models artifacts/research-models --max-rows 100000
```

These paths illustrate user-supplied 2017 files; the repository does not contain those datasets. Ingest multiple days before training; a chronologically earlier benign-only partition is rejected. The independent command freezes thresholds and excludes exact feature overlap with the development dataset. The default sample is capped at 100,000 vectors, selected deterministically across the scanned files; it is **not** a full-dataset score. [Dataset provenance, units and licensing](docs/DATASETS.md) · [Research methodology](docs/METHODOLOGY.md).

```bash
# Sensor adapters and Parquet use the same bounded ingestion engine:
netsentinel ingest conn.log --source zeek --dataset sensor
netsentinel ingest eve.json --source eve --dataset sensor
netsentinel ingest flows.parquet --source canonical --dataset sensor

# PCAP conversion on an authorized capture, with Zeek installed:
mkdir -p data/zeek
cd data/zeek
zeek -r /absolute/path/capture.pcap
# Then run netsentinel ingest conn.log --source zeek --dataset sensor
```

Large-data CLI storage is separate from the web event store. It produces research Parquet, not millions of PostgreSQL dashboard rows. Web ingestion accepts bounded sensor batches and runs the hybrid worker. This separation keeps web-service storage predictable.

## Verification

```bash
.venv/bin/pytest -q
.venv/bin/ruff check backend tests scripts
.venv/bin/python scripts/smoke.py       # running Docker stack
cd frontend
npm ci
npm run build
npx playwright install chromium
npm run test:e2e                       # running Docker stack
cd ..
netsentinel benchmark
python scripts/benchmark_ingestion.py
```

Measured benchmark artifacts are committed under `artifacts/`. They identify synthetic inputs, batch size, platform, throughput, latency and peak process RSS. They are not production capacity guarantees. CI repeats Python tests, production frontend build, Compose startup, HTTP integration checks and desktop/mobile browser workflows. A separate release workflow publishes CPU Docker images to GHCR after successful CI on `main`.

## Deployment

Railway provisioning was attempted on the authenticated account and rejected with **“Free plan resource provision limit exceeded. Please upgrade to provision more resources!”** No paid upgrade or change to existing projects was made. [Railway service plan and exact deployment settings](docs/DEPLOYMENT.md) are ready for an account with available capacity.

The hosted preview uses the [compact Render configuration](render.yaml) with a PostgreSQL-backed worker. [Free hosting limits and verification commands](docs/DEPLOYMENT.md#compact-free-preview).

A temporary public preview can be started with `cloudflared tunnel --url http://localhost:8080`. It is a development tunnel dependent on this Mac and the process remaining online; it is not a Railway deployment or production hosting.

## Repository map

| Path | Responsibility |
| --- | --- |
| `backend/netsentinel/` | APIs, durable worker, schema adapters, ingestion and ML |
| `frontend/` | React/TypeScript/Tailwind console, charts and Playwright workflows |
| `artifacts/` | Actual measurements, dataset provenance and trusted versioned demo models |
| `tests/` | Validation, recovery, ML correctness and API access tests |
| `scripts/` | Dataset acquisition, stack smoke check and throughput benchmarks |
| `docs/` | Architecture, methodology, deployment, limitations and validation evidence |

[Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE). Dataset licenses remain separate from the code license.
