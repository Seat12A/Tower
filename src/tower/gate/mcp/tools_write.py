"""Write tools of the MCP server (docs/mcp.md).

Every write goes through its use case with the signed-in person as actor (permission
check, audit, events). Whatever an agent sends is flagged as prepared with an AI and
reviewed by the team. The verdict tools are in ``tools_verdict``.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from tower.core.domain import error_codes as ec
from tower.core.domain.discussions import MAX_BODY
from tower.core.domain.errors import InvalidInput
from tower.core.domain.methodology import TEXT_MAX, EvidenceSide, SourceRank
from tower.core.domain.security import Permission
from tower.gate.mcp.tools import Tool, ToolContext, register, schema
from tower.gate.mcp.tools_read import CASE_REF, parse_post_ref

# --- post_discussion_message -------------------------------------------------------------


async def _post_discussion_message(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import discussions

    async with ctx.db.transaction() as s:
        row = await discussions.post_message(
            s,
            ctx.actor,
            args["case_id"],
            body=args["body"],
            lang=args["lang"],
            parent_id=args.get("parent_id"),
            ai_assisted=True,
        )
        return {
            "id": str(row.public_id),
            "created_at": row.created_at.isoformat(),
            "ai_assisted": True,
        }


register(
    Tool(
        name="post_discussion_message",
        title="Post a discussion message",
        description=(
            "Post a message in a case's public discussion, under the signed-in person's "
            "name and marked as AI-assisted. Markdown; mention a case with <#short_id>. "
            "Give parent_id to reply. Refused when the discussion is closed; quotas apply."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "body": {"type": "string", "minLength": 1, "maxLength": MAX_BODY},
                "lang": {"type": "string", "pattern": "^[a-z]{2}$"},
                "parent_id": {"type": "string", "maxLength": 36},
            },
            ["case_id", "body", "lang"],
        ),
        handler=_post_discussion_message,
        permission=Permission.DISCUSSIONS_POST,
        read_only=False,
    )
)


# --- request_factcheck -------------------------------------------------------------------


async def _request_factcheck(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import drafts

    platform, external_id = parse_post_ref(args["post"])
    async with ctx.db.transaction() as s:
        result = await drafts.request_factcheck(
            s, ctx.actor, platform=platform, external_id=external_id
        )
    return {
        "platform": result.platform,
        "external_id": result.external_id,
        "accepted": True,
        "duplicate": result.duplicate,
    }


register(
    Tool(
        name="request_factcheck",
        title="Request a fact-check",
        description=(
            "Queue a fact-check of an X post (URL or numeric id): Seat 12A reads it and "
            "extracts its claims (no automatic AI verdict). Use it when read_post says the "
            "post is unknown. Returns accepted, and duplicate=true if it was already queued."
        ),
        input_schema=schema(
            {"post": {"type": "string", "minLength": 1, "maxLength": 300}}, ["post"]
        ),
        handler=_request_factcheck,
        permission=Permission.FACTCHECK_AI_REQUEST,
        read_only=False,
    )
)


# --- submit_contribution -----------------------------------------------------------------

_EVIDENCE_REQUIRED = ("side", "summary", "source_rank")
_NOTE_REQUIRED = ("text", "lang")


def _require(args: dict[str, Any], names: tuple[str, ...], kind: str) -> None:
    missing = [n for n in names if not args.get(n)]
    if missing:
        raise InvalidInput(
            f"A contribution of type '{kind}' needs: {', '.join(names)}",
            code=ec.DOS_BAD_EVIDENCE,
            missing=", ".join(missing),
        )


def _source_date(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InvalidInput(
            "source_date must be YYYY-MM-DD", code=ec.DOS_BAD_EVIDENCE, field="source_date"
        ) from None


async def _submit_contribution(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import case_instruction

    kind = args["type"]
    # ai_assisted is forced: a contribution sent through MCP is always prepared with an AI.
    async with ctx.db.transaction() as s:
        if kind == "evidence":
            _require(args, _EVIDENCE_REQUIRED, kind)
            evidence = await case_instruction.add_evidence(
                s,
                ctx.actor,
                args["case_id"],
                side=args["side"],
                summary=args["summary"],
                source_rank=args["source_rank"],
                url=args.get("url"),
                quote=args.get("quote"),
                origin=args.get("origin"),
                competent=args.get("competent", True),
                stakeholder=args.get("stakeholder", False),
                discriminating=args.get("discriminating", True),
                source_date=_source_date(args.get("source_date")),
                conflict_of_interest=args.get("conflict_of_interest"),
                ai_assisted=True,
            )
            return {
                "type": kind,
                "id": str(evidence.public_id),
                "status": evidence.status,
                "ai_assisted": evidence.ai_assisted,
            }
        _require(args, _NOTE_REQUIRED, kind)
        note = await case_instruction.propose_note(
            s,
            ctx.actor,
            args["case_id"],
            text=args["text"],
            lang=args["lang"],
            links=args.get("links", []),
            conflict_of_interest=args.get("conflict_of_interest"),
            ai_assisted=True,
        )
        return {
            "type": kind,
            "id": str(note.public_id),
            "status": note.status,
            "ai_assisted": note.ai_assisted,
        }


register(
    Tool(
        name="submit_contribution",
        title="Submit a contribution to a case",
        description=(
            "Contribute to an open case instruction, as the signed-in person: type "
            "'evidence' (side refutes|supports, summary, source_rank, url, quote, "
            "source_date) or type 'note' (a proposed public context note: text of 280 "
            "characters at most, lang, links). Always marked as prepared with an AI and "
            "reviewed by the investigator. It is never a verdict. Cite primary sources "
            "and say if you have a conflict of interest."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "type": {"type": "string", "enum": ["evidence", "note"]},
                "side": {"type": "string", "enum": [e.value for e in EvidenceSide]},
                "summary": {"type": "string", "maxLength": TEXT_MAX},
                "source_rank": {"type": "string", "enum": [r.value for r in SourceRank]},
                "url": {"type": "string", "maxLength": 2000},
                "quote": {"type": "string", "maxLength": TEXT_MAX},
                "origin": {"type": "string", "maxLength": 200},
                "competent": {"type": "boolean"},
                "stakeholder": {"type": "boolean"},
                "discriminating": {"type": "boolean"},
                "source_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
                "text": {"type": "string", "maxLength": TEXT_MAX},
                "lang": {"type": "string", "pattern": "^[a-z]{2}$"},
                "links": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 2000},
                    "maxItems": 10,
                },
                "conflict_of_interest": {"type": "string", "maxLength": TEXT_MAX},
            },
            ["case_id", "type"],
        ),
        handler=_submit_contribution,
        permission=Permission.CASE_CONTRIBUTE,
        read_only=False,
    )
)


# --- add_evidence_batch ------------------------------------------------------------------

EVIDENCE_ITEM: dict[str, Any] = {
    "type": "object",
    "properties": {
        "side": {"type": "string", "enum": [e.value for e in EvidenceSide]},
        "summary": {"type": "string", "maxLength": TEXT_MAX},
        "source_rank": {"type": "string", "enum": [r.value for r in SourceRank]},
        "url": {"type": "string", "maxLength": 2000},
        "quote": {"type": "string", "maxLength": TEXT_MAX},
        "origin": {"type": "string", "maxLength": 200},
        "competent": {"type": "boolean"},
        "stakeholder": {"type": "boolean"},
        "discriminating": {"type": "boolean"},
        "source_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
        "conflict_of_interest": {"type": "string", "maxLength": TEXT_MAX},
    },
    "required": list(_EVIDENCE_REQUIRED),
    "additionalProperties": False,
}
BATCH_MAX = 10


async def add_evidence_items(
    ctx: ToolContext, case_id: str, items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Add each evidence item in its own transaction (one failing never undoes the
    others): the id and status, or the error, of every item."""
    from tower.core.domain.errors import DomainError
    from tower.core.usecases import case_instruction

    results: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        try:
            async with ctx.db.transaction() as s:
                row = await case_instruction.add_evidence(
                    s,
                    ctx.actor,
                    case_id,
                    side=item["side"],
                    summary=item["summary"],
                    source_rank=item["source_rank"],
                    url=item.get("url"),
                    quote=item.get("quote"),
                    origin=item.get("origin"),
                    competent=item.get("competent", True),
                    stakeholder=item.get("stakeholder", False),
                    discriminating=item.get("discriminating", True),
                    source_date=_source_date(item.get("source_date")),
                    conflict_of_interest=item.get("conflict_of_interest"),
                    ai_assisted=True,
                )
            results.append({"index": index, "id": str(row.public_id), "status": row.status})
        except DomainError as exc:
            results.append({"index": index, "error": {"code": exc.code, "message": exc.message}})
    return results


