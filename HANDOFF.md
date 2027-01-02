# NetSentinel recovery handoff

Updated 2 January 2027. Work only in [the existing repository](https://github.com/KartikThakran/netsentinel-network-intelligence), branch main. Run `git pull --ff-only origin main` after checking `git status -sb`. Preserve local data, models and database volumes.

## Deployment

[Public HTTPS preview](https://netsentinel-dashboard-s9oh.onrender.com) · [Health](https://netsentinel-dashboard-s9oh.onrender.com/api/health) · [Render Blueprint](https://dashboard.render.com/blueprint/exs-dcs8cp7lk1mc7381fo9g) · [Latest main CI](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/workflows/ci.yml?query=branch%3Amain)

The user approved only the free Render web service and free PostgreSQL in My Workspace. The service is netsentinel-dashboard-s9oh and the private database is netsentinel-preview-s9oh. The free database expires **1 February 2027 at 05:09 UTC**. After 15 idle minutes the web service can sleep. No paid changes were authorized. Railway rejected new project provisioning. Existing Railway projects were untouched. The temporary local tunnel was stopped after the independent Render checks passed.

## Milestones and evidence

| Revision | Result |
| --- | --- |
| [dedb455](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/dedb455) | Original state. CI 53181080950 missed the replay notification after the preceding smoke test |
| [fb78078](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/fb78078) | Preserved uncommitted UI and tests. Playwright waits for admission and verifies its exact job. CI 53251239833 hit Docker Hub HTTP 502 |
| [3e7f11f](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/3e7f11f) | PyArrow 27.0.0, public/private isolation, version pinning, registry retries. [Green CI](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53251537650) and [published images](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53251992962) |
| [b281ee9](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/b281ee9) | [Green main CI](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53252254253) and initial live Render deployment. Hosted smoke and desktop/mobile Playwright passed. PostgreSQL persisted both the 200 and 500 flow replays |
| Current transaction-timeout fix | 26 Python tests, Ruff, formatting and a repeat worker crash test passed. PostgreSQL released the interrupted transaction without operator intervention. See [validation evidence](docs/VALIDATION.md) |

The full local Compose deployment uses PostgreSQL, Redis, API, worker and Nginx. The compact preview uses one container with the same worker code and a separate PostgreSQL service. Private-mode browser checks passed login, upload, acknowledge, resolve and logout. The two original model versions remain synthetic. There is no complete licensed 2017 training dataset locally. Preserve the 2018 partial download. Do not publish a CIC model score until genuine training and independent evaluation are complete.

## Resume and verify

1. Check `git log -4 --oneline`, `gh run list --branch main --limit 6`, Render's current commit and the health URL before repeating work. Use the existing service for manual deploys. Never create duplicate resources.
2. Run `docker compose up --build -d --wait`, `.venv/bin/pytest -q`, `.venv/bin/ruff check backend tests scripts` and `.venv/bin/ruff format --check backend tests scripts`. Use `npm --prefix frontend run build` and `npm --prefix frontend run test:e2e`.
3. For hosted verification, set `BASE_URL=https://netsentinel-dashboard-s9oh.onrender.com` for both `.venv/bin/python scripts/smoke.py` and `npm --prefix frontend run test:e2e`. Warm the health endpoint first after sleep. Keep the database closed to external clients.
4. Before expiry decide whether to retire the preview or obtain approval for a replacement database. Follow [dataset instructions](docs/DATASETS.md) only once official timestamped files are available.
