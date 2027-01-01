from datetime import timezone
from .db import session, Heartbeat, now

with session() as s:
    heartbeat = s.get(Heartbeat, "worker")
    if not heartbeat or (now() - heartbeat.updated_at.replace(tzinfo=timezone.utc)).total_seconds() > 45:
        raise SystemExit(1)
