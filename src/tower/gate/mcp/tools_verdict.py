"""Verdict tools of the MCP server (docs/mcp.md): write the draft verdict of a case,
check it without writing (dry run of the submission), submit it for review.

Only the case investigator writes and submits; a human reviewer then reviews it and an
editor validates it (``cases:decide``, never available here). Every write goes through
its use case with the signed-in person as actor (permission, audit, events).
"""

from __future__ import annotations

from typing import Any

from tower.core.domain.factcheck.checks import NOTE_MAX_CHARS
from tower.core.domain.factcheck.values import ContextNeed, ContextType
from tower.core.domain.methodology import (
    CERTAINTY_HELP,
    CONTEXT_TYPE_HELP,
    ORIENTATION_HELP,
    TEXT_MAX,
    VERDICTS,
    WOULD_CHANGE_MIN,
    Certainty,
    OrientationTest,
)
from tower.core.domain.security import Permission
from tower.gate.mcp.tools import Tool, ToolContext, register, schema
from tower.gate.mcp.tools_read import CASE_REF

_FIELDS = (
    "veracity",
    "context_need",
    "context_types",
    "note",
    "note_lang",
    "links",
    "fact_sheet",
    "would_change",
    "certainty",
    "orientation",
    "orientation_notes",
)

VERDICT_PROPERTIES: dict[str, dict[str, Any]] = {
    "veracity": {
        "type": "string",
        "enum": [v.value for v in VERDICTS],
        "description": "Exact (true), Misleading, False or Unverifiable.",
    },
    "context_need": {
        "type": "string",
        "enum": [n.value for n in ContextNeed],
        "description": "Allowed by verdict: true → none or useful; misleading → necessary; "
        "false → any; unverifiable → useful or necessary.",
    },
    "context_types": {
        "type": "array",
        "maxItems": 12,
        "items": {"type": "string", "enum": [t.value for t in ContextType]},
        "description": "Mechanisms, required unless context_need is none: "
        + "; ".join(f"{t.value}: {h}" for t, h in CONTEXT_TYPE_HELP.items()),
    },
    "note": {
        "type": "string",
        "maxLength": 4000,
        "description": f"Public note, {NOTE_MAX_CHARS} characters at most, fixed "
        "uncertainty words only.",
    },
    "note_lang": {"type": "string", "minLength": 2, "maxLength": 2},
    "links": {"type": "array", "maxItems": 10, "items": {"type": "string", "maxLength": 2000}},
    "fact_sheet": {"type": "string", "maxLength": 20000},
    "would_change": {
        "type": "string",
        "maxLength": TEXT_MAX,
        "description": f"What would change this verdict ({WOULD_CHANGE_MIN}+ characters).",
    },
    "certainty": {
        "type": "string",
        "enum": [c.value for c in Certainty],
        "description": "; ".join(f"{c.value}: {h}" for c, h in CERTAINTY_HELP.items()),
    },
    "orientation": {
        "type": "object",
        "propertyNames": {"enum": [t.value for t in OrientationTest]},
        "additionalProperties": {"type": "boolean"},
        "description": "The six orientation tests (get_method step 'orientation'), all "
        "true before submission: "
        + " ".join(f"{t.value}: {h}" for t, h in ORIENTATION_HELP.items()),
    },
    "orientation_notes": {
        "type": "object",
        "propertyNames": {"enum": [t.value for t in OrientationTest]},
        "additionalProperties": {"type": "string", "maxLength": 1000},
        "description": "Your short written answer to each test you check (what you looked "
        "at and why the note passes it).",
    },
}
_REQUIRED = ("veracity", "context_need", "note", "note_lang", "would_change", "certainty")


def _fields(args: dict[str, Any]) -> dict[str, Any]:
    out = {name: args[name] for name in _FIELDS if args.get(name) is not None}
    out.setdefault("context_types", [])
    out.setdefault("links", [])
    out.setdefault("orientation", {})
    out.setdefault("orientation_notes", {})
    return out


# --- save_verdict_draft ------------------------------------------------------------------


