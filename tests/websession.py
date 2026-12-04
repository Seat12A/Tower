"""Website sessions for gate tests: a signed-in person, optionally with a secure session
(rows written directly, as after a real sign-in and second factor)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from tower.core.auth.secrets import SECURE_PREFIX, digest, new_token
from tower.core.db.database import Database
from tower.core.models.login import AuthSession
from tower.core.usecases import accounts, signin

SITE = "https://site.test"
"""Trusted website origin (``cors_origins`` of the test settings)."""


async def account_for(db: Database, discord_id: int) -> int:
    async with db.transaction() as s:
        account, _ = await accounts.provision_discord(s, discord_id, actor_label="test")
        return account.id


async def web_cookies(
    db: Database, discord_id: int, *, secure: bool = True, factor: str = "webauthn"
) -> dict[str, str]:
    account_id = await account_for(db, discord_id)
    async with db.transaction() as s:
        issued = await signin.create_web_session(
            s, account_id, "discord", signin.ClientInfo("pytest"), days=1
        )
        cookies = {"t12a_session": issued.token}
        if secure:
            token = new_token(SECURE_PREFIX)
            now = datetime.now(UTC)
            s.add(
                AuthSession(
                    account_id=account_id,
                    kind="secure",
                    token_hash=digest(token),
                    parent_id=issued.session_id,
                    factor=factor,
                    created_at=now,
                    last_seen_at=now,
                    last_presence_at=now,
                    expires_at=now + timedelta(hours=1),
                )
            )
            cookies["t12a_secure"] = token
    return cookies
