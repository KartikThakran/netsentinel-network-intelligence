import json
import logging
from pathlib import Path
import secrets
import time
import uuid
from functools import lru_cache
from contextlib import asynccontextmanager
from datetime import timedelta, timezone
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException, Header, Query, UploadFile, File
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func, text
from .config import settings
from .db import init_db, session, Event, Job, Audit, Heartbeat, now
from .ml import Detector
from .schema import Flow, normalize
from .worker import wake
from .middleware import BodyLimit

log = logging.getLogger("netsentinel.api")
detector = None


@lru_cache(maxsize=4)
def historical_detector(version):
    return Detector(settings.model_dir, version)


@asynccontextmanager
async def lifespan(app):
    global detector
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    init_db()
    detector = Detector(settings.model_dir)
    if settings.demo_mode:
        with session() as db:
            if db.scalar(select(Job.id).where(Job.kind != "demo").limit(1)) or db.scalar(
                select(Event.id).where(Event.source != "Synthetic demo").limit(1)
            ):
                raise RuntimeError("Private data detected. Use private mode or a separate demo database.")
    if not settings.demo_mode and (
        len(settings.api_key.strip()) < 32 or "local-development-only" in settings.database_url
    ):
        raise RuntimeError("Private mode requires a 32+ character API_KEY and non-default database credentials")
    if not settings.compact_demo:
        yield
        return
    from threading import Event as StopEvent, Thread
    from .worker import run_loop
    from .db import engine

    if (
        not settings.demo_mode
        or settings.api_key
        or engine.dialect.name != "postgresql"
        or detector.metadata["provenance"] != "synthetic-demo"
    ):
        raise RuntimeError("Compact preview requires PostgreSQL, synthetic models and guest-only mode")
    stop = StopEvent()
    worker = Thread(target=run_loop, args=(detector, stop), daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=10)


app = FastAPI(title="NetSentinel API", version="0.1.0", lifespan=lifespan)
app.add_middleware(BodyLimit)


@app.middleware("http")
async def request_log(request, call_next):
    request_id = str(uuid.uuid4())
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if settings.compact_demo:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:"
        )
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    log.info(
        json.dumps(
            {
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - start) * 1000, 2),
            }
        )
    )
    return response


def auth(authorization: str = Header(default="")):
    if not settings.api_key or not secrets.compare_digest(
        authorization.encode(), ("Bearer " + settings.api_key).encode()
    ):
        raise HTTPException(401, "Operator bearer token required")


def read_auth(authorization: str = Header(default="")):
    if not settings.demo_mode:
        auth(authorization)


@app.get("/api/health")
def health():
    try:
        with session() as s:
            s.execute(text("SELECT 1"))
            heartbeat = s.get(Heartbeat, "worker")
        age = (now() - heartbeat.updated_at.replace(tzinfo=timezone.utc)).total_seconds() if heartbeat else None
        if settings.compact_demo and (age is None or age >= 45):
            return JSONResponse({"status": "starting"}, status_code=503)
        return {
            "status": "ok",
            "database": "ok",
            "model": detector.metadata["version"],
            "worker": "online" if age is not None and age < 30 else "offline",
            "demo": settings.demo_mode,
        }
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)


@app.get("/api/overview", dependencies=[Depends(read_auth)])
def overview():
    with session() as s:
        total = s.scalar(select(func.count()).select_from(Event))
        alerts = s.scalar(select(func.count()).select_from(Event).where(Event.status == "open"))
        critical = s.scalar(
            select(func.count()).select_from(Event).where(Event.severity == "critical", Event.status == "open")
        )
        hosts = s.scalar(select(func.count(func.distinct(Event.src_ip))))
        distribution = [
            {"category": k, "count": v}
            for k, v in s.execute(select(Event.category, func.count()).group_by(Event.category))
        ]
        severity = [
            {"severity": k, "count": v}
            for k, v in s.execute(
                select(Event.severity, func.count()).where(Event.status != "observed").group_by(Event.severity)
            )
        ]
        minute = func.substr(Event.timestamp, 1, 16).label("minute")
        timeline = [
            {"time": t, "flows": c, "risk": round(float(r), 1)}
            for t, c, r in s.execute(
                select(minute, func.count(), func.avg(Event.risk)).group_by(minute).order_by(minute.desc()).limit(40)
            )
        ][::-1]
        recent = s.scalars(select(Event).order_by(Event.timestamp.desc()).limit(1000)).all()
        avg = sum(e.prediction["batch_ms_per_flow"] for e in recent) / len(recent) if recent else 0
    return dict(
        total=total,
        open_alerts=alerts,
        critical=critical,
        hosts=hosts,
        distribution=distribution,
        severity=severity,
        timeline=timeline,
        inference_ms=round(avg, 3),
        demo=settings.demo_mode,
        provenance=detector.metadata["provenance"],
    )