async def _save_verdict_draft(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import case_readiness, case_verdicts

    async with ctx.db.transaction() as s:
        row = await case_verdicts.save_verdict(s, ctx.actor, args["case_id"], **_fields(args))
        report = await case_readiness.verdict_readiness(s, ctx.actor, args["case_id"])
    return {
        "saved": True,
        "version": row.version,
        "status": row.status,
        "ready_to_submit": report["ready"],
        "blocking": report["blocking"],
        "warnings": report["warnings"],
    }


register(
    Tool(
        name="save_verdict_draft",
        title="Save the verdict draft",
        description=(
            "Write or replace the draft verdict of a case you investigate (this is the "
            "verdict, not a note proposal: use submit_contribution for notes). Every "
            "problem is returned at once. The answer says what still blocks submission."
        ),
        input_schema=schema({"case_id": CASE_REF, **VERDICT_PROPERTIES}, ["case_id", *_REQUIRED]),
        handler=_save_verdict_draft,
        permission=Permission.CASE_REVIEW,
        read_only=False,
    )
)


# --- check_verdict_readiness -------------------------------------------------------------


async def _check_verdict_readiness(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import case_readiness

    draft = _fields(args) if args.get("veracity") is not None else None
    async with ctx.db.session() as s:
        return await case_readiness.verdict_readiness(s, ctx.actor, args["case_id"], draft=draft)


register(
    Tool(
        name="check_verdict_readiness",
        title="Check a verdict before submission",
        description=(
            "Dry run, nothing is written: can this verdict go to review? Checks every "
            "methodology rule at once (allowed values, context coherence, note length), "
            "the six orientation tests, the evidence rule for Exact and False (one primary "
            "or two independent sources), and warns on framing that repeats the claim, a "
            "chronology gap before the post and accepted evidence pointing the other way. "
            "Give verdict fields to check a version before saving it; without them the "
            "stored draft is checked."
        ),
        input_schema=schema({"case_id": CASE_REF, **VERDICT_PROPERTIES}, ["case_id"]),
        handler=_check_verdict_readiness,
        permission=Permission.CASE_REVIEW,
    )
)


# --- submit_verdict ----------------------------------------------------------------------


async def _submit_verdict(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import case_verdicts

    async with ctx.db.transaction() as s:
        case = await case_verdicts.submit_verdict(
            s, ctx.actor, args["case_id"], reason=args.get("reason")
        )
    return {"case": case.short_id, "status": case.status, "submitted": True}


register(
    Tool(
        name="submit_verdict",
        title="Submit the verdict for review",
        description=(
            "Send the saved draft verdict to human review (investigator only). Run "
            "check_verdict_readiness first. A reviewer then checks it and an editor "
            "validates it; nothing is published by this tool."
        ),
        input_schema=schema(
            {"case_id": CASE_REF, "reason": {"type": "string", "maxLength": 2000}}, ["case_id"]
        ),
        handler=_submit_verdict,
        permission=Permission.CASE_REVIEW,
        read_only=False,
    )
)


# --- lint_note ---------------------------------------------------------------------------


async def _lint_note(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.domain.methodology import lint_note

    return lint_note(
        args["note"],
        args["note_lang"],
        certainty=args.get("certainty"),
        veracity=args.get("veracity"),
        links=list(args.get("links") or []),
    )


register(
    Tool(
        name="lint_note",
        title="Check the writing of a note",
        description=(
            "Check a public note before saving it (verdict draft or note proposal); nothing "
            f"is written. Errors: over {NOTE_MAX_CHARS} characters (links not counted), "
            "links that are not http(s). Warnings: vague attributions ('it seems', 'some "
            "say'), uncertainty words off the fixed scale or disagreeing with certainty, "
            "judgements on people, no date, no source link. Wording rules in fr and en."
        ),
        input_schema=schema(
            {
                "note": VERDICT_PROPERTIES["note"],
                "note_lang": VERDICT_PROPERTIES["note_lang"],
                "certainty": VERDICT_PROPERTIES["certainty"],
                "veracity": VERDICT_PROPERTIES["veracity"],
                "links": VERDICT_PROPERTIES["links"],
            },
            ["note", "note_lang"],
        ),
        handler=_lint_note,
    )
)
