# Deployment and cost controls

The [public Render preview](https://netsentinel-dashboard-s9oh.onrender.com) runs in My Workspace. The [Blueprint](https://dashboard.render.com/blueprint/exs-dcs8cp7lk1mc7381fo9g) provisions only the free web service and a free PostgreSQL 18 database in Oregon. Render reports expiration at **2027-02-01 05:09 UTC**. Deployment is manual. For code updates, first verify main CI, deploy the latest commit on the existing service and rerun the remote checks below. Do not recreate the Blueprint or its database.

Keep the bundled models and synthetic-only mode for this public service. The database reference supplies the private URL at runtime. Render stores no research files. Unauthenticated replay is bounded to 2,000 flows per request, three in-flight jobs, and at least five seconds between jobs. The hosted worker retains at most 5,000 events. Full Compose adds Nginx rate limiting. The compact preview relies on API admission controls and the hosting edge.

## Verified account blocker

On 2027-01-01, the authenticated Railway connector listed the owner's existing projects and trial workspace. The account had $3.46 in remaining credits and no paid plan. Creating a separate NetSentinel project returned:

> Free plan resource provision limit exceeded. Please upgrade to provision more resources!

No project or service was created, no existing project was changed, and no paid plan was selected. A Railway production URL is **not available**. An account with sufficient resource capacity is required to continue. Upgrades or additional paid spending require owner approval.

## Service plan once capacity is available

Create a new project named NetSentinel, leaving existing projects untouched. All application services use the repository root as their build context. Supply each service's Railway config-file path from this table:

| Service | Config | Network / environment |
| --- | --- | --- |
| frontend | `deploy/railway.frontend.json` | Public HTTPS domain, port 8080; `API_UPSTREAM=http://api.railway.internal:8000` |
| api | `deploy/railway.api.json` | Private only; `PORT=8000`, PostgreSQL `DATABASE_URL`, Redis `REDIS_URL`, `DEMO_MODE=true`, `MAX_EVENTS=20000` |
| worker | `deploy/railway.worker.json` | Private only; same database, Redis, demo and model settings as API |
| PostgreSQL | Official Railway PostgreSQL service | Persistent database volume; reference its private connection URL |
| Redis | Official Railway Redis service | Private connection URL; configure persistence if desired, but the durable job queue is PostgreSQL |

API/worker model artifacts are baked into the image; no shared model volume is needed. Keep large datasets, Parquet lakes, DuckDB spill files and training on the Mac or dedicated research storage, never in the small application container. Rebuild/redeploy API and worker from the same commit for model changes. The initial app schema is created on startup; start API before worker for the first deployment.

The worker uses a persisted heartbeat. Railway worker process liveness is distinct from API readiness; inspect heartbeat freshness through `/api/health` and run `python -m netsentinel.worker_health` inside the worker for a deep check. PostgreSQL/Redis should have no public TCP proxies.

For real data set `DEMO_MODE=false` and `API_KEY` on both API and worker. Use secret reference variables, not source code. Frontend remains a static bundle with a same-origin proxy; no token belongs in its build variables. Ensure public traffic is HTTPS and apply workspace access controls/backups.

## Resource expectations

Local Compose caps frontend at 128 MB, Redis at 128 MB, PostgreSQL at 256 MB and API/worker at 768 MB each. Limits are ceilings, not measured usage. XGBoost uses CPU-only Linux wheels and two threads. There are no GPUs, paid external ML APIs or cloud training jobs. A five-service always-on deployment consumes usage credits; do not assume it fits a free tier. Review current plan limits and projected usage before provisioning, then set usage alerts/hard limits appropriate to the account. Never silently upgrade a plan.

## Verification after deployment

```bash
BASE_URL=https://<frontend-domain> .venv/bin/python scripts/smoke.py
cd frontend
BASE_URL=https://<frontend-domain> npm run test:e2e
```

Check all five services, worker progress, persisted events after a worker restart, health endpoints and browser errors. A successful build or saved configuration alone does not establish a deployed working application.

## Temporary preview

When the local Compose stack is healthy, `cloudflared tunnel --url http://localhost:8080` can expose the synthetic demonstration at a temporary HTTPS URL. The URL expires with the tunnel process, has no production uptime guarantee, and depends on the Mac remaining online. This is explicitly separate from the blocked Railway deployment. See [Cloudflare Quick Tunnel documentation](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

## Compact free preview

[render.yaml](../render.yaml) defines one free Docker web service and one free PostgreSQL instance. The connection string comes from the database reference. External database access is disabled. The app serves the bundled React client and FastAPI on the same port. A background thread shares the loaded detector and polls PostgreSQL. No Redis service or separate worker is needed. Set COMPACT_DEMO=true, MAX_EVENTS=5000 and DEMO_MODE=true. Leave API_KEY unset. The compact service refuses private data, operator tokens and SQLite. Health requires a current worker heartbeat. Render terminates TLS. Manual deployments allow verification before each update.

[Render Free limits](https://render.com/docs/free) include idle spin-down after 15 minutes and database expiration after 30 days. The URL is independent of this Mac while the service and database are active. A free database is time-limited. Plan any replacement before expiration. Do not upgrade automatically.

Rehearse locally with an untracked POSTGRES_PASSWORD containing a generated URL-safe secret.

```bash
docker compose -f compose.preview.yaml up --build -d --wait
BASE_URL=http://127.0.0.1:18082 .venv/bin/python scripts/smoke.py
BASE_URL=http://127.0.0.1:18082 npm --prefix frontend run test:e2e
```

Use the same two commands with the public HTTPS origin to validate the hosted deployment. The full Compose stack remains the recommended private deployment with separate worker and API processes.
