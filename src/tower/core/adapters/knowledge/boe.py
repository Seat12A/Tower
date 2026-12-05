"""Spanish consolidated legislation from the BOE open-data API (``boe``).

Primary tier, free, no key. The act is found by its ``BOE-A-…`` id or by title words; when
the text names an article (``artículo 510``), its consolidated text is fetched and the
version in force at ``as_of`` (today by default) is kept.

Verified (2026-12-05) by live calls only (the API documentation PDF was not read):
- ``GET https://www.boe.es/datosabiertos/api/legislacion-consolidada?query=<json>&limit=n``
  with ``Accept: application/json`` answers ``{"status": {"code": "200"}, "data": [...]}``;
  each act has ``identificador`` (``BOE-A-1995-25444``), ``titulo``, ``rango.texto``,
  ``fecha_disposicion``, ``fecha_vigencia``, ``vigencia_agotada`` (``S`` | ``N``),
  ``url_eli`` and ``url_html_consolidada``. The query is an Elasticsearch-like
  ``{"query": {"query_string": {"query": "titulo:(código penal)"}}}``.
- ``GET …/legislacion-consolidada/id/<id>/texto/bloque/a<n>`` (XML) answers
  ``<bloque id="a510" titulo="Artículo 510">`` with one ``<version id_norma fecha_vigencia>``
  per wording, each holding ``<p>`` paragraphs (Criminal Code, article 510: 1995 and 2015
  wordings).
- Licence: reuse of BOE data is free with attribution (Agencia Estatal BOE reuse notice); the
  exact licence text was not read, hence the cautious string below.
CENDOJ (case law) is not covered: it has no API and scraping is excluded (docs/decisions.md).
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from tower.core.adapters.knowledge.http import SourceHttp, cached
from tower.core.adapters.knowledge.safe_xml import UnsafeXml, parse_document, text_of
from tower.core.domain import error_codes as ec
from tower.core.ports.knowledge import (
    Evidence,
    SourceCache,
    SourceCapabilities,
    SourceQuery,
    Tier,
)

__all__ = ["BoeSource", "article_number", "boe_ids", "pick_version", "title_words"]

NAME = "boe"
LICENSE = "BOE open data, free reuse with attribution (Agencia Estatal BOE)"
BASE = "https://www.boe.es/datosabiertos/api/legislacion-consolidada"
MAX_TTL_S = 7 * 86_400
SEARCH_LIMIT = 10
TEXT_CHARS = 2_500
BLOCK_MAX_BYTES = 2_000_000

_ID = re.compile(r"\bBOE-A-\d{4}-\d{1,6}\b")
_ARTICLE = re.compile(r"\b(?:art[íi]culos?|art\.)\s*(\d{1,4}(?:\s?(?:bis|ter|quater))?)", re.I)
_WORD = re.compile(r"[a-z0-9ñ]{4,}")
_STOP = frozenset(
    {
        "ley", "real", "decreto", "articulo", "articulos", "espana", "espanol", "espanola",
        "para", "sobre", "como", "segun", "este", "esta", "todo", "toda", "tiene", "dice",
        "loi", "code", "article", "espagne", "espagnol", "espagnole", "dans", "selon",
    }
)  # fmt: skip
_SAFE_WORD = re.compile(r"^[a-z0-9ñ]+$")


def _fold(value: str) -> str:
    """Lower case without accents, ``ñ`` kept."""
    out = []
    for char in value.lower():
        if char == "ñ":
            out.append(char)
            continue
        decomposed = unicodedata.normalize("NFKD", char)
        out.append("".join(c for c in decomposed if not unicodedata.combining(c)))
    return "".join(out)


def boe_ids(text: str) -> list[str]:
    """``BOE-A-1995-25444`` ids cited in ``text`` (three at most)."""
    return list(dict.fromkeys(_ID.findall(text)))[:3]


def article_number(text: str) -> str | None:
    """``artículo 510`` / ``art. 22 bis`` → block id ``a510`` / ``a22bis``."""
    match = _ARTICLE.search(text)
    if match is None:
        return None
    return "a" + match.group(1).replace(" ", "").lower()


def title_words(text: str) -> list[str]:
    """Distinctive title words of ``text`` (four at most, safe for the query string)."""
    words = [w for w in _WORD.findall(_fold(text)) if w not in _STOP and not w.isdigit()]
    return [w for w in dict.fromkeys(words) if _SAFE_WORD.match(w)][:4]


def _date(raw: str) -> datetime | None:
    try:
        return datetime.strptime(raw[:8], "%Y%m%d").replace(tzinfo=UTC)
    except ValueError:
        return None


def pick_version(versions: Sequence[dict[str, str]], as_of: datetime | None) -> dict[str, str]:
    """The wording in force at ``as_of`` (latest ``fecha_vigencia`` not after it); the
    latest wording when ``as_of`` is ``None`` or precedes every version."""
    ordered = sorted(versions, key=lambda v: v.get("fecha_vigencia", ""))
    if as_of is None:
        return ordered[-1]
    day = as_of.strftime("%Y%m%d")
    before = [v for v in ordered if v.get("fecha_vigencia", "") <= day]
    return before[-1] if before else ordered[0]


def parse_block(body: bytes) -> dict[str, Any]:
    """``texto/bloque`` XML → ``{"title", "versions": [{id_norma, fecha_vigencia, text}]}``."""
    title = ""
    versions: list[dict[str, str]] = []
    for element in parse_document(body, select={"bloque"}, max_bytes=BLOCK_MAX_BYTES):
        title = element.get("titulo", "") or title
        for version in element.iter("version"):
            versions.append(
                {
                    "id_norma": version.get("id_norma", ""),
                    "fecha_vigencia": version.get("fecha_vigencia", ""),
                    "text": text_of(version)[:TEXT_CHARS],
                }
            )
    return {"title": title, "versions": versions}


class BoeSource:
    name = NAME
    capabilities = SourceCapabilities(
        claim_types=frozenset({"legal_text", "procedure"}), jurisdictions=frozenset({"ES"})
    )
    reliability_tier = Tier.PRIMARY
    cost_per_call_usd_micros = 0
    license = LICENSE

    def __init__(
        self,
        *,
        user_agent: str,
        timeout: float,
        cache: SourceCache | None = None,
        cache_ttl_s: int = MAX_TTL_S,
        transport: Any = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._http = SourceHttp(
            NAME, timeout=timeout, user_agent=user_agent, transport=transport, sleep=sleep
        )
        self._cache = cache
        self._ttl = min(cache_ttl_s, MAX_TTL_S)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _search(self, query_string: str) -> list[dict[str, Any]]:
        es_query = json.dumps({"query": {"query_string": {"query": query_string}}})

        async def fetch() -> dict[str, Any]:
            body = await self._http.json_dict(
                "GET",
                BASE,
                params={"query": es_query, "limit": SEARCH_LIMIT},
                headers={"Accept": "application/json"},
            )
            data = body.get("data")
            if data is None:
                data = []
            if not isinstance(data, list):
                raise self._http.fail("boe: unexpected search response", ec.ATL_BAD_RESPONSE)
            keep = ("identificador", "titulo", "fecha_disposicion", "fecha_vigencia")
            acts = []
            for row in data:
                if not isinstance(row, dict) or not row.get("identificador"):
                    continue
                act = {k: str(row.get(k) or "") for k in keep}
                act["rango"] = str((row.get("rango") or {}).get("texto") or "")
                act["agotada"] = str(row.get("vigencia_agotada") or "")
                act["eli"] = str(row.get("url_eli") or "")
                act["html"] = str(row.get("url_html_consolidada") or "")
                acts.append(act)
            return {"acts": acts}

        data = await cached(
            self._cache, NAME, {"op": "search", "q": query_string}, self._ttl, fetch
        )
        return list(data.get("acts") or [])

    async def _block(self, boe_id: str, block: str) -> dict[str, Any]:
        async def fetch() -> dict[str, Any]:
            response = await self._http.request(
                "GET",
                f"{BASE}/id/{boe_id}/texto/bloque/{block}",
                headers={"Accept": "application/xml"},
            )
            try:
                return parse_block(response.content)
            except (UnsafeXml, ValueError) as exc:
                raise self._http.fail("boe: unreadable article XML", ec.ATL_BAD_RESPONSE) from exc

        request = {"op": "block", "id": boe_id, "block": block}
        return await cached(self._cache, NAME, request, self._ttl, fetch)

    async def lookup(self, query: SourceQuery) -> Sequence[Evidence]:
        ids = boe_ids(query.text)
        if ids:
            acts = await self._search("identificador:(" + " OR ".join(ids) + ")")
        else:
            words = title_words(query.text)
            if len(words) < 2:
                return []
            acts = await self._search("titulo:(" + " AND ".join(words) + ")")
        # Acts still in force first, then the shortest title (closest to the words asked).
        acts.sort(key=lambda a: (a.get("agotada") == "S", len(a.get("titulo", ""))))
        acts = acts[: max(1, min(query.limit, 5))]
        block = article_number(query.text)
        out: list[Evidence] = []
        for index, act in enumerate(acts):
            article: dict[str, Any] | None = None
            if block is not None and index == 0:
                article = await self._block(act["identificador"], block)
                if not article.get("versions"):
                    article = None
            out.append(self._evidence(act, block, article, query.as_of))
        return out

    @staticmethod
    def _evidence(
        act: dict[str, str],
        block: str | None,
        article: dict[str, Any] | None,
        as_of: datetime | None,
    ) -> Evidence:
        title = act.get("titulo", "")
        boe_id = act["identificador"]
        url = act.get("html") or f"https://www.boe.es/buscar/act.php?id={boe_id}"
        state = "repealed (vigencia agotada)" if act.get("agotada") == "S" else "in force"
        extra = {
            "boe_id": boe_id,
            "eli": act.get("eli", ""),
            "rank": act.get("rango", ""),
            "state": state,
            "as_of_applied": "no",
        }
        published = _date(act.get("fecha_vigencia", "")) or _date(act.get("fecha_disposicion", ""))
        version = act.get("fecha_vigencia") or None
        stable_id = boe_id
        if article is not None and block is not None:
            chosen = pick_version(article["versions"], as_of)
            text = f"{title} — {article.get('title') or block}: {chosen['text']}"
            stable_id = f"{boe_id}#{block}"
            url = f"{url}#{block}"
            version = chosen.get("fecha_vigencia") or version
            published = _date(chosen.get("fecha_vigencia", "")) or published
            extra.update(
                article=block,
                amended_by=chosen.get("id_norma", ""),
                wordings=str(len(article["versions"])),
                as_of_applied="yes" if as_of is not None else "latest",
            )
        else:
            text = f"{title} ({act.get('rango') or 'act'}, {state}). Metadata only."
        return Evidence(
            source=NAME,
            stable_id=stable_id,
            url=url,
            text=text,
            lang="es",
            license=LICENSE,
            sha256=hashlib.sha256(text.encode()).hexdigest(),
            published_at=published,
            version=version,
            extra=extra,
            title=title,
            publisher="Agencia Estatal Boletín Oficial del Estado",
            tier=Tier.PRIMARY,
        )
