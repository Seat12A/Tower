"""BOE adapter (Spanish consolidated legislation): parsing and lookup on a mock transport."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx

from tower.core.adapters.knowledge.boe import (
    BoeSource,
    article_number,
    boe_ids,
    parse_block,
    pick_version,
    title_words,
)
from tower.core.ports.knowledge import SourceQuery

BLOCK = """<?xml version="1.0" encoding="utf-8"?>
<response><status><code>200</code></status><data>
<bloque id="a510" tipo="precepto" titulo="Artículo 510">
<version id_norma="BOE-A-1995-25444" fecha_publicacion="19951124" fecha_vigencia="19960524">
<p class="articulo">Artículo 510.</p><p class="parrafo">1. Los que provocaren…</p></version>
<version id_norma="BOE-A-2015-3439" fecha_publicacion="20150331" fecha_vigencia="20150701">
<p class="articulo">Artículo 510.</p><p class="parrafo">1. Serán castigados…</p></version>
</bloque></data></response>""".encode()

ACTS = {
    "status": {"code": "200", "text": "ok"},
    "data": [
        {
            "identificador": "BOE-A-1985-25779",
            "titulo": "Ley Orgánica 13/1985, de Código Penal Militar.",
            "rango": {"texto": "Ley Orgánica"},
            "fecha_vigencia": "19860601",
            "vigencia_agotada": "S",
        },
        {
            "identificador": "BOE-A-1995-25444",
            "titulo": "Ley Orgánica 10/1995, de 23 de noviembre, del Código Penal.",
            "rango": {"texto": "Ley Orgánica"},
            "fecha_vigencia": "19960524",
            "vigencia_agotada": "N",
            "url_html_consolidada": "https://www.boe.es/buscar/act.php?id=BOE-A-1995-25444",
        },
    ],
}


def test_text_helpers() -> None:
    assert boe_ids("ver BOE-A-1995-25444 y BOE-A-1995-25444") == ["BOE-A-1995-25444"]
    assert article_number("el artículo 510 del Código Penal") == "a510"
    assert article_number("art. 22 bis") == "a22bis"
    assert article_number("sin artículo") is None
    assert title_words("Ley del Código Penal, artículo 510") == ["codigo", "penal"]


def test_parse_block_and_pick_version() -> None:
    block = parse_block(BLOCK)
    assert block["title"] == "Artículo 510" and len(block["versions"]) == 2
    versions = block["versions"]
    assert pick_version(versions, None)["id_norma"] == "BOE-A-2015-3439"
    old = pick_version(versions, datetime(2010, 1, 1, tzinfo=UTC))
    assert old["id_norma"] == "BOE-A-1995-25444" and "provocaren" in old["text"]
    assert pick_version(versions, datetime(1990, 1, 1, tzinfo=UTC))["fecha_vigencia"] == "19960524"


async def test_lookup_finds_the_act_and_the_article_in_force() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/texto/bloque/a510"):
            return httpx.Response(200, content=BLOCK)
        query = json.loads(request.url.params["query"])
        assert query["query"]["query_string"]["query"] == "titulo:(codigo AND penal)"
        return httpx.Response(200, json=ACTS)

    source = BoeSource(user_agent="t", timeout=5, transport=httpx.MockTransport(handler))
    try:
        found = await source.lookup(
            SourceQuery(
                text="Código Penal artículo 510",
                lang="fr",
                as_of=datetime(2010, 1, 1, tzinfo=UTC),
                limit=2,
            )
        )
        nothing = await source.lookup(SourceQuery(text="vivienda", lang="es"))
    finally:
        await source.aclose()
    assert nothing == []
    first, second = found
    assert first.stable_id == "BOE-A-1995-25444#a510"  # in force first
    assert first.extra["as_of_applied"] == "yes" and first.version == "19960524"
    assert "provocaren" in first.text and first.lang == "es"
    assert second.extra["state"].startswith("repealed") and "Metadata only" in second.text
    assert len(seen) == 2
