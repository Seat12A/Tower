"""Remote execution (``ops:execute``), gate side: create a command, collect security-key
signatures, queue it for the ops executor (docs/ops.md).

Gate never executes anything. The executor (hangar service ``ops`` on a dedicated
replica) verifies every signature itself against keys authenticated with its own
secret, so a compromised gate cannot forge a command."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.auth import passkeys
from tower.core.domain import error_codes as ec
from tower.core.domain.auth import b64url, ops_challenge
from tower.core.domain.errors import Conflict, InvalidInput, NotFound, PermissionDenied
from tower.core.domain.security import Actor, Permission
from tower.core.events.outbox import publish
from tower.core.jobs.queue import enqueue
from tower.core.models.login import (
    OpsCommand,
    OpsKind,
    OpsMode,
    OpsStage,
    OpsStatus,
    SecondFactor,
    WebAuthnCredential,
)

QUEUE = "ops"
JOB_KIND = "ops.execute"
MAX_BODY = 20_000


def ops_mac(signing_key: str, account_id: int, credential_id: bytes, public_key: bytes) -> bytes:
    """MAC binding a key to an account, computed only where the ops secret lives."""
    message = b"tower-ops-key-v1|%d|%s|%s" % (
        account_id,
        credential_id.hex().encode(),
        hashlib.sha256(public_key).hexdigest().encode(),
    )
    return hmac.new(signing_key.encode(), message, hashlib.sha256).digest()


def preview_digest(preview: dict[str, Any] | None) -> str:
    if not preview:
        return ""
    import orjson

    return hashlib.sha256(orjson.dumps(preview, option=orjson.OPT_SORT_KEYS)).hexdigest()


def challenge_of(cmd: OpsCommand) -> bytes:
    return ops_challenge(
        command_id=cmd.id,
        stage=cmd.stage,
        kind=cmd.kind,
        mode=cmd.mode,
        body=cmd.body,
        nonce=cmd.nonce,
        expires_at=int(cmd.expires_at.timestamp()),
        preview_digest=preview_digest(cmd.preview) if cmd.stage == OpsStage.COMMIT.value else "",
    )


def _require(actor: Actor) -> int:
    """``ops:execute`` (critical: website, secure session) opened with a security key."""
    actor.require(Permission.OPS_EXECUTE)
    if actor.secure_factor != SecondFactor.WEBAUTHN.value:
        raise PermissionDenied(
            "Remote execution needs a secure session opened with a security key",
            code=ec.AUTH_SECURE_SESSION_REQUIRED,
        )
    return int(actor.id or 0)


async def create_command(
    session: AsyncSession, actor: Actor, *, kind: str, mode: str, body: str, ttl: int
) -> OpsCommand:
    account_id = _require(actor)
    if kind not in {k.value for k in OpsKind} or mode not in {m.value for m in OpsMode}:
        raise InvalidInput("Unknown command kind or mode")
    if not body.strip() or len(body) > MAX_BODY:
        raise InvalidInput(f"Command body must be 1 to {MAX_BODY} characters")
    stage = (
        OpsStage.PREVIEW
        if kind == OpsKind.SQL.value and mode == OpsMode.WRITE.value
        else OpsStage.RUN
    )
    cmd = OpsCommand(
        account_id=account_id,
        kind=kind,
        mode=mode,
        body=body,
        stage=stage.value,
        nonce=secrets.token_bytes(16),
        expires_at=datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=ttl),
    )
    session.add(cmd)
    await session.flush()
    await publish(
        session,
        "ops.command_created",
        {
            "command_id": str(cmd.id),
            "account_id": str(account_id),
            "kind": kind,
            "mode": mode,
            "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
        },
        aggregate_type="ops_command",
        aggregate_id=cmd.id,
        actor=actor.label,
    )
    return cmd


async def get_command(session: AsyncSession, actor: Actor, command_id: int) -> OpsCommand:
    actor.require(Permission.OPS_EXECUTE)
    cmd = await session.get(OpsCommand, command_id)
    if cmd is None:
        raise NotFound("Remote command not found", code=ec.OPS_NOT_FOUND)
    return cmd


async def list_commands(session: AsyncSession, actor: Actor, limit: int = 50) -> list[OpsCommand]:
    actor.require(Permission.OPS_EXECUTE)
    rows = await session.scalars(select(OpsCommand).order_by(OpsCommand.id.desc()).limit(limit))
    return list(rows)


async def _trusted_keys(session: AsyncSession, account_id: int) -> list[bytes]:
    return list(
        await session.scalars(
            select(WebAuthnCredential.credential_id).where(
                WebAuthnCredential.account_id == account_id,
                WebAuthnCredential.ops_mac.is_not(None),
            )
        )
    )


async def required_signers(session: AsyncSession) -> int:
    """Four eyes as soon as two accounts hold a trusted key (the executor recomputes it
    from keys whose MAC it verifies)."""
    holders = await session.scalar(
        select(func.count(func.distinct(WebAuthnCredential.account_id))).where(
            WebAuthnCredential.ops_mac.is_not(None)
        )
    )
    return 2 if (holders or 0) >= 2 else 1


async def signing_options(
    session: AsyncSession, actor: Actor, rp: passkeys.RelyingParty, command_id: int
) -> dict[str, Any]:
    account_id = _require(actor)
    cmd = await get_command(session, actor, command_id)
    if cmd.status not in (OpsStatus.AWAITING_SIGNATURE.value, OpsStatus.PREVIEWED.value):
        raise Conflict("Command is not awaiting a signature", code=ec.OPS_BAD_STATE)
    allow = await _trusted_keys(session, account_id)
    if not allow:
        raise PermissionDenied(
            "No security key trusted for remote execution", code=ec.OPS_KEY_NOT_TRUSTED
        )
    return passkeys.authentication_options(
        rp, challenge=challenge_of(cmd), allow=allow, user_verification=True
    )


async def sign(
    session: AsyncSession,
    actor: Actor,
    rp: passkeys.RelyingParty,
    command_id: int,
    credential: dict[str, Any],
) -> OpsCommand:
    """Attach a signature. Gate checks it for an early answer only (the executor checks
    again, with the counter); once enough people signed, the command is queued."""
    account_id = _require(actor)
    cmd = await session.get(OpsCommand, command_id, with_for_update=True)
    if cmd is None:
        raise NotFound("Remote command not found", code=ec.OPS_NOT_FOUND)
    if cmd.status not in (OpsStatus.AWAITING_SIGNATURE.value, OpsStatus.PREVIEWED.value):
        raise Conflict("Command is not awaiting a signature", code=ec.OPS_BAD_STATE)
    if cmd.expires_at <= datetime.now(UTC):
        cmd.status = OpsStatus.EXPIRED.value
        raise Conflict("Remote command expired", code=ec.OPS_EXPIRED)
    cred_id = passkeys.credential_id_of(credential)
    cred = await session.scalar(
        select(WebAuthnCredential).where(
            WebAuthnCredential.credential_id == cred_id,
            WebAuthnCredential.account_id == account_id,
            WebAuthnCredential.ops_mac.is_not(None),
        )
    )
    if cred is None:
        raise PermissionDenied("Key not trusted for remote execution", code=ec.OPS_KEY_NOT_TRUSTED)
    passkeys.verify_assertion(
        rp,
        credential,
        challenge=challenge_of(cmd),
        public_key=cred.public_key,
        sign_count=0,  # the executor enforces the counter
        user_verification=True,
    )
    signatures = [s for s in cmd.signatures if s.get("account_id") != str(account_id)]
    signatures.append(
        {"account_id": str(account_id), "credential_id": b64url(cred_id), "credential": credential}
    )
    cmd.signatures = signatures
    needed = await required_signers(session)
    queued = len(signatures) >= needed
    if queued:
        cmd.status = OpsStatus.QUEUED.value
        await enqueue(
            session,
            QUEUE,
            JOB_KIND,
            {"command_id": cmd.id, "stage": cmd.stage},
            dedupe_key=f"ops:{cmd.id}:{cmd.stage}",
        )
    cmd.updated_at = datetime.now(UTC)
    await publish(
        session,
        "ops.command_signed",
        {
            "command_id": str(cmd.id),
            "account_id": str(account_id),
            "stage": cmd.stage,
            "signatures": len(signatures),
            "required": needed,
            "queued": queued,
        },
        aggregate_type="ops_command",
        aggregate_id=cmd.id,
        actor=actor.label,
    )
    return cmd