async def _add_evidence_batch(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    results = await add_evidence_items(ctx, args["case_id"], args["items"])
    return {
        "added": sum("id" in r for r in results),
        "failed": sum("error" in r for r in results),
        "results": results,
    }


register(
    Tool(
        name="add_evidence_batch",
        title="Add several evidence items",
        description=(
            f"Add up to {BATCH_MAX} evidence items to a case in one call (same fields as "
            "submit_contribution type 'evidence'). Each item is added on its own: the "
            "result lists the id or the error of every item. Marked as prepared with an AI."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "items": {"type": "array", "maxItems": BATCH_MAX, "items": EVIDENCE_ITEM},
            },
            ["case_id", "items"],
        ),
        handler=_add_evidence_batch,
        permission=Permission.CASE_CONTRIBUTE,
        read_only=False,
    )
)


# --- edit_contribution / withdraw_contribution -------------------------------------------

_EDITABLE_EVIDENCE = (
    "side",
    "summary",
    "source_rank",
    "url",
    "quote",
    "origin",
    "competent",
    "stakeholder",
    "discriminating",
    "source_date",
    "conflict_of_interest",
)


def _contribution_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise InvalidInput(
            "id is the contribution id given by get_case", code=ec.DOS_BAD_EVIDENCE
        ) from None