def event_json(e):
    return {
        k: getattr(e, k)
        for k in [
            "id",
            "timestamp",
            "src_ip",
            "dst_ip",
            "category",
            "severity",
            "risk",
            "status",
            "source",
            "flow",
            "prediction",
        ]
    }


@app.get("/api/events", dependencies=[Depends(read_auth)])
def events(
    q: str = Query("", max_length=100),
    category: str = "",
    severity: str = "",
    alerts: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    stmt = select(Event)
    if q:
        stmt = stmt.where(Event.src_ip.contains(q, autoescape=True) | Event.dst_ip.contains(q, autoescape=True))
    if category:
        stmt = stmt.where(Event.category == category)
    if severity:
        stmt = stmt.where(Event.severity == severity)
    if alerts:
        stmt = stmt.where(Event.status != "observed")
    with session() as s:
        total = s.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = s.scalars(stmt.order_by(Event.timestamp.desc(), Event.id).offset(offset).limit(limit)).all()
        return {"items": [event_json(e) for e in rows], "total": total}


@app.get("/api/events/{event_id}", dependencies=[Depends(read_auth)])
def detail(event_id: str):
    with session() as s:
        e = s.get(Event, event_id)
        if not e:
            raise HTTPException(404, "Flow not found")
        result = event_json(e)
        version = e.prediction["model_version"]
        pinned = detector if version == detector.metadata["version"] else historical_detector(version)
        result["explanation"] = pinned.predict([e.flow], explain=True)[0]["explanation"]
        result["explanation_model"] = pinned.metadata["version"]
        result["audit"] = [
            {"action": a.action, "at": a.created_at.isoformat()}
            for a in s.scalars(select(Audit).where(Audit.event_id == event_id))
        ]
        return result


class Status(BaseModel):
    status: Literal["acknowledged", "resolved", "open"]


@app.patch("/api/events/{event_id}", dependencies=[Depends(auth)])
def update_event(event_id: str, body: Status):
    with session() as s, s.begin():
        e = s.get(Event, event_id)
        if not e:
            raise HTTPException(404, "Flow not found")
        if e.status == "observed":
            raise HTTPException(409, "Benign observation is not an alert")
        e.status = body.status
        s.add(Audit(event_id=event_id, action=body.status))
    return {"status": body.status}


class DemoRequest(BaseModel):
    count: int = Field(default=500, ge=50, le=2000)


def enqueue(kind, payload, total):
    with session() as s, s.begin():
        # Lock the singleton row to serialize admission checks across API instances.
        s.execute(select(Heartbeat).where(Heartbeat.id == "admission").with_for_update()).first()
        active = s.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"])))
        if active >= 3:
            raise HTTPException(429, "Worker queue is full; try again later")
        latest = s.scalar(select(Job).order_by(Job.created_at.desc()).limit(1))
        if latest and (now() - latest.created_at.replace(tzinfo=timezone.utc)).total_seconds() < 5:
            raise HTTPException(429, "Please wait five seconds between replays")
        job_id = str(uuid.uuid4())
        s.add(
            Job(id=job_id, kind=kind, payload={**payload, "model_version": detector.metadata["version"]}, total=total)
        )
    wake(job_id)
    return {"id": job_id, "status": "queued"}


@app.post("/api/demo/replay", status_code=202)
def replay(body: DemoRequest):
    if not settings.demo_mode:
        raise HTTPException(403, "Demo replay disabled")
    return enqueue(
        "demo",
        {
            "count": body.count,
            "seed": int(time.time()) % 100000,
            "start": (now() - timedelta(seconds=body.count * 2)).isoformat(),
        },
        body.count,
    )


@app.post("/api/ingest", status_code=202, dependencies=[Depends(auth)])
def ingest_events(body: list[Flow]):
    if settings.demo_mode:
        raise HTTPException(403, "Sensor ingestion requires private mode")
    if not 1 <= len(body) <= 2000:
        raise HTTPException(422, "Provide 1–2000 flows per batch")
    rows = [r.record() for r in body]
    return enqueue("sensor", {"flows": sorted(rows, key=lambda x: x["timestamp"])}, len(rows))


@app.post("/api/upload", status_code=202, dependencies=[Depends(auth)])
async def upload(source: Literal["canonical", "zeek", "eve", "cic"] = Query("canonical"), file: UploadFile = File(...)):
    if settings.demo_mode:
        raise HTTPException(403, "Sensor uploads require private mode")
    content = await file.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Use the CLI for files larger than 5 MB")
    import csv
    import io

    try:
        decoded = content.decode("utf-8-sig")
        raw = (
            csv.DictReader(io.StringIO(decoded))
            if (file.filename or "").endswith(".csv")
            else (json.loads(line) for line in decoded.splitlines() if line.strip())
        )
        rows = []
        for row in raw:
            if len(rows) >= 2000:
                raise HTTPException(413, "Use the CLI for files over 2000 flows")
            rows.append(normalize(row, source))
        if not rows:
            raise ValueError("No flows")
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError, csv.Error) as e:
        raise HTTPException(422, "Invalid flow schema or encoding") from e
    return enqueue("sensor", {"flows": sorted(rows, key=lambda x: x["timestamp"])}, len(rows))


