# Contributing

Use Python 3.12, Node 22+, Git and Docker Compose. Keep code, dependency locks, tests and documentation aligned. Preserve existing Git history and avoid committing `.env`, captures, downloaded datasets or personal network addresses.

1. Create a focused branch and describe the user-visible behavior changed.
2. Install `requirements.lock`, then `pip install --no-deps -e .`; run `npm ci` in `frontend`.
3. Add a regression test for behavioral or security changes. Use synthetic fixtures and temporary storage, never a live capture in CI.
4. Run `ruff format backend tests scripts`, `ruff check backend tests scripts`, `pytest -q`, and `npm run build`.
5. For API/worker/schema/dashboard changes, run the Compose stack, `python scripts/smoke.py`, and `npm run test:e2e`.
6. Include actual validation results and any unresolved limitations in the pull request.

Dataset changes must document original provenance, schema mapping, license, timestamp convention and split consequences. Never tune on the independent dataset. Preserve model provenance and metric definitions. If altering model artifacts, regenerate their metadata and checksums with the CLI; do not edit reported numbers manually.

Use the frontend's navy/slate palette, restrained blue controls, warm alert accents and sentence-case language. Every new dashboard action should call a functioning backend route and handle loading, empty and error states. Format TypeScript and CSS with `npx prettier --write`.