async def _edit_contribution(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import case_instruction

    public_id = _contribution_id(args["id"])
    async with ctx.db.transaction() as s:
        if args["type"] == "evidence":
            changes = {k: args[k] for k in _EDITABLE_EVIDENCE if k in args}
            if "source_date" in changes:
                changes["source_date"] = _source_date(changes["source_date"])
            evidence = await case_instruction.edit_evidence(
                s, ctx.actor, args["case_id"], public_id, changes=changes
            )
            return {"type": "evidence", "id": str(evidence.public_id), "status": evidence.status}
        note = await case_instruction.edit_note(
            s, ctx.actor, args["case_id"], public_id, text=args.get("text"), links=args.get("links")
        )
        return {"type": "note", "id": str(note.public_id), "status": note.status}


register(
    Tool(
        name="edit_contribution",
        title="Edit your own contribution",
        description=(
            "Correct one of YOUR contributions to a case (ids and 'mine' in get_case): "
            "type 'evidence' with the fields to change (summary, quote, url, source_date, "
            "side, source_rank...), or type 'note' with text and/or links. An accepted "
            "contribution goes back to review unless you are the investigator."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "type": {"type": "string", "enum": ["evidence", "note"]},
                "id": {"type": "string", "minLength": 32, "maxLength": 36},
                **{k: v for k, v in EVIDENCE_ITEM["properties"].items()},
                "text": {"type": "string", "maxLength": TEXT_MAX},
                "links": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 2000},
                    "maxItems": 10,
                },
            },
            ["case_id", "type", "id"],
        ),
        handler=_edit_contribution,
        permission=Permission.CASE_CONTRIBUTE,
        read_only=False,
        destructive=True,
    )
)


async def _withdraw_contribution(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import case_instruction

    public_id = _contribution_id(args["id"])
    async with ctx.db.transaction() as s:
        if args["type"] == "evidence":
            row: Any = await case_instruction.withdraw_evidence(
                s, ctx.actor, args["case_id"], public_id, reason=args.get("reason")
            )
        else:
            row = await case_instruction.withdraw_note(
                s, ctx.actor, args["case_id"], public_id, reason=args.get("reason")
            )
    return {"type": args["type"], "id": str(row.public_id), "status": row.status}


register(
    Tool(
        name="withdraw_contribution",
        title="Withdraw your own contribution",
        description=(
            "Withdraw one of YOUR contributions (evidence or note proposal), for example "
            "when the verdict changed and it no longer holds. It is kept in the case, "
            "marked as withdrawn by its contributor."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "type": {"type": "string", "enum": ["evidence", "note"]},
                "id": {"type": "string", "minLength": 32, "maxLength": 36},
                "reason": {"type": "string", "maxLength": 1900},
            },
            ["case_id", "type", "id"],
        ),
        handler=_withdraw_contribution,
        permission=Permission.CASE_CONTRIBUTE,
        read_only=False,
        destructive=True,
    )
)
