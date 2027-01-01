"""Tables. Postgres when deployed (survives restarts), SQLite on a laptop."""
from sqlalchemy import (JSON, Boolean, Column, Float, Integer, MetaData, String, Table, Text,
                        UniqueConstraint, create_engine, event)

from .config import settings

meta = MetaData()

runs = Table(
    "runs", meta,
    Column("uid", String, primary_key=True),      # our own id: a city can reuse R-1
    Column("run_id", String, index=True),
    Column("status", String),                     # JOINING, RUNNING, ENDED
    Column("starts_at", String), Column("ends_at", String),
    Column("seconds_per_minute", Float),
    Column("created", Float),
    Column("rules", JSON),                        # rule changes that belong to this run only
)

events = Table(
    "events", meta,
    Column("run_uid", String, primary_key=True),
    Column("n", Integer, primary_key=True),
    Column("kind", String), Column("payload", JSON),
    Column("received", Float), Column("done", Boolean, default=False),
)

cases = Table(
    "cases", meta,
    Column("id", String, primary_key=True),       # run uid + first message id
    Column("run_uid", String, index=True),
    Column("city_case_id", String),
    Column("kind", String),                       # THEFT, RELEASE, PRIVACY, ENQUIRY
    Column("status", String),                     # OPEN, CLOSED
    Column("outcome", String), Column("title", String),
    Column("customer", String), Column("bank", String),
    Column("banks", JSON), Column("urgent", Boolean), Column("unsure", JSON),
    Column("state", JSON),
    Column("opened", String), Column("closed", String), Column("created", Float),
)

steps = Table(
    "steps", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("case_id", String, index=True), Column("run_uid", String, index=True),
    Column("at", String), Column("real", Float),
    Column("kind", String), Column("title", Text), Column("detail", JSON),
    Column("bank", String),                       # the bank this step is about; None = the case itself
    Column("failed", Boolean, default=False),
)

llm_calls = Table(
    "llm_calls", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("case_id", String, index=True), Column("real", Float),
    Column("purpose", String), Column("model", String),
    Column("tokens_in", Integer), Column("tokens_out", Integer), Column("cost", Float),
    Column("ok", Boolean), Column("ms", Integer), Column("error", Text),
)

failures = Table(
    "failures", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("real", Float), Column("run_uid", String), Column("case_id", String),
    Column("source", String), Column("message", Text),
)

banks = Table(
    "banks", meta,
    Column("id", String, primary_key=True), Column("name", String),
    Column("status", String),                     # NONE, PENDING, APPROVED, SUSPENDED
)

users = Table(
    "users", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("email", String), Column("name", String), Column("password", String),
    Column("role", String), Column("bank", String),
    Column("status", String),                     # PENDING, APPROVED, REJECTED
    Column("created", Float),
    UniqueConstraint("email"),
)

notices = Table(
    "notices", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("bank", String, index=True), Column("text", Text),
    Column("author", String), Column("updated", Float),
)

corrections = Table(
    "corrections", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("case_id", String), Column("bank", String), Column("officer", String),
    Column("account", String), Column("decision", String),   # what the system did: FROZEN, NOT_FROZEN, ...
    Column("reason", Text), Column("features", JSON), Column("created", Float),
)

_options = {"connect_args": {"check_same_thread": False}} if settings.database_url.startswith("sqlite") \
    else {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 5}
engine = create_engine(settings.database_url, **_options)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _wal(connection, _record):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        connection.execute("PRAGMA busy_timeout=5000")


def create_tables() -> None:
    meta.create_all(engine)
