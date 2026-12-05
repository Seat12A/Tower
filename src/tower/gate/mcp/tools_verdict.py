"""Verdict tools of the MCP server (docs/mcp.md): write the draft verdict of a case,
check it without writing (dry run of the submission), submit it for review, send a whole
dossier in one call, and review a submitted verdict.

Only the case investigator writes and submits; a human reviewer (never the writer) then
reviews it. An editor (``cases:decide``) who reviews can approve and publish in the same
action; otherwise an editor validates it afterwards. Every write goes through its use case
with the signed-in person as actor (permission, audit, events).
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
from tower.gate.mcp.tools import Tool, ToolContext, register, schema, untrusted
from tower.gate.mcp.tools_read import CASE_REF, _cut, _instruction_view, _iso
from tower.gate.mcp.tools_write import EVIDENCE_ITEM

FACT_SHEET_SHOWN = 6000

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
            "check_verdict_readiness first. A reviewer then checks it (an editor reviewing "
            "it publishes in the same action); nothing is published by this tool."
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


# --- submit_dossier ----------------------------------------------------------------------

FRAMING_PROPERTIES: dict[str, dict[str, Any]] = {
    "neutral_claim": {"type": "string", "maxLength": TEXT_MAX},
    "true_if": {"type": "string", "maxLength": TEXT_MAX},
    "false_if": {"type": "string", "maxLength": TEXT_MAX},
    "intuition": {"type": "string", "maxLength": TEXT_MAX},
    "hypotheses": {
        "type": "array",
        "maxItems": 12,
        "items": {"type": "string", "maxLength": TEXT_MAX},
    },
    "reason": {
        "type": "string",
        "maxLength": 2000,
        "description": "Required to change the framing once research started.",
    },
}
_FRAMING_REQUIRED = ("neutral_claim", "true_if", "false_if", "intuition")


def _error(step: str, exc: Exception) -> dict[str, Any]:
    from tower.core.domain.errors import DomainError

    if isinstance(exc, DomainError):
        return {"step": step, "code": exc.code, "message": exc.message, "details": exc.details}
    raise exc


async def _submit_dossier(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Take, frame, add evidence, write the verdict and submit, in one call. Each step is
    its own use case and transaction; the first failing step stops the rest."""
    from tower.core.domain.cases import CaseStatus, normalize_status
    from tower.core.domain.errors import DomainError
    from tower.core.usecases import case_instruction, case_readiness, case_verdicts, cases
    from tower.gate.mcp.tools_write import add_evidence_items

    ref = args["case_id"]
    done: list[str] = []
    out: dict[str, Any] = {"case": ref, "done": done, "error": None}
    step = "take"
    try:
        if args.get("take"):
            async with ctx.db.session() as s:
                status = normalize_status((await cases.get_case(s, ctx.actor, ref)).status)
            if status is CaseStatus.REQUESTED:
                async with ctx.db.transaction() as s:
                    await cases.transition(s, ctx.actor, ref, CaseStatus.INVESTIGATING)
                done.append("take")
        step = "framing"
        framing = args.get("framing")
        if framing is not None:
            missing = [n for n in _FRAMING_REQUIRED if not framing.get(n)]
            if missing:
                out["error"] = {
                    "step": "framing",
                    "message": f"The framing needs: {', '.join(missing)}",
                }
                return out
            async with ctx.db.transaction() as s:
                await case_instruction.set_framing(
                    s,
                    ctx.actor,
                    ref,
                    neutral_claim=framing["neutral_claim"],
                    true_if=framing["true_if"],
                    false_if=framing["false_if"],
                    intuition=framing["intuition"],
                    hypotheses=list(framing.get("hypotheses") or []),
                    reason=framing.get("reason"),
                )
            done.append("framing")
    except DomainError as exc:
        out["error"] = _error(step, exc)
        return out
    if args.get("evidence"):
        results = await add_evidence_items(ctx, ref, args["evidence"])
        out["evidence"] = results
        done.append("evidence")
        if any("error" in r for r in results):
            out["error"] = {"step": "evidence", "message": "Some evidence items failed"}
            return out
    verdict = args.get("verdict")
    if verdict is not None:
        try:
            async with ctx.db.transaction() as s:
                row = await case_verdicts.save_verdict(s, ctx.actor, ref, **_fields(verdict))
            done.append("verdict")
            out["version"] = row.version
        except DomainError as exc:
            out["error"] = _error("verdict", exc)
            return out
    async with ctx.db.session() as s:
        report = await case_readiness.verdict_readiness(s, ctx.actor, ref)
    out.update(
        ready_to_submit=report["ready"],
        blocking=report["blocking"],
        warnings=report["warnings"],
        checklist=report["checklist"],
    )
    if args.get("submit"):
        if not report["ready"]:
            out["error"] = {"step": "submit", "message": "Not submitted: fix the blocking points"}
            return out
        try:
            async with ctx.db.transaction() as s:
                case = await case_verdicts.submit_verdict(s, ctx.actor, ref)
            done.append("submit")
            out["status"] = case.status
        except DomainError as exc:
            out["error"] = _error("submit", exc)
    return out


