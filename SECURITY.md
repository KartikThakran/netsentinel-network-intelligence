# Security boundaries

NetSentinel is passive traffic analytics. It does not scan targets, exploit services, capture packets automatically, modify firewalls, or execute uploaded content.

## Deployment controls

- The default demonstration is synthetic and public-readable. Sensor ingestion is rejected in demo mode, and the API refuses to start publicly over a sensor database. Use `DEMO_MODE=false`, a random `API_KEY` of at least 32 characters, private networking and TLS for real sensor data. The UI token is retained only in tab memory, not localStorage or build variables.
- All mutations except the bounded synthetic replay require a bearer token. Private mode requires the token for reads too and disables replay. There are no multi-user roles or individual user audit identities; audits record state transitions under a shared operator credential.
- Full Compose publishes only localhost:8080. Compact Compose publishes only localhost:18082. PostgreSQL, Redis, API and worker have no host-published ports. Railway should expose only the frontend, over HTTPS. Replace the development database password before initializing a non-demo deployment.
- HTTP body limits, bounded uploads/batches, a global durable queue limit, database admission locking and Nginx rate limits constrain abuse. These do not replace upstream DDoS protection or organization-specific quotas.
- Database access uses SQLAlchemy parameters; user strings never become SQL fragments. Dataset and adapter selectors are allowlisted. User filenames are not used as filesystem paths by the upload API. Dataset CLI paths are trusted local operator input.
- Only CSV/JSON/Parquet/Zeek records are parsed. No uploaded pickle, model executable, shell command or URL is accepted. Trusted local joblib model files can execute Python on loading: artifact hashes detect accidental corruption, **not** a malicious registry author. Use signed images and a controlled model release process in a production environment.
- Nginx sets CSP, framing protection, MIME-sniffing protection and a referrer policy. React escapes displayed text. Same-origin proxying avoids permissive CORS. Public demo mode intentionally permits unauthenticated reads of its synthetic data.
- Secrets and raw request payloads are excluded from structured request logs. Database volumes contain flow addresses and should be backed up, encrypted and access-controlled by the operator. Configure retention appropriate to organizational policy.

## Known limits

This is a tested portfolio platform, not a certified intrusion-prevention appliance. It lacks enterprise SSO/RBAC, tenant isolation, managed key rotation, schema migration automation, signed-model verification, high availability, a backup scheduler, immutable off-host audit storage and an independent penetration test. Initial SQL schema creation is automated; schema upgrades require a reviewed migration. Detection false positives/negatives are expected and require analyst review. Feature PSI is a distribution-shift heuristic, not validated concept-drift detection.

Report security issues privately to the repository owner using GitHub's private vulnerability reporting when enabled. Do not include credentials or sensitive captures in public issues. For external datasets, observe their licenses and your authorization to process the traffic.
