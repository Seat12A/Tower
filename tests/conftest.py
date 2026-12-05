from __future__ import annotations

import os
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text

os.environ.setdefault("TOWER_DATABASE_URL", "postgresql://postgres@localhost:5433/tower_test")
os.environ["TOWER_ENV"] = "test"
os.environ.setdefault("TOWER_LOG_FORMAT", "console")
# Most pipeline tests exercise AI investigations (off by default in production).
os.environ.setdefault("TOWER_FC_AI_INVESTIGATIONS", "true")

from tower.core.auth.tokens import generate_token, hash_token
from tower.core.config import Settings
from tower.core.db.database import Database
from tower.core.domain.security import GRANTABLE_PERMISSIONS, Permission
from tower.core.errors import ErrorReporter, set_reporter
from tower.core.events.channels import EVENTS, JOBS
from tower.core.events.listener import PgListener
from tower.core.logging import configure_logging
from tower.core.migrations import downgrade, upgrade
from tower.core.models.auth import AccountPermission, AccountRole, Role, ServiceClient
from tower.core.usecases.accounts import provision_discord, seed_default_roles

TABLES = [
    "audit_log",
    "account_permissions",
    "account_roles",
    "account_links",
    "roles",
    "accounts",
    "badge_import_runs",
    "badge_x_checks",
    "badge_logos",
    "badge_wikidata_links",
    "badge_org_keys",
    "badge_reports",
    "badge_requests",
    "badge_events",
    "badge_affiliations",
    "badges",
    "news_index",
    "news_feeds",
    "legal_articles",
    "legal_portals",
    "jurisdiction_sources",
    "election_calendar",
    "source_registry_versions",
    "atlas_sync_state",
    "domain_identities",
    "content_extractions",
    "extraction_audits",
    "extraction_batches",
    "entity_rarity",
    "verdict_bands",
    "claim_group_events",
    "content_embeddings",
    "citations",
    "context_note_translations",
    "context_notes",
    "reviews",
    "case_claim_groups",
    "evidence_passages",
    "verdicts",
    "investigations",
    "claim_group_members",
    "claim_groups",
    "content_claims",
    "claims",
    "sources",
    "reference_facts",
    "source_registry",
    "source_cache",
    "case_events",
    "cases",
    "events",
    "event_cursors",
    "jobs",
    "service_clients",
    "auth_sessions",
    "auth_challenges",
    "account_identities",
    "webauthn_credentials",
    "totp_factors",
    "recovery_codes",
    "oauth_clients",
    "ops_commands",
    "quota_counters",
    "error_reports",
    "llm_calls",
    "llm_routes",
    "llm_models",
    "llm_free_usage",
    "budget_reservations",
    "budget_counters",
    "observations",
    "observation_counters",
    "content_media",
    "media_assets",
    "content_snapshots",
    "content_items",
    "watched_account_events",
    "watched_accounts",
    "platform_accounts",
    "entities",
    "installation_daily",
    "installation_secrets",
    "extension_filter_versions",
]


def make_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "process": "test",
        # Synthetic fixtures are a few short texts in mixed languages: the BM25 relevance
        # floor is covered by its own tests (test_select_relevance_floor).
        "fc_passage_min_relative_score": 0.0,
        "job_poll_interval": 0.2,
        "worker_concurrency": 2,
        "job_lease_seconds": 30,
        "shutdown_grace_seconds": 1,
        "auth_cache_ttl": 0,
        "sse_heartbeat_seconds": 0.5,
        "error_flush_interval": 0.2,
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture(scope="session")
def settings() -> Settings:
    s = make_settings()
    configure_logging(s)
    return s


@pytest.fixture(scope="session")
def _schema(settings: Settings) -> None:
    downgrade(settings, "base")
    upgrade(settings, "head")


@pytest.fixture(scope="session")
async def db(settings: Settings, _schema: None) -> AsyncIterator[Database]:
    database = Database(settings)
    yield database
    await database.dispose()


TEST_ACCOUNT_IDS = (1001, 1002, 1003)
"""Accounts created for every test (``person(1001..1003)`` in tests/actors.py)."""


@pytest.fixture(autouse=True)
async def _clean(request: pytest.FixtureRequest) -> AsyncIterator[None]:
    if "db" not in request.fixturenames:
        yield
        return
    database: Database = request.getfixturevalue("db")
    async with database.transaction() as session:
        await session.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
        await seed_default_roles(session)
        # Use-case tests act as ``person(1001..1003)`` (tests/actors.py): those account
        # ids exist, as they would for any real person (foreign keys to accounts).
        await session.execute(
            text(
                "INSERT INTO accounts (id, display_name) OVERRIDING SYSTEM VALUE "
                "VALUES (1001, 'test 1001'), (1002, 'test 1002'), (1003, 'test 1003')"
            )
        )
    reporter = ErrorReporter(database, process="test")
    set_reporter(reporter)
    yield
    set_reporter(ErrorReporter())


@pytest.fixture
def reporter(db: Database) -> ErrorReporter:
    from tower.core.errors import get_reporter

    return get_reporter()


@pytest.fixture
async def listener(settings: Settings, db: Database) -> AsyncIterator[PgListener]:
    lst = PgListener(settings.asyncpg_dsn, [EVENTS, JOBS])
    await lst.start()
    await lst.connected.wait()
    yield lst
    await lst.stop()


TokenFactory = Callable[..., Coroutine[Any, Any, str]]


@pytest.fixture
def make_token(db: Database) -> TokenFactory:
    async def _make(
        name: str = "intercom", scopes: list[Permission] | None = None, revoked: bool = False
    ) -> str:
        token = generate_token()
        async with db.transaction() as session:
            session.add(
                ServiceClient(
                    name=name,
                    token_hash=hash_token(token),
                    scopes=[p.value for p in (scopes if scopes is not None else list(Permission))],
                )
            )
            if revoked:
                await session.flush()
                await session.execute(
                    text("UPDATE service_clients SET revoked_at = now() WHERE name = :n"),
                    {"n": name},
                )
        return token

    return _make


@pytest.fixture
def add_staff(db: Database) -> Callable[..., Coroutine[Any, Any, None]]:
    """Account linked to ``discord_id`` with default roles (``reviewer``, ``editor``);
    ``admin`` gives every grantable permission as personal ``allow``."""

    async def _add(discord_id: int, roles: list[str], active: bool = True) -> None:
        names = {"reviewer": "Reviewers", "editor": "Editors"}
        async with db.transaction() as session:
            account, _ = await provision_discord(session, discord_id, actor_label="test")
            if not active:
                account.status = "banned"
            for role in roles:
                if role == "admin":
                    for p in GRANTABLE_PERMISSIONS:
                        session.add(
                            AccountPermission(account_id=account.id, permission=p, state="allow")
                        )
                    continue
                role_id = await session.scalar(select(Role.id).where(Role.name == names[role]))
                session.add(AccountRole(account_id=account.id, role_id=role_id))

    return _add


@pytest.fixture
async def client(settings: Settings, db: Database) -> AsyncIterator[httpx.AsyncClient]:
    from tower.gate.app import create_app

    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://gate") as c:
            yield c
