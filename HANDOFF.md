# NetSentinel recovery

Starting point [dedb455](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/dedb455). Pulled main with fast-forward only. Existing models, local datasets and PostgreSQL volumes preserved.

[CI 53181080950](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53181080950) missed the replay confirmation directly after the smoke test. Browser verification now waits for the admission window and matches the returned job ID to 500 committed events. The rate limit remains active.

Local recovery checks passed for Ruff, formatting, 22 Python tests, frontend build, five-service Compose startup and HTTP smoke. Synthetic model versions are unchanged. No complete licensed 2017 training set is present. The 2018 prefix is ingestion evidence only.

Remaining work includes private-mode isolation, live worker restart evidence, screenshots, main CI and remote verification. Railway rejected a new project on the trial plan. Render requires sign-in. No paid changes. Resume with git status, gh run list --workflow ci.yml and docker compose ps. Run npm --prefix frontend run test:e2e against the running Compose stack.

## Security and reliability pass

[fb78078](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/fb78078) passed both local browser workflows. CI 53251239833 passed Python and UI build then Docker Hub returned HTTP 502 for PostgreSQL. The workflow now retries registry downloads only. No test assertions were suppressed.

26 Python tests passed after upgrading PyArrow to 27.0.0, validating all four source formats through Parquet, refusing public sensor imports and startup over private data, pinning queued jobs to model versions and isolating draft credentials. Next verify the rebuilt private and public Docker stacks and monitor the new main run.

## Deployment checkpoint

[3e7f11f](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/3e7f11f) passed [main CI](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53251537650) and [GHCR publication](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53251992962). GitHub marks PyArrow fixed. See [validation](docs/VALIDATION.md) for local browser, private operator, PostgreSQL crash and HTTPS checks.

The owner confirmed Render My Workspace for free web and PostgreSQL only. The workspace was empty. Deploy render.yaml from this same repository, check plan and service state first, then verify the returned public origin using the commands in docs/DEPLOYMENT.md. Confirm the latest main run with gh run list --workflow ci.yml --branch main. The temporary tunnel must not be presented as permanent hosting.
