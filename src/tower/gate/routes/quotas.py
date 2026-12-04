"""Daily quotas: own usage, catalog and per-role limits."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path
from pydantic import ConfigDict, Field

from tower.core.domain.quotas import DEFAULT_LIMITS, INTERNAL_QUOTAS
from tower.core.domain.security import Permission
from tower.core.usecases import quotas as uc
from tower.gate.api_model import ApiModel
from tower.gate.deps import ActorDep, ReadSession, WriteSession

router = APIRouter(tags=["quotas"])

RoleId = Annotated[int, Path(ge=1, description="Role id")]


class QuotaUsageOut(ApiModel):
    quota: str
    limit: int
    """Effective daily limit of the account (role limit scaled by its trust tier)."""
    used: int
    remaining: int
    resets_at: datetime
    """Next UTC midnight."""


class MyQuotas(ApiModel):
    items: list[QuotaUsageOut]


class QuotaCatalogItem(ApiModel):
    quota: str
    default_limit: int


class QuotaCatalog(ApiModel):
    items: list[QuotaCatalogItem]


class RoleQuotasIn(ApiModel):
    model_config = ConfigDict(extra="forbid")
    limits: dict[str, int] = Field(default_factory=dict)
    """Daily limit per quota name; 0 disables the quota; absent means the default."""


class RoleQuotasOut(ApiModel):
    role_id: str
    limits: dict[str, int]


@router.get("/v1/me/quotas", response_model=MyQuotas)
async def my_quotas(actor: ActorDep, session: ReadSession) -> MyQuotas:
    rows = await uc.usage(session, actor)
    return MyQuotas(
        items=[
            QuotaUsageOut(
                quota=r.quota,
                limit=r.limit,
                used=r.used,
                remaining=r.remaining,
                resets_at=r.resets_at,
            )
            for r in rows
        ]
    )


@router.get("/v1/quotas", response_model=QuotaCatalog)
async def quota_catalog(actor: ActorDep) -> QuotaCatalog:
    actor.require(Permission.USAGE_READ)
    return QuotaCatalog(
        items=[
            QuotaCatalogItem(quota=q.value, default_limit=n)
            for q, n in DEFAULT_LIMITS.items()
            if q not in INTERNAL_QUOTAS
        ]
    )


@router.put("/v1/roles/{role_id}/quotas", response_model=RoleQuotasOut)
async def put_role_quotas(
    role_id: RoleId, body: RoleQuotasIn, actor: ActorDep, session: WriteSession
) -> RoleQuotasOut:
    limits = await uc.set_role_quotas(session, actor, role_id, body.limits)
    return RoleQuotasOut(role_id=str(role_id), limits=limits)
