"""Verification and execution of remote commands (docs/ops.md).

Trust comes only from what gate cannot forge: the executor's own secret (key MACs), the
security-key signatures over the exact command, the executor's clock (expiry) and its
memory of nonces already used."""

from __future__ import annotations

import asyncio
import collections
import hmac
import os
import secrets
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.auth import passkeys
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import DomainError
from tower.core.domain.security import Permission
from tower.core.errors import capture
from tower.core.events.outbox import publish
from tower.core.jobs.queue import PermanentError
from tower.core.models.auth import Account
from tower.core.models.login import (
    OpsCommand,
    OpsKind,
    OpsStage,
    OpsStatus,
    WebAuthnCredential,
)
from tower.core.services.base import JobContext
from tower.core.usecases import accounts
from tower.core.usecases.ops import challenge_of, ops_mac

MAX_ROWS = 200
MAX_CELL = 500
MAX_OUTPUT = 20_000
_USED_NONCES: collections.OrderedDict[bytes, float] = collections.OrderedDict()
_NONCE_MEMORY = 4096


class Rejected(Exception):
    """A signature, freshness or permission check failed."""


def _remember_nonce(nonce: bytes, stage: str, ttl: float) -> None:
    """In-memory replay barrier (single dedicated replica): a database row rewritten by a
    compromised gate cannot make the executor run the same signed stage twice."""
    key = nonce + stage.encode()
    now = time.monotonic()
    while _USED_NONCES and next(iter(_USED_NONCES.values())) < now:
        _USED_NONCES.popitem(last=False)
    if key in _USED_NONCES:
        raise Rejected("nonce already used")
    _USED_NONCES[key] = now + ttl * 2
    while len(_USED_NONCES) > _NONCE_MEMORY:
        _USED_NONCES.popitem(last=False)


def _rp(ctx: JobContext) -> passkeys.RelyingParty:
    s = ctx.settings
    return passkeys.RelyingParty(
        s.webauthn_rp_id, s.webauthn_rp_name, tuple(s.webauthn_origin_list)
    )


async def _trusted_holders(session: AsyncSession, key: str) -> dict[int, list[WebAuthnCredential]]:
    """Accounts with at least one key whose MAC verifies with this executor's secret."""
    out: dict[int, list[WebAuthnCredential]] = {}
    for cred in await session.scalars(
        select(WebAuthnCredential).where(WebAuthnCredential.ops_mac.is_not(None))
    ):
        expected = ops_mac(key, cred.account_id, cred.credential_id, cred.public_key)
        if cred.ops_mac is not None and hmac.compare_digest(expected, cred.ops_mac):
            out.setdefault(cred.account_id, []).append(cred)
    return out


async def _holds_ops(session: AsyncSession, account_id: int, admin_ids: Any) -> bool:
    account = await session.get(Account, account_id)
    if account is None:
        return False
    view = await accounts.account_view(session, account, admin_ids)
    return view.is_owner or Permission.OPS_EXECUTE.value in view.effective


async def verify(ctx: JobContext, session: AsyncSession, cmd: OpsCommand, key: str) -> list[str]:
    """All checks; returns the signer account ids."""
    if cmd.expires_at <= datetime.now(UTC):
        raise Rejected("expired")
    holders = await _trusted_holders(session, key)
    eligible = {a for a in holders if await _holds_ops(session, a, ctx.settings.admin_discord_ids)}
    required = 2 if len(eligible) >= 2 else 1
    challenge = challenge_of(cmd)
    signers: list[str] = []
    for sig in cmd.signatures:
        account_id = int(sig.get("account_id", 0))
        if account_id not in eligible or str(account_id) in signers:
            continue
        credential = sig.get("credential")
        if not isinstance(credential, dict):
            continue
        cred_id = passkeys.credential_id_of(credential)
        cred = next((c for c in holders[account_id] if c.credential_id == cred_id), None)
        if cred is None:
            continue
        try:
            count = passkeys.verify_assertion(
                _rp(ctx),
                credential,
                challenge=challenge,
                public_key=cred.public_key,
                sign_count=cred.sign_count,
                user_verification=True,
            )
        except DomainError:
            continue
        await session.execute(
            update(WebAuthnCredential)
            .where(WebAuthnCredential.id == cred.id)
            .values(sign_count=count, last_used_at=datetime.now(UTC))
        )
        signers.append(str(account_id))
    if len(signers) < required:
        raise Rejected(f"{len(signers)} valid signature(s), {required} required")
    _remember_nonce(cmd.nonce, cmd.stage, ctx.settings.ops_command_ttl)
    return signers


def _cell(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float):
        return value
    text_value = str(value)
    return text_value if len(text_value) <= MAX_CELL else text_value[:MAX_CELL] + "…"


