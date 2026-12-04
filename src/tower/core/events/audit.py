"""Action log (``audit_log``), written in the transaction of the action.

The common mechanism: ``outbox.publish`` calls ``record`` for every event, so each use
case that publishes its event (architecture rule 2) is logged without per-use-case code.
Denied attempts are logged by gate in a transaction of their own (``record_denied``).

Critical entries (``CRITICAL_ACTIONS``) are hash-chained: ``hash = sha256(prev_hash ||
canonical entry)``, serialised by a transaction advisory lock, so that an edit made
directly in the database shows up in ``verify_chain``.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from typing import Any

import orjson
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

CRITICAL_ACTIONS = frozenset(
    {
        "role.created",
        "role.updated",
        "role.deleted",
        "account.roles_changed",
        "account.permissions_changed",
        "account.created",
        "account.status_changed",
        "role.quotas_updated",
        "auth.secure_session_opened",
        "auth.factor_added",
        "auth.factor_removed",
        "auth.recovery_codes_regenerated",
        "auth.identity_linked",
        "auth.identity_unlinked",
        "secure.read",
        "ops.command_created",
        "ops.command_signed",
        "ops.command_finished",
        "ops.key_trusted",
        "ops.key_untrusted",
    }
)
"""Actions of critical permissions, second factors, secure sessions and remote
execution: hash-chained."""

ALERT_TOPICS = (CRITICAL_ACTIONS - {"account.created", "secure.read"}) | {"auth.factor_failed"}
"""Events notified to the owners (and the person) on Discord by intercom."""

PIPELINE_TOPICS = frozenset({"content.ingested", "content.verified", "claim.extracted"})
"""High-volume pipeline events: logged only when a person triggered them (the mass flow
would otherwise double every ingestion write)."""

_CHAIN_LOCK = 0x41554454  # "AUDT"
_INSERT = text(
    """
    INSERT INTO audit_log (id, created_at, actor, account_id, channel, action, outcome,
                           target_type, target_id, data, reason, request_id, critical,
                           prev_hash, hash)
    VALUES (:id, :created_at, :actor, :account_id, :channel, :action, :outcome,
            :target_type, :target_id, CAST(:data AS jsonb), :reason, :request_id,
            :critical, :prev_hash, :hash)
    """
)


@dataclass(frozen=True, slots=True)
class ParsedActor:
    label: str
    account_id: int | None
    channel: str | None


def parse_actor(label: str | None) -> ParsedActor:
    """``account:12@intercom`` -> account 12 via intercom; ``None`` -> ``system``."""
    label = label or "system"
    base, _, channel = label.partition("@")
    kind, _, ident = base.partition(":")
    account_id = int(ident) if kind == "account" and ident.isdigit() else None
    return ParsedActor(label, account_id, channel or None)


def _canonical(entry: dict[str, Any]) -> bytes:
    return orjson.dumps(entry, option=orjson.OPT_SORT_KEYS)


def _digest(prev: bytes | None, entry: dict[str, Any]) -> bytes:
    return hashlib.sha256((prev or b"") + _canonical(entry)).digest()


async def record(
    session: AsyncSession,
    action: str,
    *,
    actor: str | None,
    target_type: str | None = None,
    target_id: str | None = None,
    data: dict[str, Any] | None = None,
    outcome: str = "done",
    reason: str | None = None,
) -> None:
    """Append an entry to the current transaction (never a secret in ``data``)."""
    parsed = parse_actor(actor)
    if action in PIPELINE_TOPICS and parsed.account_id is None:
        return
    payload = data or {}
    reason = reason or (str(payload["reason"])[:500] if payload.get("reason") else None)
    critical = action in CRITICAL_ACTIONS
    row = await session.execute(text("SELECT nextval('audit_log_id_seq'), now()"))
    entry_id, created_at = row.one()
    entry: dict[str, Any] = {
        "id": int(entry_id),
        "created_at": created_at,
        "actor": parsed.label,
        "account_id": parsed.account_id,
        "channel": parsed.channel,
        "action": action,
        "outcome": outcome,
        "target_type": target_type,
        "target_id": target_id,
        "data": payload,
        "reason": reason,
    }
    prev_hash = digest = None
    if critical:
        await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _CHAIN_LOCK})
        prev_hash = await session.scalar(
            text("SELECT hash FROM audit_log WHERE critical ORDER BY id DESC LIMIT 1")
        )
        digest = _digest(prev_hash, entry)
    request_id = structlog.contextvars.get_contextvars().get("request_id")
    await session.execute(
        _INSERT,
        {
            **entry,
            "data": orjson.dumps(payload).decode(),
            "request_id": str(request_id) if request_id else None,
            "critical": critical,
            "prev_hash": prev_hash,
            "hash": digest,
        },
    )


async def verify_chain(session: AsyncSession) -> int | None:
    """Id of the first critical entry whose hash does not match, else ``None``."""
    rows = await session.execute(
        text(
            """
            SELECT id, created_at, actor, account_id, channel, action, outcome,
                   target_type, target_id, data, reason, prev_hash, hash
            FROM audit_log WHERE critical ORDER BY id
            """
        )
    )
    prev: bytes | None = None
    for r in rows.mappings():
        entry = {k: r[k] for k in r if k not in ("prev_hash", "hash")}
        if r["prev_hash"] != prev or r["hash"] != _digest(prev, entry):
            return int(r["id"])
        prev = r["hash"]
    return None


async def ensure_partitions(session: AsyncSession, today: date) -> int:
    """Create this month's and next month's partitions (idempotent)."""
    nxt = date(today.year + today.month // 12, today.month % 12 + 1, 1)
    for month in (today, nxt):
        await session.execute(text("SELECT audit_log_create_partition(:m)"), {"m": month})
    return 0


async def drop_expired_partitions(session: AsyncSession, today: date, months: int) -> int:
    """Retention: drop monthly partitions entirely older than ``months`` months."""
    total = today.year * 12 + today.month - 1 - months
    cutoff = f"audit_log_y{total // 12:04d}m{total % 12 + 1:02d}"
    names = (
        await session.scalars(
            text(
                """
                SELECT c.relname FROM pg_inherits i
                JOIN pg_class c ON c.oid = i.inhrelid
                JOIN pg_class p ON p.oid = i.inhparent
                WHERE p.relname = 'audit_log' AND c.relname ~ '^audit_log_y[0-9]{4}m[0-9]{2}$'
                """
            )
        )
    ).all()
    dropped = 0
    for name in sorted(names):
        if name < cutoff:
            await session.execute(text(f'DROP TABLE "{name}"'))
            dropped += 1
    return dropped
