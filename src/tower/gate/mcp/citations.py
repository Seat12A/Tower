"""``check_citation``: does a cited page really contain the quoted passage?

The page is fetched by ``HttpFetcher`` (SSRF protection with DNS pinning, robots.txt,
2 MB cap, no private address), its text cached in ``source_cache`` for
``TOWER_MCP_CITATION_CACHE_S`` (failures for 10 minutes), and the quotation searched
after normalisation (case, Unicode forms, quotes, dashes, spaces). Only a cache miss
spends the ``citations.check`` quota. A PDF is read with pypdf (first pages, imported
only for a PDF); other binary pages are not read.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from tower.core.domain import error_codes as ec
from tower.core.domain.quotas import Quota
from tower.gate.mcp.tools import Tool, ToolContext, register, schema, untrusted

ADAPTER = "mcp_citation"
FAILURE_TTL_S = 600
MAX_TEXT = 300_000
"""Characters of page text kept in the cache."""
MAX_TOKENS = 60_000
EXCERPT_CHARS = 400
CLOSE = 0.85
PARTIAL = 0.5

_TRANSLATE = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "‛": "'",
        "ʼ": "'",
        "`": "'",
        "´": "'",
        "“": '"',
        "”": '"',
        "„": '"',
        "«": '"',
        "»": '"',
        "‐": "-",
        "‑": "-",
        "‒": "-",
        "–": "-",
        "—": "-",
        "−": "-",
        " ": " ",
        " ": " ",
        "…": "...",
    }
)
_TOKEN = re.compile(r"\w+", re.UNICODE)
SHORT_QUOTE = 8
"""Below this length (a figure such as « 163.355 »), only an exact match counts."""
_DATE_KEYS = {
    "published_at": (
        "article:published_time",
        "datePublished",
        "date",
        "dc.date",
        "dcterms.created",
        "pubdate",
        "publish-date",
    ),
    "modified_at": ("article:modified_time", "dateModified", "og:updated_time", "last-modified"),
}
_META = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_ATTR = re.compile(r'([a-zA-Z_:.-]+)\s*=\s*("[^"]*"|\'[^\']*\')')
_JSON_DATE = re.compile(r'"(datePublished|dateModified)"\s*:\s*"([^"]{8,40})"')
_TIME = re.compile(r'<time\b[^>]*datetime\s*=\s*["\']([^"\']{8,40})["\']', re.IGNORECASE)
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_HEAD_CHARS = 200_000


PDF_MAX_PAGES = 80


def _pdf_date(raw: object) -> str | None:
    """``D:20261120083000+01'00'`` → ``2026-11-20T08:30:00``."""
    text = str(raw or "").removeprefix("D:")
    if len(text) < 8 or not text[:8].isdigit():
        return None
    out = f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    if len(text) >= 14 and text[8:14].isdigit():
        out += f"T{text[8:10]}:{text[10:12]}:{text[12:14]}"
    return out


def pdf_text_and_dates(body: bytes) -> tuple[str | None, dict[str, str | None]]:
    """Text of the first pages of a PDF (pypdf, imported only here) and the creation
    and modification dates of its metadata. ``None`` when the PDF cannot be read
    (scanned image, encrypted, malformed)."""
    import io
    import logging

    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    logging.getLogger("pypdf").setLevel(logging.ERROR)  # no warning flood on bad files
    dates: dict[str, str | None] = {"published_at": None, "modified_at": None}
    try:
        reader = PdfReader(io.BytesIO(body))
        if reader.is_encrypted:
            return None, dates
        parts: list[str] = []
        size = 0
        for page in reader.pages[:PDF_MAX_PAGES]:
            chunk = page.extract_text() or ""
            parts.append(chunk)
            size += len(chunk)
            if size >= MAX_TEXT:
                break
        meta: Any = reader.metadata or {}
        dates["published_at"] = _pdf_date(meta.get("/CreationDate"))
        dates["modified_at"] = _pdf_date(meta.get("/ModDate"))
    except (PdfReadError, ValueError, KeyError, TypeError, OSError):
        return None, dates
    text = "\n".join(parts).strip()
    return (text[:MAX_TEXT] or None), dates


def page_dates(html: str) -> dict[str, str | None]:
    """Publication and update dates declared by the page (meta tags, JSON-LD, ``<time>``),
    as written by the site (ISO 8601 prefix only). ``None`` when the page says nothing."""
    head = html[:_HEAD_CHARS]
    found: dict[str, str | None] = {"published_at": None, "modified_at": None}
    for tag in _META.findall(head):
        attrs = {k.lower(): v[1:-1] for k, v in _ATTR.findall(tag)}
        key = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
        value = attrs.get("content", "").strip()
        if not _ISO_DATE.match(value):
            continue
        for field, names in _DATE_KEYS.items():
            if found[field] is None and key in {n.lower() for n in names}:
                found[field] = value[:40]
    for name, value in _JSON_DATE.findall(head):
        field = "published_at" if name == "datePublished" else "modified_at"
        if found[field] is None and _ISO_DATE.match(value):
            found[field] = value[:40]
    if found["published_at"] is None:
        times = _TIME.findall(head)
        if times and _ISO_DATE.match(times[0]):
            found["published_at"] = times[0][:40]
    return found


def normalize(text: str) -> str:
    """Comparable form: NFKC, case folded, apostrophes and dashes unified, double quotes
    and guillemets dropped (often added or removed when quoting), one space between
    words, no space before punctuation."""
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE).casefold()
    text = text.replace('"', " ")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r" ([,.;:!?)\]])", r"\1", text).strip()


@dataclass(frozen=True, slots=True)
class Match:
    status: str
    """``found`` (exact after normalisation), ``close_match``, ``partial``, ``not_found``."""
    score: float
    start: int
    """Character offset of the best match in the page text, -1 when none."""
    end: int


def find_quote(page: str, quote: str) -> Match:
    """Locate ``quote`` in ``page``: exact normalised substring, else the best window of
    page words around the quote's rarest words (bounded work). A short quote (a figure)
    is only searched exactly: a fuzzy match on two words would mean nothing."""
    norm_quote = normalize(quote)
    tokens = list(_TOKEN.finditer(page[:MAX_TEXT]))[:MAX_TOKENS]
    words = [normalize(t.group()) for t in tokens]
    quote_words = [normalize(w) for w in _TOKEN.findall(quote)]
    if not quote_words:
        return Match("not_found", 0.0, -1, -1)
    exact = _exact(page, words, tokens, quote_words, norm_quote)
    if exact is not None:
        return exact
    if len(quote.strip()) < SHORT_QUOTE:
        return Match("not_found", 0.0, -1, -1)
    counts: dict[str, int] = {}
    for w in words:
        counts[w] = counts.get(w, 0) + 1
    anchors = sorted(set(quote_words), key=lambda w: (counts.get(w, 0) or 10**9, -len(w)))[:3]
    size = len(quote_words)
    best = (0.0, -1, -1)
    seen: set[int] = set()
    for anchor in anchors:
        positions = [i for i, w in enumerate(words) if w == anchor][:200]
        for pos in positions:
            lo = max(0, pos - size)
            if lo in seen:
                continue
            seen.add(lo)
            window = words[lo : pos + size]
            matcher = difflib.SequenceMatcher(None, quote_words, window, autojunk=False)
            blocks = matcher.get_matching_blocks()
            matched = sum(b.size for b in blocks)
            score = matched / size
            if score > best[0] and matched:
                first = next(b for b in blocks if b.size)
                last = [b for b in blocks if b.size][-1]
                start = tokens[lo + first.b].start()
                end = tokens[lo + last.b + last.size - 1].end()
                best = (score, start, end)
    score, start, end = best
    status = "close_match" if score >= CLOSE else "partial" if score >= PARTIAL else "not_found"
    if status == "not_found":
        return Match(status, round(score, 2), -1, -1)
    return Match(status, round(score, 2), start, end)


def _exact(
    page: str,
    words: list[str],
    tokens: list[re.Match[str]],
    quote_words: list[str],
    norm_quote: str,
) -> Match | None:
    size = len(quote_words)
    first = quote_words[0]
    for i, w in enumerate(words):
        if w == first and words[i : i + size] == quote_words:
            start, end = tokens[i].start(), tokens[i + size - 1].end()
            # Same words in order; accept when the punctuation also matches.
            if norm_quote.strip("\"' .") in normalize(page[max(0, start - 2) : end + 2]):
                return Match("found", 1.0, start, end)
            return Match("close_match", 0.95, start, end)
    return None


def _excerpt(text: str, start: int, end: int) -> str:
    margin = max(0, (EXCERPT_CHARS - (end - start)) // 2)
    lo, hi = max(0, start - margin), min(len(text), end + margin)
    return ("…" if lo else "") + text[lo:hi].strip() + ("…" if hi < len(text) else "")


async def _page(ctx: ToolContext, url: str) -> dict[str, Any]:
    """Cached page (text or failure); fetches on a miss and spends the quota."""
    from tower.core.adapters.knowledge.atlas import canonical_url
    from tower.core.adapters.knowledge.cache import DbSourceCache
    from tower.core.adapters.knowledge.html_text import extract_text
    from tower.core.ports.web import FetchError
    from tower.core.usecases import quotas

    cache = DbSourceCache(ctx.db)
    request = {"url": canonical_url(url)}
    cached = await cache.get(ADAPTER, request)
    if cached is not None:
        return cached | {"cached": True}
    async with ctx.db.transaction() as session:
        await quotas.consume(session, ctx.actor, Quota.CITATIONS_CHECK)
    fetcher = ctx.shared.get("citation_fetcher")
    if fetcher is None:
        from tower.core.adapters.http_fetcher import HttpFetcher

        fetcher = HttpFetcher(user_agent=ctx.settings.http_user_agent, timeout=10.0)
        ctx.shared["citation_fetcher"] = fetcher
    try:
        page = await fetcher.fetch(url)
    except FetchError as exc:
        failure = {"ok": False, "reason": exc.code.code, "message": exc.code.title}
        await cache.put(ADAPTER, request, failure, ttl_s=FAILURE_TTL_S)
        return failure | {"cached": False}
    if page.status >= 400:
        failure = {"ok": False, "reason": f"http_{page.status}", "message": "HTTP error"}
        await cache.put(ADAPTER, request, failure, ttl_s=FAILURE_TTL_S)
        return failure | {"cached": False}
    pdf_text: str | None = None
    pdf_dates: dict[str, str | None] = {}
    if not page.text and "pdf" in page.content_type and page.body:
        pdf_text, pdf_dates = pdf_text_and_dates(page.body)
    if not page.text and not pdf_text:
        failure = {"ok": False, "reason": "unsupported_type", "message": page.content_type}
        await cache.put(ADAPTER, request, failure, ttl_s=FAILURE_TTL_S)
        return failure | {"cached": False}
    dates: dict[str, str | None] = {"published_at": None, "modified_at": None}
    if pdf_text:
        text, title = pdf_text, None
        dates = pdf_dates
    elif "html" in page.content_type:
        extracted = extract_text(page.text)
        text, title = extracted.text, extracted.title
        dates = page_dates(page.text)
    else:
        text, title = page.text, None
    entry = {
        "ok": True,
        "final_url": page.final_url,
        "title": title,
        "text": text[:MAX_TEXT],
        "sha256": page.sha256,
        "fetched_at": page.fetched_at.isoformat(),
        **dates,
    }
    await cache.put(ADAPTER, request, entry, ttl_s=ctx.settings.mcp_citation_cache_s)
    return entry | {"cached": False}


async def check_citation(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    from tower.core.adapters.knowledge.atlas import registrable_domain

    url: str = args["url"]
    page = await _page(ctx, url)
    if not page.get("ok"):
        blocked = {ec.WEB_BLOCKED_URL.code, ec.WEB_ROBOTS_DISALLOWED.code}
        status = "blocked" if page["reason"] in blocked else "unreachable"
        return {
            "url": url,
            "status": status,
            "reason": page["reason"],
            "detail": page.get("message"),
            "cached": page["cached"],
        }
    text: str = page["text"]
    match = find_quote(text, args["quote"])
    result: dict[str, Any] = {
        "url": url,
        "final_url": page["final_url"],
        "domain": registrable_domain(page["final_url"]),
        "title": untrusted(page.get("title"), source="web page"),
        "status": match.status,
        "score": match.score,
        "published_at": page.get("published_at"),
        "modified_at": page.get("modified_at"),
        "fetched_at": page["fetched_at"],
        "cached": page["cached"],
        "hint": (
            "Check the source's standing with registry_lookup. 'close_match' and 'partial' "
            "mean the page does not say exactly what is quoted: quote the excerpt instead."
        ),
    }
    if match.start >= 0:
        result["excerpt"] = untrusted(_excerpt(text, match.start, match.end), source="web page")
    return result


register(
    Tool(
        name="check_citation",
        title="Check a quotation against its source",
        description=(
            "Fetch a cited web page (public HTTP/HTTPS only) and check whether it really "
            "contains the quoted passage. Returns status 'found' (exact, ignoring case, "
            "typography and spacing), 'close_match' (same words with small differences), "
            "'partial', 'not_found', 'unreachable' or 'blocked', with the matching excerpt. "
            "Use it for every quotation or figure you attribute to a source; a short quote "
            "(a figure alone) only counts when found exactly. Also returns the publication "
            "and update dates the page declares (null if none). PDF documents are read (text "
            "of the first 80 pages; scanned PDFs without text are not)."
        ),
        input_schema=schema(
            {
                "url": {
                    "type": "string",
                    "maxLength": 2000,
                    "pattern": r"^https?://",
                    "description": "Address of the cited page",
                },
                "quote": {
                    "type": "string",
                    "minLength": 2,
                    "maxLength": 1000,
                    "description": "Exact passage attributed to the page",
                },
            },
            ["url", "quote"],
        ),
        handler=check_citation,
        open_world=True,
    )
)