@app.post("/api/predict", dependencies=[Depends(auth)])
def predict(body: list[Flow]):
    if not 1 <= len(body) <= 1000:
        raise HTTPException(422, "Provide 1–1000 flows")
    return detector.predict([r.record() for r in body], explain=True)


@app.get("/api/jobs", dependencies=[Depends(read_auth)])
def jobs():
    with session() as s:
        return [
            {
                "id": j.id,
                "kind": j.kind,
                "status": j.status,
                "progress": j.progress,
                "total": j.total,
                "error": j.error,
                "created_at": j.created_at.replace(tzinfo=timezone.utc).isoformat(),
            }
            for j in s.scalars(select(Job).order_by(Job.created_at.desc()).limit(30))
        ]


@app.get("/api/models", dependencies=[Depends(read_auth)])
def models():
    entries = [json.loads(p.read_text()) for p in Path(settings.model_dir).glob("*/metadata.json")]
    return sorted(entries, key=lambda m: (m["version"] == detector.metadata["version"], m["version"]), reverse=True)


@app.get("/api/drift", dependencies=[Depends(read_auth)])
def drift():
    with session() as s:
        rows = [e.flow for e in s.scalars(select(Event).order_by(Event.timestamp.desc()).limit(1000))]
    return detector.drift(rows)


@app.get("/api/datasets", dependencies=[Depends(read_auth)])
def datasets():
    result = [
        {
            "name": "CICIDS2017",
            "role": "Training",
            "status": "Awaiting official download",
            "url": "https://www.unb.ca/cic/datasets/ids-2017.html",
        },
        {
            "name": "CSE-CIC-IDS2018",
            "role": "Independent evaluation",
            "status": "Not evaluated against a CIC-trained model",
            "url": "https://www.unb.ca/cic/datasets/ids-2018.html",
        },
        {"name": "Synthetic SOC traffic", "role": "Interactive demonstration", "status": "Available", "url": None},
    ]
    with session() as s:
        for item in result:
            item["flows"] = (
                s.scalar(select(func.count()).select_from(Event).where(Event.source == "Synthetic demo"))
                if item["name"].startswith("Synthetic")
                else None
            )
    return result


if settings.compact_demo:
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory="/app/public", html=True), name="dashboard")
