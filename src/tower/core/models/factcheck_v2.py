"""Fact-check V2 tables (lot 5): E2 extraction tracking and micro-batches and entity
rarity. See docs/database.md and docs/fact-check.md."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    Text,
    func,
)
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from tower.core.db.base import Base
from tower.core.domain.factcheck.values import (
    BatchStatus,
    ExtractionStatus,
)
from tower.core.models._helpers import check_in

_EMPTY_JSON = sa_text("'{}'::jsonb")
_EMPTY_IDS = sa_text("'{}'::bigint[]")
WINDOWS = ("5m", "1h", "6h")


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), unique=True, server_default=sa_text("gen_random_uuid()")
    )


class ExtractionBatch(Base):
    """One E2 micro-batch (N1): composition, canary, outcome."""

    __tablename__ = "extraction_batches"
    __table_args__ = (
        check_in("status", BatchStatus, "status"),
        Index("ix_extraction_batches_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    content_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
    canary_token: Mapped[str | None] = mapped_column(Text)
    """Unique figure of the synthetic canary post (NULL: no canary in this batch)."""
    status: Mapped[str] = mapped_column(Text)
    fidelity_failures: Mapped[int] = mapped_column(SmallInteger, server_default=sa_text("0"))
    contamination: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    prompt_version: Mapped[str | None] = mapped_column(Text)
    cost_usd_micros: Mapped[int] = mapped_column(BigInteger, server_default=sa_text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column()


class ContentExtraction(Base):
    """What E2 did with a content (one row per content): extracted, no claim, sampled out."""

    __tablename__ = "content_extractions"
    __table_args__ = (
        check_in("status", ExtractionStatus, "status"),
        Index("ix_content_extractions_created", "created_at"),
    )

    content_id: Mapped[int] = mapped_column(
        ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True
    )
    level: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("extraction_batches.id", ondelete="SET NULL"), index=True
    )
    position: Mapped[int | None] = mapped_column(SmallInteger)
    """Position in the batch (omission measured by position)."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ExtractionAudit(Base):
    """Solo replay of a batched post (omission measurement, 2 %)."""

    __tablename__ = "extraction_audits"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    content_id: Mapped[int] = mapped_column(
        ForeignKey("content_items.id", ondelete="CASCADE"), index=True
    )
    batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("extraction_batches.id", ondelete="SET NULL")
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    batch_size: Mapped[int] = mapped_column(SmallInteger)
    batch_claims: Mapped[int] = mapped_column(SmallInteger)
    solo_claims: Mapped[int] = mapped_column(SmallInteger)
    discordant: Mapped[bool] = mapped_column(Boolean)
    details: Mapped[dict[str, Any]] = mapped_column(server_default=_EMPTY_JSON)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EntityRarity(Base):
    """Daily count of claims citing an entity (rare entities anchor narratives)."""

    __tablename__ = "entity_rarity"
    __table_args__ = (PrimaryKeyConstraint("entity_key", "day"),)

    entity_key: Mapped[str] = mapped_column(Text)
    """QID, else normalized name."""
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(Integer, server_default=sa_text("0"))
