"""Write tools of the MCP server (docs/mcp.md).

Every write goes through its use case with the signed-in person as actor (permission
check, audit, events). Whatever an agent sends is flagged as prepared with an AI and
reviewed by the team; no tool ever writes a verdict.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from tower.core.domain import error_codes as ec
from tower.core.domain.discussions import MAX_BODY, MAX_URL, MessageKind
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
            kind=args["kind"],
            body=args["body"],
            lang=args["lang"],
            source_url=args.get("source_url"),
            parent_id=args.get("parent_id"),
            ai_assisted=True,
        )
        return {
            "id": str(row.public_id),
            "kind": row.kind,
            "created_at": row.created_at.isoformat(),
            "ai_assisted": True,
        }


register(
    Tool(
        name="post_discussion_message",
        title="Post a discussion message",
        description=(
            "Post a message in a case's public discussion, under the signed-in person's "
            "name and marked as AI-assisted. Kinds: question, refutes (evidence against the "
            "claim), supports (evidence for it), method_objection, correction_request, "
            "comment. Give a source_url for evidence. Slow mode and quotas apply."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "kind": {"type": "string", "enum": [k.value for k in MessageKind]},
                "body": {"type": "string", "minLength": 1, "maxLength": MAX_BODY},
                "lang": {"type": "string", "pattern": "^[a-z]{2}$"},
                "parent_id": {"type": "string", "maxLength": 36},
                "source_url": {"type": "string", "maxLength": MAX_URL},
            },
            ["case_id", "kind", "body", "lang"],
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
            "Queue a fact-check of an X post (URL or numeric id): Seat 12A reads and "
            "investigates it. Use it when read_post says the post is unknown. Returns "
            "accepted, and duplicate=true if it was already queued."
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
