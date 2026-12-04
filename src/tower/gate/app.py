from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tower import __version__
from tower.core.auth.resolver import ActorResolver
from tower.core.config import Settings
from tower.core.db.database import Database
from tower.core.errors import ErrorReporter, set_reporter
from tower.core.events.channels import EVENTS
from tower.core.events.listener import PgListener
from tower.core.logging import get_logger
from tower.gate.errors import install_error_handlers
from tower.gate.middleware import ObservabilityMiddleware
from tower.gate.ratelimit import TokenBucketLimiter
from tower.gate.routes import (
    accounts,
    auth,
    badges,
    case_instruction,
    case_queue,
    case_verdicts,
    case_views,
    cases,
    discussions,
    errors,
    events,
    factcheck,
    groups,
    health,
    ids,
    ingest,
    oauth,
    ops,
    org,
    quotas,
    references,
    registry,
    usage,
    watchlist,
)

log = get_logger(__name__)


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(settings)
        reporter = ErrorReporter(
            db, process=settings.process, flush_interval=settings.error_flush_interval
        )
        set_reporter(reporter)
        reporter_stop = asyncio.Event()
        reporter_task = asyncio.create_task(reporter.run(reporter_stop))
        listener = PgListener(settings.asyncpg_dsn, [EVENTS], ssl=settings.db_ssl)
        await listener.start()
        app.state.settings = settings
        app.state.db = db
        app.state.listener = listener
        app.state.resolver = ActorResolver(
            db,
            cache_ttl=settings.auth_cache_ttl,
            admin_ids=settings.admin_discord_ids,
            secure_policy=settings.secure_policy,
            api_audiences=settings.api_audiences,
        )
        log.info("gate.started", port=settings.port)
        try:
            yield
        finally:
            reporter_stop.set()
            await reporter_task
            await listener.stop()
            await db.dispose()
            x_lookup = getattr(app.state, "x_lookup", None)
            if x_lookup is not None and hasattr(x_lookup, "aclose"):
                await x_lookup.aclose()
            if settings.mcp_enabled:
                from tower.gate.mcp.server import close_shared

                await close_shared(app.state)
            log.info("gate.stopped")

    app = FastAPI(
        title="12A Tower",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if settings.env != "prod" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.env != "prod" else None,
    )
    app.state.limiter = TokenBucketLimiter()
    # Public badge submissions (requests, reports, X hints): burst of 10, then 1/min.
    app.state.badge_limiter = TokenBucketLimiter(capacity=10, refill_per_second=1 / 60)
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(case_views.router)  # before cases: /search, /stats
    app.include_router(case_queue.router)  # before cases: /queue
    app.include_router(cases.router)
    app.include_router(case_instruction.router)
    app.include_router(case_verdicts.router)
    app.include_router(discussions.router)
    app.include_router(case_verdicts.public_router)  # before factcheck: /v1/factcheck/status
    # Old /v1/dossiers paths (site, extension, tokens of older clients): same handlers,
    # hidden from the schema. Expand step of the dossier -> case rename.
    app.include_router(cases.legacy_router())
    app.include_router(events.router)
    app.include_router(errors.router)
    app.include_router(ingest.router)
    app.include_router(watchlist.router)
    app.include_router(usage.router)
    app.include_router(factcheck.router)
    app.include_router(groups.router)
    app.include_router(references.router)
    app.include_router(registry.router)
    app.include_router(accounts.router)
    app.include_router(auth.router)
    app.include_router(oauth.router)
    app.include_router(ops.router)
    app.include_router(ids.router)
    app.include_router(badges.router)
    app.include_router(org.router)
    app.include_router(quotas.router)
    if settings.mcp_enabled:
        from tower.gate.mcp import server as mcp_server

        app.include_router(mcp_server.router)
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,  # website session cookies
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=[
                "Authorization",
                "X-Tower-Confirmation",
                "Content-Type",
                "X-Installation-Token",
                "X-Organization-Token",
                "If-None-Match",
            ],
            expose_headers=["ETag"],
        )
    app.add_middleware(ObservabilityMiddleware)
    return app
