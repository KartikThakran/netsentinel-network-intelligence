# Validation evidence

Recovery run on 2 January 2027. The bundled registry still contains the original two synthetic models. No downloaded dataset was added to Git or used to retrain them.

| Check | Observed result |
| --- | --- |
| Python 3.12 | 26 tests passed, one Starlette TestClient deprecation warning |
| Ruff | Lint and formatting passed |
| GitHub Actions | [CI at 3e7f11f](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53251537650) and [container publishing](https://github.com/KartikThakran/netsentinel-network-intelligence/actions/runs/53251992962) passed |
| Docker Desktop | Five services healthy. The compact PostgreSQL and web pair also passed HTTP smoke and desktop/mobile Playwright |
| Browser | Verified replay confirmation and matching job progress, IP/severity filters, pagination, investigation, six SHAP contributions, alert list, model metrics, drift and mobile navigation |
| Operator | Isolated private Compose on port 18081 passed login, 80-flow JSONL upload, job completion, acknowledge, resolve and logout |
| Crash test | SIGKILL after 100 of 240 sensor fixture rows committed. Terminated a lingering test PostgreSQL connection and advanced the job timestamp by six minutes to simulate lease expiry. Attempt two ended with 240 rows and 240 distinct ordinals. Counts survived PostgreSQL restart |
| Public HTTPS | The temporary tunnel passed HTTP smoke and both browser tests. It depends on a running Mac |
| Dependency | GitHub marked [PyArrow alert 1](https://github.com/KartikThakran/netsentinel-network-intelligence/security/dependabot/1) fixed after the upgrade to 27.0.0 |

The crash test used a disposable database and a test trigger delaying ordinal 100. The production lease remains five minutes. Database connections now set statement, lock and idle transaction timeouts. The automated recovery test in tests/test_api.py independently simulates an interrupted batch.

## Research evidence

[2018 source](../artifacts/cicids2018-source.json) and [ingestion](../artifacts/cicids2018-ingestion.json) describe a non-random 36,280-row prefix with 7,523 accepted rows. [Inference](../artifacts/benchmark.json) and [ingestion](../artifacts/ingestion-benchmark.json) are historical synthetic throughput measurements. Synthetic holdout metrics are in each version's metadata.json. Independent CIC performance is unknown. The test suite uses temporary synthetic fixtures to validate the evaluation command. PSI flags feature shift only.

Run the commands in the [README](../README.md#verification) to reproduce the automated checks. The private browser check expects an isolated, empty private stack at 127.0.0.1:18081 and an API_KEY in the process environment. Run node frontend/operator-check.mjs /path/to/synthetic.jsonl with a batch containing flagged fixtures. Never point this test at operational data.

## Public deployment and final crash regression

On 2 January 2027 Render deployed [b281ee9](https://github.com/KartikThakran/netsentinel-network-intelligence/commit/b281ee9) to [the public dashboard](https://netsentinel-dashboard-s9oh.onrender.com). The smoke test completed a 200-flow job. Remote Chromium completed its own 500-flow job and passed both tests in 20.1 seconds, including model selection. The public jobs API returned both completed records. The PostgreSQL allowlist remained empty, so direct external SQL was unavailable.

The initial crash drill revealed that a disconnected PostgreSQL client could retain a lock while an INSERT was partially transmitted. The follow-up fix limits complete write transactions on PostgreSQL 17 and newer to 45 seconds. Repeating the same SIGKILL test produced a server-side transaction timeout and automatic lock release. No manual connection cleanup was needed on that run. We simulated lease expiry by advancing the job age in the isolated database, verified 240 distinct positions over two attempts and confirmed all 240 persisted across PostgreSQL restart.
