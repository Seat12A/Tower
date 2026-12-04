"""The single queue of requested cases (``/v1/cases/queue``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from tower.core.usecases import case_queue as uc
from tower.core.usecases import cases as cases_uc
from tower.gate.deps import ActorDep, ReadSession, WriteSession
from tower.gate.schemas import CaseId, CaseOut, QueueChangeIn, QueueEntryOut, QueueScoreOut

router = APIRouter(prefix="/v1/cases", tags=["cases"])


def _out(entry: uc.QueueEntry) -> QueueEntryOut:
    s = entry.score
    return QueueEntryOut(
        case=CaseOut.of(entry.case),
        score=QueueScoreOut(
            requests=s.requests,
            reach=s.reach,
            risk=s.risk,
            age=s.age,
            adjustment=s.adjustment,
            total=s.total,
        ),
    )


@router.get("/queue", response_model=list[QueueEntryOut])
async def list_queue(
    actor: ActorDep,
    session: ReadSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> list[QueueEntryOut]:
    """Requested cases, highest score first (``cases:read``)."""
    return [_out(e) for e in await uc.list_queue(session, actor, limit=limit, offset=offset)]


@router.post("/{case_id}/queue", response_model=QueueEntryOut)
async def manage_queue(
    case_id: CaseId, body: QueueChangeIn, actor: ActorDep, session: WriteSession
) -> QueueEntryOut:
    """Move a case in the queue or set its risk and reach (``queue:manage``, reason)."""
    entry = await uc.manage_queue(
        session,
        actor,
        case_id,
        reason=body.reason,
        adjustment=body.adjustment,
        risk=body.risk,
        reach=body.reach,
    )
    return _out(entry)


@router.post("/{case_id}/requests", response_model=CaseOut)
async def request_case(case_id: CaseId, actor: ActorDep, session: WriteSession) -> CaseOut:
    """« Me too »: one more person asks for this fact-check (``cases:create``)."""
    return CaseOut.of(await cases_uc.request_case(session, actor, case_id))
