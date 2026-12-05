"""check_citation: quotation matching, cache, quota and fetch failures."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import httpx

from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.ports.web import FetchedPage, FetchError
from tower.gate.mcp.citations import find_quote, normalize, page_dates

from .mcp_helpers import call, mcp_client, mcp_token

__all__ = ["mcp_client"]

PAGE = (
    "<html><head><title>Chômage au 3e trimestre</title></head><body><nav>Menu</nav>"
    "<p>Au troisième trimestre 2026, le taux de chômage au sens du BIT s’établit à "
    "7,4 % de la population active en France.</p><p>Il diminue de 0,1 point.</p>"
    "</body></html>"
)


class FakeFetcher:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def fetch(self, url: str) -> FetchedPage:
        self.calls.append(url)
        if "blocked" in url:
            raise FetchError("private", code=ec.WEB_BLOCKED_URL, url=url)
        kind = "application/pdf" if url.endswith(".pdf") else "text/html"
        return FetchedPage(
            url=url,
            final_url=url,
            status=200,
            content_type=kind,
            text="" if kind == "application/pdf" else PAGE,
            sha256="0" * 64,
            fetched_at=datetime.now(UTC),
        )


def _fake(client: httpx.AsyncClient) -> FakeFetcher:
    fetcher = FakeFetcher()
    client._transport.app.state.mcp_shared = {"citation_fetcher": fetcher}  # type: ignore[attr-defined]
    return fetcher


def _url(suffix: str = "") -> str:
    return f"https://www.insee.fr/fr/{uuid.uuid4().hex}{suffix}"


def test_normalize_and_find_quote() -> None:
    assert normalize("L’État « dit »  –  oui !") == "l'état dit - oui!"
    text = "Le taux de chômage s’établit à 7,4 % en France. Il diminue de 0,1 point."
    assert find_quote(text, "le taux de chômage s'établit à 7,4 %").status == "found"
    close = find_quote(text, "le taux de chômage s'établit à 7,4 % de la France")
    assert close.status in {"close_match", "partial"} and close.start >= 0
    assert find_quote(text, "Le chômage explose à 12 % chez les jeunes").status == "not_found"
    assert find_quote(text, "!!!").status == "not_found"


async def test_check_citation_found_cached_and_excerpt(
    mcp_client: httpx.AsyncClient, db: Database
) -> None:
    fetcher = _fake(mcp_client)
    token = await mcp_token(db, 7201)
    url = _url()
    quote = "le taux de chômage au sens du BIT s'établit à 7,4 %"
    first = await call(mcp_client, token, "check_citation", {"url": url, "quote": quote})
    assert first["status"] == "found" and first["domain"] == "insee.fr"
    assert "7,4" in first["excerpt"]["untrusted"] and first["cached"] is False
    assert "Menu" not in first["excerpt"]["untrusted"]
    again = await call(
        mcp_client, token, "check_citation", {"url": url, "quote": "Il diminue de 0,1 point"}
    )
    assert again["status"] == "found" and again["cached"] is True
    assert len(fetcher.calls) == 1
    wrong = await call(
        mcp_client,
        token,
        "check_citation",
        {"url": url, "quote": "le chômage atteint 9 % des actifs"},
    )
    assert wrong["status"] == "not_found" and "excerpt" not in wrong


async def test_check_citation_failures(mcp_client: httpx.AsyncClient, db: Database) -> None:
    _fake(mcp_client)
    token = await mcp_token(db, 7202)
    blocked = await call(
        mcp_client, token, "check_citation", {"url": _url("blocked"), "quote": "anything at all"}
    )
    assert blocked["status"] == "blocked" and blocked["reason"] == ec.WEB_BLOCKED_URL.code
    pdf = await call(
        mcp_client, token, "check_citation", {"url": _url(".pdf"), "quote": "anything at all"}
    )
    assert pdf["status"] == "unreachable" and pdf["reason"] == "unsupported_type"
    bad: dict[str, Any] = await call(
        mcp_client, token, "check_citation", {"url": "ftp://x.test/a", "quote": "anything at all"}
    )
    assert bad["_is_error"] and bad["error"]["code"] == ec.MCP_UNKNOWN_TOOL.code


def test_short_quotes_and_page_dates() -> None:
    page = "Hubo 163.355 llegadas irregulares en total"
    assert find_quote(page, "163.355").status == "found"
    assert find_quote(page, "163.356").status == "not_found"  # no fuzzy match on a figure
    html = (
        '<meta property="article:published_time" content="2026-11-20T08:00:00+01:00">'
        '<script type="application/ld+json">{"dateModified": "2026-11-21T10:00:00Z"}</script>'
    )
    assert page_dates(html) == {
        "published_at": "2026-11-20T08:00:00+01:00",
        "modified_at": "2026-11-21T10:00:00Z",
    }
    assert page_dates("<p>no date</p>") == {"published_at": None, "modified_at": None}


def test_tool_arguments_report_every_problem() -> None:
    import pytest

    from tower.core.domain.errors import InvalidInput
    from tower.gate.mcp.tools import check_arguments, load_tools

    tool = load_tools()["check_verdict_readiness"]
    with pytest.raises(InvalidInput) as info:
        check_arguments(
            tool,
            {
                "case_id": "abcd1234",
                "veracity": "mostly",
                "context_types": ["outdated", "nope"],
                "orientation": {"scope": True, "vibes": True},
            },
        )
    problems = info.value.details["problems"]
    assert isinstance(problems, list) and len(problems) == 3
    assert any("missing_baseline" in p for p in problems)
