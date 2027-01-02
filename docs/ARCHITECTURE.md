# Architecture and operating model

```mermaid
flowchart LR
  Browser[React SOC console] --> Edge[Nginx frontend]
  Edge --> API[FastAPI]
  API --> PG[(PostgreSQL jobs / events / audits)]
  API --> Redis[(Redis Streams notifications)]
  Redis --> Worker[Detection worker]
  Worker <--> PG
  Worker --> Models[Trusted versioned model artifacts]
  Files[CSV / Parquet / Zeek / EVE] --> CLI[Bounded ingestion CLI]
  CLI --> Ledger[(SQLite dedup and chunk manifest)]
  CLI --> Lake[Partitioned Parquet]
  Lake --> Train[DuckDB bounded sample / local training]
  Train --> Models
  Train -. optional .-> MLflow[MLflow tracking]
```

## Decisions

1. **PostgreSQL is the durable queue.** Redis Streams wakes workers but does not own correctness. Jobs are claimed with `FOR UPDATE SKIP LOCKED`. Events and progress commit together every 100 flows; a unique `(job_id, ordinal)` constraint prevents duplicate writes. A worker that stops mid-job can resume from the last committed batch after its five-minute lease expires. Explicit processing errors mark a job failed. Redis outages fall back to database polling.
2. **SQLite is a single-worker development fallback.** Production/Compose use PostgreSQL. SQLite does not provide PostgreSQL row locking; do not scale workers against SQLite.
3. **Offline research and web processing are separate.** Research ingestion streams records into chunks. Deduplication is disk-backed, complete-source-record based, dataset-scoped. Parquet is partitioned by dataset, with deterministic source-hash/chunk filenames. Only committed manifest entries may be consumed. Orphan files after a crash are rewritten on resume. Reusing a different chunk size or parser for a completed source is rejected.
4. **Memory is explicitly bounded.** CSV/JSON readers iterate, Parquet reads 10,000-row batches, and the default ingestion chunk is 10,000 records. DuckDB gets a 512 MB query memory budget and can spill to disk. Training materializes only a deterministic capped sample (100,000 by default, maximum 500,000); the complete dataset is never collected into Python. Python training memory grows with the explicit sample cap, not dataset size. The runtime keeps 20,000 recent events and uses 100-flow inference batches.
5. **Models are trusted deployment artifacts.** The registry contains immutable version folders, metadata, a SHA-256 integrity check and an atomic current pointer. Joblib is never accepted through an upload route. Image deployment pins the available registry. Restart services together to activate a new model. MLflow is optional, not an extra always-on cloud service.
6. **Same-origin UI and API.** Nginx proxies `/api/`, avoiding cross-origin token exposure and environment-specific frontend builds. Only the frontend has a public endpoint. Private-mode reads and all operator mutations require a bearer token; tokens stay in browser memory.
7. **Risk combines interpretable signals.** Base risk is 75 × supervised attack probability plus up to 25 from an extreme anomaly percentile. A rolling source flow count in the preceding 60 seconds adds up to 15 ranking points, capped at 100. Historical counts exclude future observations. Temporal activity changes ranking; it does not independently declare an attack. Cross-worker temporal counts reflect committed observations, so concurrently processed batches are eventually consistent.

## Failure and scaling behavior

- Replay admission is serialized on a singleton database row: at most three queued/running jobs and five seconds between requests. Nginx adds per-client request and replay rate limits. Batches and HTTP bodies have explicit limits.
- The worker heartbeat is persisted and checked by Docker. `/api/health` reports database/model readiness separately from worker freshness. Redis is a best-effort dependency for wakeups.
- API request logs contain request IDs, method, path, status and elapsed time. Secrets and request bodies are not logged. Raw exceptions stay in service logs; user-facing job errors are generic.
- Horizontal API scaling is possible with PostgreSQL; sensor ingestion and model-serving capacity should be load-tested before adding workers. SQLite mode and the small-data demo are intentionally simpler.
- `create_all` bootstraps the initial schema. There is no automated schema-upgrade migration framework yet; future schema changes require a reviewed migration and database backup. Do not call this an enterprise managed database product.
- There is no automatic model promotion, online retraining, packet capture, traffic blocking or active probing. Operators review alerts; the platform is passive analytics.


## Hosted preview

The compact Docker target includes the frontend build. With COMPACT_DEMO enabled, FastAPI serves the static bundle and starts one worker thread sharing the active detector. PostgreSQL persists jobs, progress, inference results and worker heartbeat. No Redis instance is provisioned. The app returns HTTP 503 while the heartbeat is stale. Only synthetic replay is writable in this configuration. Private deployments continue to use the full Compose topology.

New jobs persist the active model version in their payload. A worker that has since switched versions loads the pinned artifact, and investigations use that same version. Keep previous registry directories when deploying changes. A missing artifact causes a failure instead of silent substitution.
