"""Admin operations run from the CLI (``railway run tower …``)."""

from __future__ import annotations

import sys

from tower.core.auth.tokens import generate_token, hash_token
from tower.core.config import Settings
from tower.core.db.database import Database
from tower.core.domain.errors import InvalidInput
from tower.core.domain.security import Actor, Permission, to_permission
from tower.core.errors import service as errors_service
from tower.core.models.auth import ServiceClient


async def create_service_client(settings: Settings, name: str, scopes: list[str]) -> str:
    unknown = [s for s in scopes if to_permission(s) is None]
    if unknown:
        raise InvalidInput(f"Unknown scopes: {unknown} (known: {[p.value for p in Permission]})")
    token = generate_token()
    db = Database(settings)
    try:
        async with db.transaction() as session:
            session.add(ServiceClient(name=name, token_hash=hash_token(token), scopes=scopes))
    finally:
        await db.dispose()
    return token


async def upsert_account(
    settings: Settings, discord_id: int, roles: list[str], name: str | None
) -> None:
    """Create the account of a Discord ID if needed, set its name, add roles by name."""
    from sqlalchemy import func, select

    from tower.core.models.auth import Role
    from tower.core.usecases import accounts

    actor = Actor.system("cli")
    db = Database(settings)
    try:
        async with db.transaction() as session:
            account, _ = await accounts.provision_discord(
                session, discord_id, actor_label=actor.label
            )
            if name is not None:
                account.display_name = name.strip()[:100] or None
            ids = []
            for role_name in roles:
                role_id = await session.scalar(
                    select(Role.id).where(func.lower(Role.name) == role_name.lower())
                )
                if role_id is None:
                    raise InvalidInput(f"Unknown role: {role_name}")
                ids.append(role_id)
            await accounts.set_account_roles(
                session, actor, account.id, add=ids, admin_ids=settings.admin_discord_ids
            )
    finally:
        await db.dispose()


async def verify_audit_chain(settings: Settings) -> int | None:
    from tower.core.events.audit import verify_chain

    db = Database(settings)
    try:
        async with db.session() as session:
            return await verify_chain(session)
    finally:
        await db.dispose()


async def list_errors(settings: Settings, *, include_resolved: bool) -> None:
    db = Database(settings)
    try:
        async with db.session() as session:
            rows = await errors_service.list_reports(
                session, Actor.system("cli"), include_resolved=include_resolved, limit=200
            )
    finally:
        await db.dispose()
    for r in rows:
        state = "resolved" if r.resolved_at else "OPEN"
        sys.stdout.write(
            f"{r.fingerprint}  {r.code:<13} {r.severity:<8} x{r.occurrences:<6} "
            f"{r.last_seen:%Y-%m-%d %H:%M}  {state:<8} {r.title} — {r.location or '-'}\n"
        )


async def resolve_error(settings: Settings, fingerprint: str, note: str | None) -> None:
    db = Database(settings)
    try:
        async with db.transaction() as session:
            await errors_service.resolve(session, Actor.system("cli"), fingerprint, note=note)
    finally:
        await db.dispose()


async def publish_filters_from_file(settings: Settings, path: str, version: str) -> None:
    """Publish and activate extension filters read from a JSON file."""
    import asyncio
    import json
    from pathlib import Path

    from tower.core.domain import error_codes as ec
    from tower.core.usecases.ingestion import publish_filters

    try:
        filters = json.loads(await asyncio.to_thread(Path(path).read_text, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InvalidInput(
            f"Cannot read filters file: {exc}", code=ec.ING_BAD_FILTERS, path=path
        ) from exc
    db = Database(settings)
    try:
        async with db.transaction() as session:
            row = await publish_filters(
                session, Actor.system("cli"), version=version, filters=filters
            )
            summary = (
                f"{len(row.filters['keywords'])} keywords, {len(row.filters['accounts'])} accounts"
            )
    finally:
        await db.dispose()
    sys.stdout.write(f"Published extension filters version {version} ({summary})\n")


async def set_ops_trust(settings: Settings, credential_id: int, *, trusted: bool) -> str:
    """Trust (or distrust) a security key for remote execution. Needs the executor's
    secret: run it on the ops replica only (``railway run``/shell of that service)."""
    from sqlalchemy import select

    from tower.core.events.outbox import publish
    from tower.core.models.login import WebAuthnCredential
    from tower.core.usecases.ops import ops_mac

    if settings.ops_signing_key is None:
        raise SystemExit("TOWER_OPS_SIGNING_KEY is not set: run this on the ops replica")
    key = settings.ops_signing_key.get_secret_value()
    db = Database(settings)
    try:
        async with db.transaction() as session:
            cred = await session.scalar(
                select(WebAuthnCredential).where(WebAuthnCredential.id == credential_id)
            )
            if cred is None:
                raise SystemExit(f"Unknown credential {credential_id}")
            cred.ops_mac = (
                ops_mac(key, cred.account_id, cred.credential_id, cred.public_key)
                if trusted
                else None
            )
            await publish(
                session,
                "ops.key_trusted" if trusted else "ops.key_untrusted",
                {"credential_id": str(cred.id), "account_id": str(cred.account_id)},
                aggregate_type="account",
                aggregate_id=cred.account_id,
                actor="system:cli",
            )
            return f"key {cred.id} of account {cred.account_id} " + (
                "trusted" if trusted else "no longer trusted"
            )
    finally:
        await db.dispose()
