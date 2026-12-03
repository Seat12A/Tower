"""Recording the embeddings (and routing lane) of contents, used by E3 matching and the
mass batching flow. See docs/factcheck/pipeline.md.

``record_routing`` is high volume: no event (a topic per content would flood the
outbox). The offline router distillation was removed: every embedded content is ``N1``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.db.vector import EMBEDDING_DIMS
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput
from tower.core.domain.security import Actor, Permission
from tower.core.models.factcheck_v1 import ContentEmbedding

__all__ = ["RoutingRow", "record_routing"]

_LOCK_KEY = 0x45315F52  # advisory lock: one recorder at a time (no duplicate rows)
_LEVELS = ("N0", "N1")


@dataclass(frozen=True, slots=True)
class RoutingRow:
    content_id: int
    embedding: Sequence[float]
    model: str
    lang: str
    score: float | None
    level: str
    sampled: bool = False
    router_version: int | None = None


async def record_routing(session: AsyncSession, actor: Actor, rows: Sequence[RoutingRow]) -> int:
    """Insert the routing rows of contents that have none yet. Returns how many."""
    actor.require(Permission.FACTCHECK_AI_REQUEST)
    if not rows:
        return 0
    for row in rows:
        if row.level not in _LEVELS:
            raise InvalidInput(
                "Invalid routing level", code=ec.FCK_ROUTER_MODEL_INVALID, level=row.level
            )
        if len(row.embedding) != EMBEDDING_DIMS:
            raise InvalidInput(
                "Invalid embedding size",
                code=ec.FCK_ROUTER_MODEL_INVALID,
                dims=len(row.embedding),
            )
    # The primary key includes created_at, so uniqueness per content is enforced here.
    await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    existing = set(
        await session.scalars(
            select(ContentEmbedding.content_id).where(
                ContentEmbedding.content_id.in_([r.content_id for r in rows])
            )
        )
    )
    fresh = {r.content_id: r for r in rows if r.content_id not in existing}
    if not fresh:
        return 0
    await session.execute(
        pg_insert(ContentEmbedding).on_conflict_do_nothing(),
        [
            {
                "content_id": r.content_id,
                "embedding": list(r.embedding),
                "model": r.model,
                "lang": r.lang,
                "score": r.score,
                "level": r.level,
                "sampled": r.sampled,
                "router_version": r.router_version,
            }
            for r in fresh.values()
        ],
    )
    return len(fresh)