register(
    Tool(
        name="submit_dossier",
        title="Send a whole case dossier",
        description=(
            "One call for the whole instruction of a case you investigate: take the case "
            "(take=true, if it is still requested), write the framing, add up to 10 evidence "
            "items, save the verdict draft, then submit it for review (submit=true, only if "
            "nothing blocks). Steps run in that order, each on its own; the first failing "
            "step stops the rest and the answer says which steps were done, every problem, "
            "the warnings and the checklist. Leave a part out to keep what is stored. "
            "Evidence is marked as prepared with an AI. A human reviews before anything is "
            "published."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "take": {"type": "boolean"},
                "framing": {
                    "type": "object",
                    "properties": FRAMING_PROPERTIES,
                    "additionalProperties": False,
                },
                "evidence": {"type": "array", "maxItems": 10, "items": EVIDENCE_ITEM},
                "verdict": {
                    "type": "object",
                    "properties": VERDICT_PROPERTIES,
                    "required": list(_REQUIRED),
                    "additionalProperties": False,
                },
                "submit": {"type": "boolean"},
            },
            ["case_id"],
        ),
        handler=_submit_dossier,
        permission=Permission.CASE_REVIEW,
        read_only=False,
    )
)


# --- get_review_dossier ------------------------------------------------------------------


