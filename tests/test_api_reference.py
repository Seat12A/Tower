"""docs/api-reference.md is generated from the gate OpenAPI schema: it must be current."""

from __future__ import annotations

from pathlib import Path

from tower.gate.api_doc import render_markdown

ROOT = Path(__file__).resolve().parents[1]


def test_api_reference_is_current() -> None:
    doc = (ROOT / "docs/api-reference.md").read_text()
    assert doc == render_markdown(), (
        "docs/api-reference.md is stale: run tower api reference > docs/api-reference.md"
    )


def test_reference_lists_every_operation() -> None:
    doc = render_markdown()
    assert "### `PUT /v1/discussion/messages/{message_id}/reactions/{emoji}`" in doc
    assert '<a id="schema-messageout"></a>' in doc
    assert "Markdown; `null` when hidden" in doc  # attribute docstrings are described
