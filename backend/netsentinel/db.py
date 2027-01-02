from datetime import datetime, timezone
from sqlalchemy import create_engine, String, Float, Integer, JSON, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, mapped_column, Session
from .config import settings


def now():
    return datetime.now(timezone.utc)


url = settings.database_url.replace("postgres://", "postgresql+psycopg://").replace(
    "postgresql://", "postgresql+psycopg://"
)
engine = create_engine(
    url,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False, "timeout": 30}
    if url.startswith("sqlite")
    else {
        "connect_timeout": 8,
        "options": "-c statement_timeout=30000 -c idle_in_transaction_session_timeout=30000 -c lock_timeout=10000",
    },
)


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"
    id = mapped_column(String, primary_key=True)
    kind = mapped_column(String)
    status = mapped_column(String, index=True, default="queued")
    payload = mapped_column(JSON)
    progress = mapped_column(Integer, default=0)
    total = mapped_column(Integer, default=0)
    attempts = mapped_column(Integer, default=0)
    error = mapped_column(Text, nullable=True)
    created_at = mapped_column(DateTime(timezone=True), default=now)
    updated_at = mapped_column(DateTime(timezone=True), default=now)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("job_id", "ordinal"),)
    id = mapped_column(String, primary_key=True)
    job_id = mapped_column(String, ForeignKey("jobs.id"))
    ordinal = mapped_column(Integer)
    timestamp = mapped_column(String, index=True)
    src_ip = mapped_column(String, index=True)
    dst_ip = mapped_column(String)
    category = mapped_column(String, index=True)
    severity = mapped_column(String, index=True)
    risk = mapped_column(Float, index=True)
    status = mapped_column(String, default="open")
    source = mapped_column(String)
    flow = mapped_column(JSON)
    prediction = mapped_column(JSON)


class Audit(Base):
    __tablename__ = "audit"
    id = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id = mapped_column(String)
    action = mapped_column(String)
    created_at = mapped_column(DateTime(timezone=True), default=now)


class Heartbeat(Base):
    __tablename__ = "heartbeat"
    id = mapped_column(String, primary_key=True)
    updated_at = mapped_column(DateTime(timezone=True), default=now)


def init_db():
    if url.startswith("sqlite"):
        from pathlib import Path

        Path("data").mkdir(exist_ok=True)
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    with engine.begin() as connection:
        connection.execute(insert(Heartbeat).values(id="admission", updated_at=now()).on_conflict_do_nothing())


def session():
    return Session(engine)