async def _get_review_dossier(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.domain import error_codes as ec
    from tower.core.domain.errors import InvalidInput
    from tower.core.usecases import case_instruction, case_readiness, case_verdicts

    ref = args["case_id"]
    async with ctx.db.session() as s:
        view = await case_verdicts.get_verdict_view(s, ctx.actor, ref)
        row = view.open
        if row is None or row.status != "submitted":
            raise InvalidInput(
                "No submitted verdict to review", code=ec.DOS_NO_VERDICT, case=view.case.short_id
            )
        instruction = _instruction_view(
            await case_instruction.get_instruction(s, ctx.actor, ref), ctx.actor.account_id
        )
        report = await case_readiness.verdict_readiness(s, ctx.actor, ref)
        approved = bool(await case_verdicts.fresh_approvals(s, row))
    writer = case_verdicts.is_writer(ctx.actor, row)
    notes = dict(row.orientation_notes or {})
    return {
        "case": view.case.short_id,
        "status": view.case.status,
        "verdict": {
            "version": row.version,
            "veracity": row.veracity,
            "context_need": row.context_need,
            "context_types": list(row.context_types or []),
            "note": untrusted(row.note, source="case_verdict"),
            "note_lang": row.note_lang,
            "links": list(row.links or [])[:10],
            "certainty": row.certainty,
            "would_change": untrusted(row.would_change, source="case_verdict"),
            "fact_sheet": untrusted(_cut(row.fact_sheet, FACT_SHEET_SHOWN), source="case_verdict"),
            "orientation": dict(row.orientation or {}),
            "orientation_notes": {
                test: untrusted(text, source="case_verdict") for test, text in notes.items()
            },
            "submitted_at": _iso(row.submitted_at),
        },
        "instruction": instruction,
        "warnings": report["warnings"],
        "reviews": [
            {
                "decision": r.decision,
                "best_objection": untrusted(r.best_objection, source="case_review"),
                "objection_answer": untrusted(r.objection_answer, source="case_review"),
                "comment": untrusted(r.comment, source="case_review"),
                "at": _iso(r.created_at),
            }
            for r in view.reviews
            if row.submitted_at is None or r.created_at >= row.submitted_at
        ],
        "you": {
            "can_review": not writer,
            "can_publish": not writer and ctx.actor.can(Permission.CASE_DECIDE),
            "already_approved": approved,
            "premortem_suggested": view.premortem_suggested,
        },
    }


register(
    Tool(
        name="get_review_dossier",
        title="Get a verdict to review",
        description=(
            "The submitted verdict of a case in review, with everything a reviewer needs on "
            "one page: verdict, note, links, fact sheet, the writer's six orientation checks "
            "and written answers, the evidence, the readiness warnings and the reviews "
            "already given on this version. Read get_method step 'review' first: form your "
            "own verdict from get_case (which never shows the proposed verdict) BEFORE "
            "calling this tool."
        ),
        input_schema=schema({"case_id": CASE_REF}, ["case_id"]),
        handler=_get_review_dossier,
        permission=Permission.CASE_REVIEW,
    )
)


# --- review_verdict ----------------------------------------------------------------------


async def _review_verdict(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.usecases import case_verdicts, cases

    async with ctx.db.transaction() as s:
        review = await case_verdicts.review_verdict(
            s,
            ctx.actor,
            args["case_id"],
            decision=args["decision"],
            best_objection=args["best_objection"],
            objection_answer=args.get("objection_answer"),
            orientation=args.get("orientation"),
            confirm_orientation=bool(args.get("confirm_orientation")),
            premortem=args.get("premortem"),
            comment=args.get("comment"),
            publish=bool(args.get("publish")),
            reason=args.get("reason"),
        )
        case = await cases.get_case(s, ctx.actor, args["case_id"])
    return {
        "case": case.short_id,
        "decision": review.decision,
        "status": case.status,
        "published": case.status == "published",
    }


register(
    Tool(
        name="review_verdict",
        title="Review a submitted verdict",
        description=(
            "Give the review of a submitted verdict, as the signed-in person (never the "
            "writer of the verdict). The review is the person's own judgement: show them "
            "your proposed decision, objection and answer, and send it only once they "
            "agree. 'approve' needs the six tests (confirm_orientation=true confirms the "
            "writer's checks and answers at once) and an answer to the best objection; "
            "'request_changes' needs a comment and sends the verdict back to the "
            "investigator. publish=true (editors, cases:decide): approve and publish in one "
            "action, without a separate validation."
        ),
        input_schema=schema(
            {
                "case_id": CASE_REF,
                "decision": {"type": "string", "enum": ["approve", "request_changes"]},
                "best_objection": {
                    "type": "string",
                    "maxLength": TEXT_MAX,
                    "description": "Test 6, written in full: the strongest objection a "
                    "well-informed person disagreeing with the note's apparent orientation "
                    "could make.",
                },
                "objection_answer": {
                    "type": "string",
                    "maxLength": TEXT_MAX,
                    "description": "Why the objection does not change the verdict "
                    "(required to approve).",
                },
                "confirm_orientation": {"type": "boolean"},
                "orientation": VERDICT_PROPERTIES["orientation"],
                "premortem": {"type": "string", "maxLength": TEXT_MAX},
                "comment": {"type": "string", "maxLength": TEXT_MAX},
                "publish": {"type": "boolean"},
                "reason": {"type": "string", "maxLength": 2000},
            },
            ["case_id", "decision", "best_objection"],
        ),
        handler=_review_verdict,
        permission=Permission.CASE_REVIEW,
        read_only=False,
    )
)
