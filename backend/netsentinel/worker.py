import logging
import uuid
from datetime import timedelta, datetime
from bisect import bisect_left, bisect_right
from collections import defaultdict, deque
from sqlalchemy import select, func, text
from .db import init_db, session, Job, Event, Heartbeat, now
from .config import settings
from .demo import flows
from .ml import Detector
from .schema import Flow

log = logging.getLogger("netsentinel.worker")


def wake(job_id):
    if settings.redis_url:
        try:
            import redis

            redis.Redis.from_url(settings.redis_url, socket_timeout=2).xadd(
                "netsentinel:jobs", {"job_id": job_id}, maxlen=1000, approximate=True
            )
        except Exception:
            log.warning("Redis unavailable; durable database polling remains active")


def claim():
    with session() as s, s.begin():
        stale = now() - timedelta(minutes=5)
        # PostgreSQL row locks permit multiple workers; SQLite mode is intentionally single-worker.
        job = s.scalar(
            select(Job)
            .where((Job.status == "queued") | ((Job.status == "running") & (Job.updated_at < stale)))
            .order_by(Job.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not job:
            return None
        if job.attempts >= 3:
            job.status = "failed"
            job.error = "Retry limit reached"
            return None
        job.status = "running"
        job.attempts += 1
        job.updated_at = now()
        return job.id


def process(job_id, detector):
    with session() as s:
        job = s.get(Job, job_id)
        payload = job.payload
        kind = job.kind
        progress = job.progress
        attempt = job.attempts
    rows = (
        list(
            flows(
                payload.get("count", 500),
                payload.get("seed", 42),
                datetime.fromisoformat(payload["start"]),
            )
        )
        if kind == "demo"
        else payload["flows"]
    )
    # Count only observations at or before the event being scored, within its preceding minute.
    history = defaultdict(deque)
    historical = defaultdict(list)
    if rows:
        earliest = (
            datetime.fromisoformat(rows[progress if progress < len(rows) else 0]["timestamp"]) - timedelta(seconds=60)
        ).isoformat()
        with session() as s:
            for ip, stamp in s.execute(
                select(Event.src_ip, Event.timestamp).where(Event.timestamp >= earliest).order_by(Event.timestamp)
            ):
                historical[ip].append(datetime.fromisoformat(stamp).timestamp())
    try:
        version = payload.get("model_version")
        if version and detector.metadata["version"] != version:
            detector = Detector(settings.model_dir, version)
        for offset in range(progress, len(rows), 100):
            batch = [Flow.model_validate(r).record() for r in rows[offset : offset + 100]]
            predictions = detector.predict(batch)
            with session() as s, s.begin():
                # A killed client can leave a partially transmitted INSERT holding
                # the job lock. Bound the entire transaction on PostgreSQL 17+.
                dialect = s.connection().dialect
                if dialect.name == "postgresql" and dialect.server_version_info >= (17,):
                    s.execute(text("SET LOCAL transaction_timeout = '45s'"))
                job = s.get(Job, job_id, with_for_update=True)
                if job.attempts != attempt or job.status != "running":
                    return
                for j, (row, pred) in enumerate(zip(batch, predictions)):
                    ts = datetime.fromisoformat(row["timestamp"]).timestamp()
                    queue = history[row["src_ip"]]
                    while queue and queue[0] < ts - 60:
                        queue.popleft()
                    prior = historical[row["src_ip"]]
                    burst = sum(t <= ts for t in queue) + bisect_right(prior, ts) - bisect_left(prior, ts - 60)
                    queue.append(ts)
                    pred["temporal_count_60s"] = burst
                    pred["temporal_risk_adjustment"] = min(15, burst * 0.5)
                    pred["risk"] = min(100, round(pred["risk"] + pred["temporal_risk_adjustment"], 1))
                    pred["severity"] = (
                        "critical"
                        if pred["risk"] >= 85
                        else "high"
                        if pred["risk"] >= 65
                        else "medium"
                        if pred["risk"] >= 35
                        else "low"
                    )
                    s.add(
                        Event(
                            id=str(uuid.uuid4()),
                            job_id=job_id,
                            ordinal=offset + j,
                            timestamp=row["timestamp"],
                            src_ip=row["src_ip"],
                            dst_ip=row["dst_ip"],
                            category=pred["category"],
                            severity=pred["severity"],
                            risk=pred["risk"],
                            source="Synthetic demo" if kind == "demo" else "Uploaded sensor data",
                            flow=row,
                            prediction=pred,
                            status="open" if pred["flagged"] else "observed",
                        )
                    )
                job = s.get(Job, job_id)
                job.progress = offset + len(batch)
                job.total = len(rows)
                job.updated_at = now()
                s.merge(Heartbeat(id="worker", updated_at=now()))
        with session() as s, s.begin():
            job = s.get(Job, job_id, with_for_update=True)
            if job.attempts != attempt:
                return
            job.status = "completed"
            job.updated_at = now()
            job.payload = {"completed": True, "model_version": detector.metadata["version"]}
            # Bounded demo retention, preserve audit trail separately.
            excess = s.scalar(select(func.count()).select_from(Event)) - settings.max_events
            if excess > 0:
                ids = select(Event.id).order_by(Event.timestamp).limit(excess)
                from sqlalchemy import delete

                s.execute(delete(Event).where(Event.id.in_(ids)))
            from sqlalchemy import delete

            old_jobs = (
                select(Job.id)
                .where(Job.status.in_(["completed", "failed"]))
                .order_by(Job.created_at.desc())
                .offset(1000)
            )
            s.execute(delete(Job).where(Job.id.in_(old_jobs), ~Job.id.in_(select(Event.job_id))))
    except Exception:
        log.exception("Job failed", extra={"job_id": job_id})
        with session() as s, s.begin():
            job = s.get(Job, job_id, with_for_update=True)
            if job.attempts == attempt:
                job.status = "failed"
                job.error = "Processing failed; see private worker logs"
                job.updated_at = now()
        raise


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    init_db()
    detector = Detector(settings.model_dir)
    from threading import Event as StopEvent

    run_loop(detector, StopEvent())


def run_loop(detector, stop):
    from sqlalchemy.exc import OperationalError

    last = "0-0"
    while not stop.is_set():
        try:
            with session() as s, s.begin():
                s.merge(Heartbeat(id="worker", updated_at=now()))
            job_id = claim()
        except OperationalError:
            log.warning("Database unavailable, retrying worker poll")
            stop.wait(3)
            continue
        if job_id:
            try:
                process(job_id, detector)
            except Exception:
                pass
        elif settings.redis_url:
            try:
                import redis

                events = redis.Redis.from_url(settings.redis_url, socket_timeout=6).xread(
                    {"netsentinel:jobs": last}, count=10, block=3000
                )
                if events:
                    last = events[-1][1][-1][0]
            except Exception:
                stop.wait(3)
        else:
            stop.wait(2)


if __name__ == "__main__":
    main()
