"""Remote execution (``ops:execute``): website only, secure session opened with a
security key, every command signed by key (docs/ops.md)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path, Request
from pydantic import Field

from tower.core.models.login import OpsCommand
from tower.core.usecases import ops as uc
from tower.gate.api_model import ApiModel
from tower.gate.deps import ActorDep, ReadSession, WriteSession
from tower.gate.routes.auth import _rp, _settings

router = APIRouter(prefix="/v1/ops", tags=["ops"])
CommandId = Annotated[int, Path(ge=1)]


class CommandIn(ApiModel):
    kind: Literal["sql", "python"]
    mode: Literal["read", "write"] = "read"
    body: str = Field(min_length=1, max_length=uc.MAX_BODY)


class CommandOut(ApiModel):
    id: str
    account_id: str
    kind: str
    mode: str
    body: str
    status: str
    stage: str
    expires_at: datetime
    signers: list[str]
    preview: dict[str, Any] | None
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime

    @classmethod
    def of(cls, c: OpsCommand) -> CommandOut:
        return cls(
            id=str(c.id),
            account_id=str(c.account_id),
            kind=c.kind,
            mode=c.mode,
            body=c.body,
            status=c.status,
            stage=c.stage,
            expires_at=c.expires_at,
            signers=[str(s.get("account_id")) for s in c.signatures],
            preview=c.preview,
            result=c.result,
            error=c.error,
            created_at=c.created_at,
        )


class SignatureIn(ApiModel):
    credential: dict[str, Any]


@router.post("/commands", response_model=CommandOut, status_code=201)
async def create(
    request: Request, body: CommandIn, actor: ActorDep, session: WriteSession
) -> CommandOut:
    cmd = await uc.create_command(
        session,
        actor,
        kind=body.kind,
        mode=body.mode,
        body=body.body,
        ttl=_settings(request).ops_command_ttl,
    )
    await session.refresh(cmd)
    return CommandOut.of(cmd)


@router.get("/commands", response_model=list[CommandOut])
async def list_commands(actor: ActorDep, session: ReadSession) -> list[CommandOut]:
    return [CommandOut.of(c) for c in await uc.list_commands(session, actor)]


@router.get("/commands/{command_id}", response_model=CommandOut)
async def get(command_id: CommandId, actor: ActorDep, session: ReadSession) -> CommandOut:
    return CommandOut.of(await uc.get_command(session, actor, command_id))


@router.post("/commands/{command_id}/options")
async def options(
    request: Request, command_id: CommandId, actor: ActorDep, session: WriteSession
) -> dict[str, Any]:
    """WebAuthn options whose challenge is bound to the exact command and stage."""
    return await uc.signing_options(session, actor, _rp(_settings(request)), command_id)


@router.post("/commands/{command_id}/signatures", response_model=CommandOut)
async def sign(
    request: Request,
    command_id: CommandId,
    body: SignatureIn,
    actor: ActorDep,
    session: WriteSession,
) -> CommandOut:
    cmd = await uc.sign(session, actor, _rp(_settings(request)), command_id, body.credential)
    return CommandOut.of(cmd)
