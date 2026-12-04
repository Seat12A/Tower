"""MCP benchmark (``tower mcp bench``): the same claims, a model with and without the
MCP tools, scored on accuracy, citation validity and use of primary sources.

The "with MCP" arm drives the model through a provider-neutral loop: at each step the
model answers a JSON object (call a tool, or give its final answer); tools run in-process
through the same code path as ``/mcp`` (permissions of the benchmark account, quotas,
argument checks). Both arms' citations are checked the same way (``check_citation``).
With ``TOWER_LLM_FAKE=1`` a deterministic fake model only exercises the mechanics: the
real gain can only be measured with model keys.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput
from tower.core.domain.llm import TokenUsage
from tower.core.logging import get_logger
from tower.core.ports.llm import LLMProvider, ProviderResponse

if TYPE_CHECKING:
    from tower.core.config import Settings
    from tower.core.db.database import Database
    from tower.core.domain.security import Actor

log = get_logger(__name__)

VERDICTS = ("exact", "misleading", "false", "unverifiable")
VALID_CITATION = frozenset({"found", "close_match"})
MAX_CITATIONS = 5
RESULT_CHARS = 6000
SAMPLE = Path(__file__).with_name("bench_sample.jsonl")

STEP_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["tool", "final"]},
        "tool": {"type": ["string", "null"]},
        "arguments_json": {
            "type": ["string", "null"],
            "description": "Tool arguments as a JSON object encoded in a string",
        },
        "verdict": {"type": ["string", "null"], "enum": [*VERDICTS, None]},
        "explanation": {"type": ["string", "null"]},
        "citations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"url": {"type": "string"}, "quote": {"type": "string"}},
                "required": ["url", "quote"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["action", "tool", "arguments_json", "verdict", "explanation", "citations"],
    "additionalProperties": False,
}

TASK = (
    "You verify the claim made in a social media post. Answer with one JSON object. "
    "Final answer: action 'final', verdict one of exact, misleading, false, unverifiable "
    "(misleading: true elements presented so as to mislead; unverifiable: no reliable "
    "evidence either way), a short explanation, and citations: the exact passages of the "
    "web pages you rely on (url + verbatim quote), only pages you are sure contain them."
)
WITH_TOOLS = (
    " You may call one tool per step: action 'tool', tool name, arguments_json. The tool "
    "result comes back in the next message. Give your final answer within {steps} steps."
)


@dataclass(frozen=True, slots=True)
class BenchCase:
    id: str
    post_text: str
    expected_verdict: str
    lang: str = "fr"
    post: str | None = None
    """X URL of the post, when Seat 12A knows it (``read_post``)."""


@dataclass(slots=True)
class ArmResult:
    verdict: str | None = None
    correct: bool = False
    explanation: str = ""
    tool_calls: list[str] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    citation_validity: float | None = None
    primary_share: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def load_cases(path: Path, limit: int | None = None) -> list[BenchCase]:
    cases: list[BenchCase] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            raw = json.loads(line)
            case = BenchCase(
                id=str(raw["id"]),
                post_text=str(raw["post_text"]),
                expected_verdict=str(raw["expected_verdict"]),
                lang=str(raw.get("lang", "fr")),
                post=raw.get("post"),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise InvalidInput(f"line {number}: {exc}", code=ec.MCP_BENCH_FAILED) from None
        if case.expected_verdict not in VERDICTS:
            raise InvalidInput(
                f"line {number}: unknown verdict {case.expected_verdict!r}",
                code=ec.MCP_BENCH_FAILED,
            )
        cases.append(case)
        if limit is not None and len(cases) >= limit:
            break
    return cases


class FakeBenchModel:
    """Deterministic model: with tools, calls ``get_method`` (or the first tool) once,
    then answers ``unverifiable`` without citation."""

    name = "fake"

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: Sequence[Mapping[str, str]],
        json_schema: Mapping[str, Any],
        schema_name: str,
        max_output_tokens: int,
        params: Mapping[str, Any],
    ) -> ProviderResponse:
        tools = json.loads(params.get("tools_json", "[]"))
        called = any(m["content"].startswith("<tool_result") for m in messages)
        if tools and not called:
            name = "get_method" if "get_method" in tools else tools[0]
            step = {"action": "tool", "tool": name, "arguments_json": "{}"}
        else:
            step = {"action": "final", "verdict": "unverifiable", "explanation": "fake"}
        out: dict[str, Any] = {
            "action": step["action"],
            "tool": step.get("tool"),
            "arguments_json": step.get("arguments_json"),
            "verdict": step.get("verdict"),
            "explanation": step.get("explanation"),
            "citations": [],
        }
        size = len(system) + sum(len(m["content"]) for m in messages)
        return ProviderResponse(
            output_json=out,
            usage=TokenUsage(input_tokens=size // 4, output_tokens=20),
            request_id="fake-bench",
            stop_reason="end_turn",
        )


def _system(tool_defs: list[dict[str, Any]], steps: int) -> str:
    if not tool_defs:
        return TASK
    from tower.gate.mcp.server import INSTRUCTIONS

    listing = json.dumps(tool_defs, ensure_ascii=False)
    return TASK + WITH_TOOLS.format(steps=steps) + " " + INSTRUCTIONS + "\nTools: " + listing


async def run_arm(
    provider: LLMProvider,
    model: str,
    state: Any,
    actor: Actor,
    case: BenchCase,
    *,
    use_tools: bool,
    max_steps: int,
    max_output_tokens: int = 1500,
) -> ArmResult:
    from tower.gate.mcp.server import call_tool
    from tower.gate.mcp.tools import load_tools, visible_tools

    tools = {t.name: t for t in visible_tools(actor, load_tools().values())} if use_tools else {}
    defs = [
        {"name": t.name, "description": t.description, "inputSchema": t.input_schema}
        for t in tools.values()
    ]
    system = _system(defs, max_steps)
    post = {"text": case.post_text, "lang": case.lang}
    if case.post and use_tools:
        post["url"] = case.post
    messages: list[dict[str, str]] = [
        {"role": "user", "content": "<post>" + json.dumps(post, ensure_ascii=False) + "</post>"}
    ]
    result = ArmResult()
    params = {"tools_json": json.dumps(sorted(tools))}
    for step in range(max_steps if tools else 1):
        last = step == max_steps - 1 or not tools
        if last and tools:
            messages.append({"role": "user", "content": "Give your final answer now."})
        response = await provider.complete(
            model=model,
            system=system,
            messages=messages,
            json_schema=STEP_SCHEMA,
            schema_name="BenchStep",
            max_output_tokens=max_output_tokens,
            params=params,
        )
        result.input_tokens += response.usage.input_tokens
        result.output_tokens += response.usage.output_tokens
        out = response.output_json
        if out.get("action") == "tool" and not last and out.get("tool") in tools:
            name = str(out["tool"])
            try:
                arguments = json.loads(out.get("arguments_json") or "{}")
            except ValueError:
                arguments = None
            result.tool_calls.append(name)
            tool_result = await call_tool(state, actor, tools[name], arguments)
            text = tool_result["content"][0]["text"][:RESULT_CHARS]
            messages.append({"role": "assistant", "content": json.dumps(out, ensure_ascii=False)})
            messages.append(
                {"role": "user", "content": f'<tool_result name="{name}">{text}</tool_result>'}
            )
            continue
        verdict = out.get("verdict")
        result.verdict = verdict if verdict in VERDICTS else None
        result.correct = result.verdict == case.expected_verdict
        result.explanation = str(out.get("explanation") or "")[:1000]
        result.citations = [
            {"url": str(c.get("url", "")), "quote": str(c.get("quote", ""))}
            for c in (out.get("citations") or [])[:MAX_CITATIONS]
            if isinstance(c, dict)
        ]
        break
    return result


async def _is_primary(db: Database, url: str) -> bool:
    from urllib.parse import urlsplit

    from sqlalchemy import select

    from tower.core.domain.factcheck.standing import suffix_standing
    from tower.core.models.factcheck import SourceRegistryEntry

    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    labels = host.split(".")
    candidates = [".".join(labels[i:]) for i in range(len(labels) - 1)]
    if not candidates:
        return False
    async with db.session() as session:
        tiers = (
            await session.scalars(
                select(SourceRegistryEntry.tier).where(SourceRegistryEntry.domain.in_(candidates))
            )
        ).all()
    if tiers:
        return "primary" in tiers
    standing = suffix_standing(host)
    return standing is not None and standing[0] == "primary"


async def score_citations(state: Any, actor: Actor, result: ArmResult) -> None:
    """Check each citation with ``check_citation`` and measure the primary share."""
    from tower.gate.mcp.server import call_tool
    from tower.gate.mcp.tools import load_tools

    if not result.citations:
        return
    tool = load_tools()["check_citation"]
    valid = primary = 0
    for citation in result.citations:
        out = await call_tool(state, actor, tool, citation)
        status = out["structuredContent"].get("status", "error")
        citation["status"] = status
        valid += status in VALID_CITATION
        primary += await _is_primary(state.db, citation["url"])
    result.citation_validity = round(valid / len(result.citations), 3)
    result.primary_share = round(primary / len(result.citations), 3)


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for arm in ("baseline", "mcp"):
        results = [r[arm] for r in rows]
        n = len(results) or 1
        validity = [r["citation_validity"] for r in results if r["citation_validity"] is not None]
        primary = [r["primary_share"] for r in results if r["primary_share"] is not None]
        summary[arm] = {
            "cases": len(results),
            "accuracy": round(sum(r["correct"] for r in results) / n, 3),
            "citation_validity": round(sum(validity) / len(validity), 3) if validity else None,
            "primary_share": round(sum(primary) / len(primary), 3) if primary else None,
            "avg_tool_calls": round(sum(len(r["tool_calls"]) for r in results) / n, 2),
            "errors": sum(r["error"] is not None for r in results),
            "input_tokens": sum(r["input_tokens"] for r in results),
            "output_tokens": sum(r["output_tokens"] for r in results),
        }
    return summary


def markdown(summary: Mapping[str, Mapping[str, Any]], *, model: str, fake: bool) -> str:
    lines = [
        f"# MCP benchmark — model `{model}`" + (" (FAKE model: mechanics only)" if fake else ""),
        "",
        "| Metric | Without MCP | With MCP |",
        "|---|---|---|",
    ]
    for key in (
        "cases",
        "accuracy",
        "citation_validity",
        "primary_share",
        "avg_tool_calls",
        "errors",
        "input_tokens",
        "output_tokens",
    ):
        lines.append(f"| {key} | {summary['baseline'][key]} | {summary['mcp'][key]} |")
    return "\n".join(lines) + "\n"


async def bench_actor(db: Database, settings: Settings, discord_id: int) -> Actor:
    """The benchmark account, with the rights it would have through an OAuth client."""
    from sqlalchemy import select

    from tower.core.domain.security import Actor, to_permission
    from tower.core.models.auth import Account, AccountLink
    from tower.core.usecases import accounts

    async with db.session() as session:
        account = await session.scalar(
            select(Account)
            .join(AccountLink, AccountLink.account_id == Account.id)
            .where(AccountLink.provider == "discord", AccountLink.external_id == discord_id)
        )
        if account is None:
            raise InvalidInput("No account linked to this Discord ID", code=ec.MCP_BENCH_FAILED)
        view = await accounts.account_view(session, account, settings.admin_discord_ids)
    effective = frozenset(q for p in view.effective if (q := to_permission(p)) is not None)
    return Actor.account(
        view.id,
        effective,
        discord_id=view.discord_id,
        is_owner=view.is_owner,
        rank=view.rank,
        channel="oauth",
        client_id="oauth:bench",
    )


async def run_bench(
    settings: Settings,
    *,
    dataset: Path,
    discord_id: int,
    provider_name: str,
    model: str,
    max_steps: int = 6,
    limit: int | None = None,
) -> dict[str, Any]:
    from tower.core.db.database import Database

    cases = load_cases(dataset, limit)
    provider: LLMProvider
    if settings.llm_fake:
        provider, model = FakeBenchModel(), "fake"
    else:
        from tower.core.adapters.factory import build_llm_providers

        providers = build_llm_providers(settings)
        if provider_name not in providers:
            raise InvalidInput(
                f"Provider {provider_name!r} is not configured (API key missing)",
                code=ec.MCP_BENCH_FAILED,
            )
        provider = providers[provider_name]
    db = Database(settings)
    state = SimpleNamespace(db=db, settings=settings)
    rows: list[dict[str, Any]] = []
    try:
        actor = await bench_actor(db, settings, discord_id)
        for case in cases:
            row: dict[str, Any] = {"id": case.id, "expected": case.expected_verdict}
            for arm, use_tools in (("baseline", False), ("mcp", True)):
                try:
                    result = await run_arm(
                        provider,
                        model,
                        state,
                        actor,
                        case,
                        use_tools=use_tools,
                        max_steps=max_steps,
                    )
                    await score_citations(state, actor, result)
                except Exception as exc:
                    from tower.core.errors import capture

                    capture(ec.MCP_BENCH_FAILED, exc, case=case.id, arm=arm)
                    result = ArmResult(error=type(exc).__name__)
                row[arm] = asdict(result)
            rows.append(row)
            log.info("mcp.bench_case", case=case.id)
    finally:
        from tower.gate.mcp.server import close_shared

        await close_shared(state)
        await db.dispose()
    return {
        "model": model,
        "fake": settings.llm_fake,
        "summary": summarize(rows),
        "cases": rows,
    }
