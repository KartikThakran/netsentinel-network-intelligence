"""Exercise the deployed stack over HTTP, including its separate worker."""

import os
import time
import httpx

base = os.getenv("BASE_URL", "http://127.0.0.1:8080")
with httpx.Client(base_url=base, timeout=15) as c:
    assert c.get("/").status_code == 200
    health = c.get("/api/health")
    health.raise_for_status()
    assert health.json()["worker"] == "online"
    job = c.post("/api/demo/replay", json={"count": 200})
    job.raise_for_status()
    job_id = job.json()["id"]
    for _ in range(30):
        jobs = c.get("/api/jobs").json()
        current = next(j for j in jobs if j["id"] == job_id)
        if current["status"] == "completed":
            break
        assert current["status"] != "failed", current
        time.sleep(1)
    else:
        raise AssertionError("Worker did not complete in 30 seconds")
    assert current["progress"] == 200
    rows = c.get("/api/events?alerts=true").json()["items"]
    assert rows
    detail = c.get("/api/events/" + rows[0]["id"]).json()
    assert len(detail["explanation"]) == 6
    assert c.get("/api/models").json()[0]["provenance"] == "synthetic-demo"
    assert c.get("/api/drift").json()["rows"] >= 200
    overview = c.get("/api/overview")
    overview.raise_for_status()
    assert overview.json()["total"] >= 200 and overview.json()["timeline"]
    assert len(c.get("/api/datasets").json()) == 3
    assert c.post("/api/predict", json=[]).status_code == 401
    print("PASS: frontend, API, PostgreSQL persistence, separate worker, inference, SHAP, drift, access controls")
