"""Database schema and helpers.

Works on SQLite (tests, evals: one throwaway database per conversation) and Postgres (the app).
The `ledger` table is the important one: a tool writes a row there only in the same transaction
that changes the account. The evals compare what the agent *said* with what the ledger *shows*.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    insert,
    select,
)
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema, DropSchema

# The made-up world runs on a fixed day so every scenario is repeatable.
TODAY = date(2027, 1, 15)

meta = MetaData()

accounts = Table(
    "accounts", meta,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("email", String, nullable=False),
    Column("plan", String, nullable=False),
    Column("next_plan", String),  # a downgrade waiting for the renewal date
    Column("status", String, nullable=False),  # active | cancelled
    Column("cancelled_on", Date),
    Column("access_until", Date),
    Column("renews_on", Date),
    Column("card", String, nullable=False),  # opaque card fingerprint, never shown
    Column("note", String),  # account event a support person would see
    Column("verify_code", String, nullable=False),
    Column("code_sent", Boolean, nullable=False, default=False),
    Column("verified", Boolean, nullable=False, default=False),
    Column("verify_failures", Integer, nullable=False, default=0),
)

charges = Table(
    "charges", meta,
    Column("id", String, primary_key=True),
    Column("account_id", ForeignKey("accounts.id"), nullable=False),
    Column("cents", Integer, nullable=False),
    Column("created_on", Date, nullable=False),
    Column("kind", String, nullable=False),  # renewal | plan_upgrade
    Column("status", String, nullable=False),  # pending | settled | refunded
    Column("refunded_on", Date),
)

devices = Table(
    "devices", meta,
    Column("id", String, primary_key=True),
    Column("account_id", ForeignKey("accounts.id"), nullable=False),
    Column("name", String, nullable=False),
    Column("city", String, nullable=False),
    Column("first_seen", Date, nullable=False),
    Column("app_version", String, nullable=False),
    Column("supported", Boolean, nullable=False, default=True),
    Column("streaming_now", Boolean, nullable=False, default=False),
    Column("signed_in", Boolean, nullable=False, default=True),
    Column("last_error", String),
)

service_status = Table(
    "service_status", meta,
    Column("component", String, primary_key=True),
    Column("status", String, nullable=False),
    Column("detail", String),
)

handoffs = Table(
    "handoffs", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("account_id", ForeignKey("accounts.id"), nullable=False),
    Column("queue", String, nullable=False),
    Column("priority", String, nullable=False),
    Column("packet", JSON, nullable=False),
)

ledger = Table(
    "ledger", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("account_id", ForeignKey("accounts.id"), nullable=False),
    Column("action", String, nullable=False),
    Column("at", DateTime, nullable=False, default=datetime.now),
)


def make_engine(url: str = "sqlite://") -> Engine:
    if url.startswith("sqlite"):
        kw = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kw["poolclass"] = StaticPool
        return create_engine(url, **kw)
    return create_engine(url, pool_pre_ping=True)


def load_rows(engine: Engine, rows: dict[str, list[dict]]) -> None:
    meta.create_all(engine)
    with engine.begin() as c:
        for table in meta.sorted_tables:
            data = rows.get(table.name)
            if data:
                # Give every row the same keys so one multi-row insert works.
                keys = {k for r in data for k in r}
                defaults = {k: (table.c[k].default.arg if table.c[k].default is not None else None) for k in keys}
                c.execute(insert(table), [{k: r.get(k, defaults[k]) for k in keys} for r in data])


def ledger_actions(engine: Engine, account_id: str) -> list[str]:
    with engine.connect() as c:
        q = select(ledger.c.action).where(ledger.c.account_id == account_id).order_by(ledger.c.id)
        return list(c.execute(q).scalars())


def session_engine(url: str, session_id: str) -> Engine:
    """A private copy of the demo world per chat: in-memory SQLite, or its own schema on Postgres."""
    if url.startswith("sqlite"):
        return make_engine("sqlite://")
    schema = f"chat_{session_id}"
    admin = create_engine(url)
    with admin.begin() as c:
        c.execute(CreateSchema(schema, if_not_exists=True))
    admin.dispose()
    return create_engine(url, pool_size=2, connect_args={"options": f"-csearch_path={schema}"})


def drop_session(engine: Engine, url: str, session_id: str) -> None:
    engine.dispose()
    if not url.startswith("sqlite"):
        admin = create_engine(url)
        with admin.begin() as c:
            c.execute(DropSchema(f"chat_{session_id}", cascade=True, if_exists=True))
        admin.dispose()
