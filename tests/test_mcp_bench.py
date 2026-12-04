"""MCP benchmark mechanics (fake models; the real gain needs model keys)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tower.core.db.database import Database
from tower.core.domain.errors import InvalidInput
from tower.core.domain.llm import TokenUsage
from tower.core.ports.llm import ProviderResponse
from tower.gate.mcp.bench import (
    SAMPLE,
    BenchCase,
    bench_actor,
    load_cases,
    markdown,
    run_arm,
    run_bench,
    score_citations,
)

from .mcp_helpers import mcp_settings, mcp_token
from .test_mcp_citations import FakeFetcher

BENCH = 7301


class ScriptedModel:
    """Calls check_citation once, then answers with a citation."""

    name = "scripted"

    def __init__(self) -> None:
        self.calls = 0

    async def complete(
        self, *, messages: Sequence[Mapping[str, str]], **_: Any
    ) -> ProviderResponse:
        self.calls += 1
        args = {"url": "https://www.legifrance.gouv.fr/x", "quote": "il diminue de 0,1 point"}
        out: dict[str, Any]
        if self.calls == 1:
            out = {"action": "tool", "tool": "check_citation", "arguments_json": json.dumps(args)}
        else:
            assert "<tool_result" in messages[-1]["content"]
            out = {"action": "final", "verdict": "exact", "explanation": "ok", "citations": [args]}
        return ProviderResponse(
            output_json={
                "tool": None,
                "arguments_json": None,
                "verdict": None,
                "citations": [],
                **out,
            },
            usage=TokenUsage(input_tokens=10, output_tokens=5),
            request_id="r",
            stop_reason="end_turn",
        )


def test_load_cases(tmp_path: Path) -> None:
    assert len(load_cases(SAMPLE)) >= 4 and len(load_cases(SAMPLE, limit=2)) == 2
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id": "a", "post_text": "x", "expected_verdict": "maybe"}\n')
    with pytest.raises(InvalidInput):
        load_cases(bad)


async def test_tool_loop_and_citation_scoring(db: Database) -> None:
    settings = mcp_settings()
    await mcp_token(db, BENCH)  # provisions the account
    actor = await bench_actor(db, settings, BENCH)
    state = SimpleNamespace(
        db=db, settings=settings, mcp_shared={"citation_fetcher": FakeFetcher()}
    )
    case = BenchCase(id="c", post_text="Le chômage baisse", expected_verdict="exact")
    result = await run_arm(
        ScriptedModel(),
        "m",
        state,
        actor,
        case,
        use_tools=True,
        max_steps=4,
    )
    assert result.tool_calls == ["check_citation"] and result.correct
    await score_citations(state, actor, result)
    assert (
        result.citation_validity == 1.0 and result.primary_share == 1.0
    )  # gouv.fr: official suffix
    assert result.input_tokens == 20


async def test_run_bench_with_the_fake_model(db: Database) -> None:
    await mcp_token(db, BENCH + 1)
    report = await run_bench(
        mcp_settings(llm_fake=True),
        dataset=SAMPLE,
        discord_id=BENCH + 1,
        provider_name="anthropic",
        model="unused",
        limit=2,
    )
    summary = report["summary"]
    assert report["fake"] and summary["baseline"]["cases"] == 2
    assert summary["mcp"]["avg_tool_calls"] == 1.0 and summary["baseline"]["avg_tool_calls"] == 0
    assert summary["mcp"]["errors"] == 0
    assert "FAKE" in markdown(summary, model=report["model"], fake=True)
