"""Singleton periodic tasks (only one replica runs them, via advisory lock)."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.budget import release_expired
from tower.core.config import Settings
from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.errors import capture
from tower.core.events import audit
from tower.core.jobs import queue as q
from tower.core.logging import get_logger

log = get_logger(__name__)

_TRY_LOCK = text("SELECT pg_try_advisory_xact_lock(hashtext(:name))")
_PURGE_RESOLVED_ERRORS = text(
    "DELETE FROM error_reports WHERE resolved_at < now() - make_interval(days => :days)"
)
# Raw SQL: the maintenance must not load the ORM models into every hangar replica.
_PURGE_QUOTA_COUNTERS = text("DELETE FROM quota_counters WHERE day < current_date - 7")
_PURGE_AUTH = (
    text("DELETE FROM auth_challenges WHERE expires_at < now() - interval '1 day'"),
    text(
        "DELETE FROM auth_sessions"
        " WHERE coalesce(refresh_expires_at, expires_at) < now() - interval '7 days'"
    ),
)
_PURGE_EVENTS = text(
    """
    DELETE FROM events WHERE id IN (
        SELECT id FROM events WHERE created_at < now() - make_interval(days => :days)
        LIMIT 5000
    )
    """
)


async def run_singleton(
    db: Database, name: str, fn: Callable[[AsyncSession], Awaitable[int]]
) -> int | None:
    """Run ``fn`` unless another replica is doing it. None if the lock is taken."""
    async with db.transaction() as session:
        if not (await session.execute(_TRY_LOCK, {"name": name})).scalar_one():
            return None
        return await fn(session)


async def run_maintenance(
    db: Database,
    settings: Settings,
    stop: asyncio.Event,
    extra: Sequence[tuple[str, float, Callable[[AsyncSession], Awaitable[int]]]] = (),
) -> None:
    """Core tasks plus ``extra`` ones (periodic tasks of the enabled services)."""

    async def reap(session: AsyncSession) -> int:
        count = await q.reap(session)
        if count:
            capture(ec.JOB_LEASE_EXPIRED, message=f"{count} job(s) recovered", jobs=count)
        return count

    async def release(session: AsyncSession) -> int:
        count = await release_expired(session, datetime.now(UTC))
        if count:
            capture(
                ec.MNT_RESERVATIONS_RELEASED,
                message=f"{count} reservation(s) released",
                reservations=count,
            )
        return count

    async def purge(session: AsyncSession) -> int:
        jobs = await q.purge(session, older_than_days=settings.job_retention_days)
        events = await session.execute(_PURGE_EVENTS, {"days": settings.event_retention_days})
        errors = await session.execute(
            _PURGE_RESOLVED_ERRORS, {"days": settings.error_retention_days}
        )
        purged = [await session.execute(sql) for sql in (_PURGE_QUOTA_COUNTERS, *_PURGE_AUTH)]
        rows: list[int] = [r.rowcount for r in (events, errors, *purged)]  # type: ignore[attr-defined]
        return jobs + sum(rows)

    async def audit_partitions(session: AsyncSession) -> int:
        today = datetime.now(UTC).date()
        try:
            await audit.ensure_partitions(session, today)
            return await audit.drop_expired_partitions(
                session, today, settings.audit_retention_months
            )
        except Exception as exc:
            capture(ec.ACC_AUDIT_PARTITION_FAILED, exc)
            return 0

    schedule: list[tuple[str, float, Callable[[AsyncSession], Awaitable[int]]]] = [
        ("tower:jobs:reap", 30.0, reap),
        ("tower:budget:release", 60.0, release),
        ("tower:retention:purge", 3600.0, purge),
        ("tower:audit:partitions", 6 * 3600.0, audit_partitions),
        *extra,
    ]
    # Every task runs once at startup: the monotonic clock starts at boot, so a 0.0
    # origin silently delayed daily tasks on a machine up for less than a day (and a
    # replica redeployed more often than daily never ran them). Tasks are singletons and
    # their jobs are deduplicated, so a run at each start is harmless.
    last_run = dict.fromkeys((name for name, _, _ in schedule), float("-inf"))
    while not stop.is_set():
        now = time.monotonic()
        for name, every, fn in schedule:
            if now - last_run[name] < every:
                continue
            last_run[name] = now
            try:
                count = await run_singleton(db, name, fn)
                if count:
                    log.info("maintenance.done", task=name, rows=count)
            except Exception as exc:
                capture(ec.MNT_TASK_FAILED, exc, task=name)
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(10):
                await stop.wait()
