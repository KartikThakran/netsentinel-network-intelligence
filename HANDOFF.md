# NetSentinel recovery

Starting point [dedb455](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/dedb455). Pulled main with fast-forward only. Existing models, local datasets and PostgreSQL volumes preserved.

[CI 53181080950](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53181080950) missed the replay confirmation directly after the smoke test. Browser verification now waits for the admission window and matches the returned job ID to 500 committed events. The rate limit remains active.

Local recovery checks passed for Ruff, formatting, 22 Python tests, frontend build, five-service Compose startup and HTTP smoke. Synthetic model versions are unchanged. No complete licensed 2017 training set is present. The 2018 prefix is ingestion evidence only.

Remaining work includes private-mode isolation, live worker restart evidence, screenshots, main CI and remote verification. Railway rejected a new project on the trial plan. Render requires sign-in. No paid changes. Resume with git status, gh run list --workflow ci.yml and docker compose ps. Run npm --prefix frontend run test:e2e against the running Compose stack.
