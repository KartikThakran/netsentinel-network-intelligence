from datetime import timedelta
import pytest
from sqlalchemy import select, func
from netsentinel.db import session, Job, Event, now
from netsentinel.worker import claim, process
from netsentinel.ml import Detector
from netsentinel.demo import flows


def test_health_and_auth(client, token):
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/predict", json=list(flows(2))).status_code == 401
    assert client.post("/api/predict", headers=token, json=list(flows(2))).status_code == 200
    assert client.post("/api/demo/replay", json={"count": 2001}).status_code == 422
    assert client.patch("/api/events/does-not-exist", headers=token, json={"status": "resolved"}).status_code == 404


def test_complete_worker_and_investigation(client, token):
    response = client.post("/api/demo/replay", json={"count": 150})
    assert response.status_code == 202
    job_id = response.json()["id"]
    assert claim() == job_id
    detector = Detector("artifacts/models")
    process(job_id, detector)
    overview = client.get("/api/overview").json()
    assert overview["total"] == 150 and overview["open_alerts"] > 0
    alerts = client.get("/api/events?alerts=true").json()
    event = alerts["items"][0]
    explanation = client.get("/api/events/" + event["id"]).json()
    assert len(explanation["explanation"]) == 6
    assert client.patch("/api/events/" + event["id"], headers=token, json={"status": "resolved"}).status_code == 200
    detail = client.get("/api/events/" + event["id"]).json()
    assert detail["status"] == "resolved" and detail["audit"][0]["action"] == "resolved"
    filtered = client.get("/api/events", params={"q": event["src_ip"]}).json()
    assert all(event["src_ip"] in x["src_ip"] or event["src_ip"] in x["dst_ip"] for x in filtered["items"])
    assert client.get("/api/drift").json()["rows"] == 150
    assert client.get("/api/jobs").json()[0]["progress"] == 150


def test_stale_job_recovered_without_duplicate_events(client):
    job_id = client.post("/api/demo/replay", json={"count": 150}).json()["id"]
    assert claim() == job_id
    detector = Detector("artifacts/models")
    real_predict = detector.predict
    calls = 0

    def fail_once(rows, explain=False):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("simulated worker crash")
        return real_predict(rows, explain)

    detector.predict = fail_once
    with pytest.raises(RuntimeError):
        process(job_id, detector)
    with session() as s, s.begin():
        job = s.get(Job, job_id)
        assert job.progress == 100
        job.status = "running"
        job.updated_at = now() - timedelta(minutes=10)
    detector.predict = real_predict
    assert claim() == job_id
    process(job_id, detector)
    with session() as s:
        assert s.scalar(select(func.count()).select_from(Event)) == 150
        assert s.get(Job, job_id).status == "completed"


def test_upload_validation_and_queue_throttling(client, token, monkeypatch):
    from netsentinel.config import settings

    assert client.post("/api/ingest", headers=token, json=list(flows(1))).status_code == 403
    assert client.post("/api/upload", headers=token, files={"file": ("x.json", "{}")}).status_code == 403
    monkeypatch.setattr(settings, "demo_mode", False)
    assert (
        client.post("/api/upload", headers=token, files={"file": ("invalid.csv", "x,y\n1,2", "text/csv")}).status_code
        == 422
    )
    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.post("/api/demo/replay", json={"count": 50}).status_code == 202
    assert client.post("/api/demo/replay", json={"count": 50}).status_code == 429


def test_private_mode_guards_reads(client, monkeypatch, token):
    from netsentinel.config import settings

    monkeypatch.setattr(settings, "demo_mode", False)
    assert client.get("/api/events").status_code == 401
    assert client.get("/api/events", headers=token).status_code == 200
    assert client.post("/api/demo/replay", json={"count": 50}).status_code == 403


def test_body_limit_without_trusting_length(client, token):
    response = client.post("/api/ingest", headers=token, content=b"x" * (6 * 1024 * 1024 + 1))
    assert response.status_code == 413


def test_sensor_batch_and_upload_success(client, token, monkeypatch):
    from netsentinel.config import settings

    monkeypatch.setattr(settings, "demo_mode", False)
    import json

    rows = list(flows(20))
    uploaded = client.post(
        "/api/upload",
        headers=token,
        files={"file": ("flows.jsonl", "\n".join(json.dumps(r) for r in rows), "application/x-ndjson")},
    )
    assert uploaded.status_code == 202
    job_id = claim()
    process(job_id, Detector("artifacts/models"))
    events = client.get("/api/events", headers=token).json()["items"]
    assert events and all(e["source"] == "Uploaded sensor data" for e in events)


def test_malformed_uploads_do_not_enter_queue(client, token, monkeypatch):
    from netsentinel.config import settings

    monkeypatch.setattr(settings, "demo_mode", False)
    for source, content in [
        ("canonical", "null"),
        ("eve", '{"event_type":"flow","flow":{"start":1}}'),
        ("cic", '{"Timestamp":"2025-04-01T00:00:00Z"}'),
    ]:
        response = client.post("/api/upload?source=" + source, headers=token, files={"file": ("input.jsonl", content)})
        assert response.status_code == 422
    assert client.get("/api/jobs", headers=token).json() == []


def test_public_startup_refuses_sensor_database(client, token, monkeypatch):
    from netsentinel.config import settings
    from netsentinel.api import app
    from fastapi.testclient import TestClient

    with monkeypatch.context() as m:
        m.setattr(settings, "demo_mode", False)
        assert client.post("/api/ingest", headers=token, json=list(flows(2))).status_code == 202
    with pytest.raises(RuntimeError, match="Private data detected"), TestClient(app):
        pass


def test_job_keeps_enqueued_version(client):
    from pathlib import Path

    detector = Detector("artifacts/models")
    other = next(
        p.parent.name
        for p in Path("artifacts/models").glob("*/metadata.json")
        if p.parent.name != detector.metadata["version"]
    )
    job = client.post("/api/demo/replay", json={"count": 50}).json()["id"]
    assert claim() == job
    process(job, Detector("artifacts/models", other))
    row = client.get("/api/events").json()["items"][0]
    assert row["prediction"]["model_version"] == detector.metadata["version"]
    assert client.get("/api/events/" + row["id"]).json()["explanation_model"] == detector.metadata["version"]