async def _run_sql(ctx: JobContext, body: str, *, read_only: bool, commit: bool) -> dict[str, Any]:
    from sqlalchemy.ext.asyncio import create_async_engine

    url = ctx.settings.ops_database_url
    engine = (
        create_async_engine(
            ctx.settings.sqlalchemy_url_for(url.get_secret_value()), pool_size=1, max_overflow=0
        )
        if url is not None
        else None
    )
    timeout_ms = int(ctx.settings.ops_timeout * 1000)
    try:
        source = engine if engine is not None else ctx.db.engine
        async with source.connect() as conn:
            trans = await conn.begin()
            try:
                await conn.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))
                if read_only:
                    await conn.execute(text("SET TRANSACTION READ ONLY"))
                result = await conn.exec_driver_sql(body)
                columns: list[str] = []
                rows: list[list[Any]] = []
                truncated = False
                if result.returns_rows:
                    columns = list(result.keys())
                    for i, row in enumerate(result):
                        if i >= MAX_ROWS:
                            truncated = True
                            break
                        rows.append([_cell(v) for v in row])
                out = {
                    "columns": columns,
                    "rows": rows,
                    "rowcount": result.rowcount,
                    "truncated": truncated,
                }
                if commit and not read_only:
                    await trans.commit()
                else:
                    await trans.rollback()
                return out
            except BaseException:
                if trans.is_active:
                    await trans.rollback()
                raise
    finally:
        if engine is not None:
            await engine.dispose()


async def _run_python(ctx: JobContext, body: str) -> dict[str, Any]:
    """Isolated interpreter (``-I``) with the replica's environment, bounded output and
    time. Full rights by design (decision of 2026-12-03)."""
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        body,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=dict(os.environ),
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=ctx.settings.ops_timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return {"exit_code": None, "stdout": "", "stderr": "timeout", "timed_out": True}
    return {
        "exit_code": proc.returncode,
        "stdout": out.decode(errors="replace")[:MAX_OUTPUT],
        "stderr": err.decode(errors="replace")[:MAX_OUTPUT],
        "timed_out": False,
    }


async def _finish(
    ctx: JobContext, cmd_id: int, status: OpsStatus, signers: list[str], **values: Any
) -> None:
    async with ctx.db.transaction() as session:
        await session.execute(
            update(OpsCommand)
            .where(OpsCommand.id == cmd_id)
            .values(status=status.value, updated_at=datetime.now(UTC), **values)
        )
        await publish(
            session,
            "ops.command_finished",
            {
                "command_id": str(cmd_id),
                "status": status.value,
                "stage": values.get("stage"),
                "signers": signers,
                "error": (values.get("error") or "")[:300] or None,
            },
            aggregate_type="ops_command",
            aggregate_id=cmd_id,
            actor=f"system:ops:{ctx.settings.instance_id}",
        )


async def execute(ctx: JobContext) -> None:
    key_secret = ctx.settings.ops_signing_key
    if key_secret is None:
        exc = RuntimeError("TOWER_OPS_SIGNING_KEY is not set")
        capture(ec.OPS_NOT_CONFIGURED, exc)
        raise PermanentError(str(exc))
    key = key_secret.get_secret_value()
    cmd_id = int(ctx.job.payload["command_id"])
    stage = str(ctx.job.payload["stage"])
    async with ctx.db.transaction() as session:
        cmd = await session.get(OpsCommand, cmd_id, with_for_update=True)
        if cmd is None or cmd.status != OpsStatus.QUEUED.value or cmd.stage != stage:
            return  # already handled (idempotent)
        try:
            signers = await verify(ctx, session, cmd, key)
        except Rejected as exc:
            capture(ec.OPS_SIGNATURE_REJECTED, exc, command_id=str(cmd_id))
            cmd.status = OpsStatus.REJECTED.value
            cmd.error = str(exc)[:500]
            await publish(
                session,
                "ops.command_finished",
                {"command_id": str(cmd_id), "status": "rejected", "error": str(exc)[:300]},
                aggregate_type="ops_command",
                aggregate_id=cmd_id,
                actor=f"system:ops:{ctx.settings.instance_id}",
            )
            return
        cmd.status = OpsStatus.RUNNING.value
        kind, mode, body = cmd.kind, cmd.mode, cmd.body
    try:
        if kind == OpsKind.PYTHON.value:
            result = await _run_python(ctx, body)
        elif stage == OpsStage.PREVIEW.value:
            result = await _run_sql(ctx, body, read_only=False, commit=False)
        else:
            result = await _run_sql(ctx, body, read_only=mode == "read", commit=True)
    except Exception as exc:  # the command's own error (SQL syntax, constraint…)
        ctx.log.warn("ops.command_failed", command_id=cmd_id, code=ec.OPS_EXECUTION_FAILED.code)
        await _finish(
            ctx,
            cmd_id,
            OpsStatus.FAILED,
            signers,
            error=f"{type(exc).__name__}: {exc}"[:2000],
            stage=stage,
        )
        return
    if stage == OpsStage.PREVIEW.value:
        ttl = ctx.settings.ops_command_ttl
        await _finish(
            ctx,
            cmd_id,
            OpsStatus.PREVIEWED,
            signers,
            preview=result,
            stage=OpsStage.COMMIT.value,
            nonce=secrets.token_bytes(16),
            expires_at=datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=ttl),
            signatures=[],
        )
        return
    await _finish(ctx, cmd_id, OpsStatus.SUCCEEDED, signers, result=result, stage=stage)


def trust_key(signing_key: str, account_id: int, credential_id: bytes, public_key: bytes) -> bytes:
    return ops_mac(signing_key, account_id, credential_id, public_key)
