"""Streamable HTTP binding of the MCP server (``POST /mcp``), dual-era and stateless.

- Modern revision ``2026-07-28``: every request carries its protocol version in
  ``params._meta``; the ``MCP-Protocol-Version``, ``Mcp-Method`` and ``Mcp-Name`` headers
  must mirror the body (``-32020`` HeaderMismatch otherwise); ``server/discover``.
- Legacy revisions (``2025-11-25``, ``2025-06-18``, ``2025-03-26``): ``initialize``
  handshake, answered statelessly (no ``Mcp-Session-Id`` is minted).

Every request needs an OAuth access token issued for ``{TOWER_PUBLIC_URL}/mcp``; critical
permissions are never usable through it. Responses are single JSON objects (no SSE).
"""

from __future__ import annotations

import base64
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from tower import __version__
from tower.core.auth.secrets import ACCESS_PREFIX
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import DomainError
from tower.core.domain.quotas import Quota
from tower.core.domain.security import Actor
from tower.core.errors import capture
from tower.core.logging import get_logger
from tower.gate.mcp.tools import (
    UNTRUSTED_NOTICE,
    VERDICT_NOTICE,
    Tool,
    ToolContext,
    check_arguments,
    load_tools,
    visible_tools,
)

log = get_logger(__name__)

MODERN_VERSIONS = ("2026-07-28",)
LEGACY_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
SUPPORTED_VERSIONS = MODERN_VERSIONS + LEGACY_VERSIONS
_LEGACY_DEFAULT = "2025-03-26"
"""Version assumed for a legacy request without the protocol version header."""

META_VERSION = "io.modelcontextprotocol/protocolVersion"
SERVER_INFO = {"name": "seat12a-tower", "title": "Seat 12A", "version": __version__}
LIST_TTL_MS = 300_000

INSTRUCTIONS = (
    "Seat 12A is a French-speaking fact-checking service. Use these tools to verify a "
    "claim: read the exact post, look for existing Seat 12A verdicts on the same claim, "
    "follow the method (get_method), use primary sources (atlas_lookup, registry_lookup) "
    "and check every quotation you rely on (check_citation). "
    + VERDICT_NOTICE
    + " "
    + UNTRUSTED_NOTICE
    + " Contributions you send are attached to the signed-in person and marked as "
    "prepared with an AI; the team reviews them."
)

# JSON-RPC and MCP error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
HEADER_MISMATCH = -32020
UNSUPPORTED_VERSION = -32022

router = APIRouter(include_in_schema=False)


def _error(status: int, rpc_id: Any, code: int, message: str, data: Any = None) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    body: dict[str, Any] = {"jsonrpc": "2.0", "error": error}
    if rpc_id is not None:
        body["id"] = rpc_id
    return JSONResponse(body, status_code=status)


def _issuer(request: Request) -> str:
    return str(request.app.state.settings.public_url).rstrip("/")


def _unauthorized(request: Request, description: str) -> JSONResponse:
    metadata = f"{_issuer(request)}/.well-known/oauth-protected-resource/mcp"
    response = _error(401, None, INVALID_REQUEST, description)
    response.headers["WWW-Authenticate"] = (
        f'Bearer resource_metadata="{metadata}", error="invalid_token", scope="tower"'
    )
    return response


def _origin_allowed(request: Request) -> bool:
    origin = request.headers.get("origin")
    if origin is None:
        return True
    settings = request.app.state.settings
    allowed = set(settings.web_origin_set)
    allowed |= {
        o.strip().rstrip("/").lower() for o in settings.mcp_allowed_origins.split(",") if o.strip()
    }
    return origin.rstrip("/").lower() in allowed


async def _actor(request: Request) -> Actor | JSONResponse:
    scheme, _, token = (request.headers.get("authorization") or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token.startswith(ACCESS_PREFIX):
        return _unauthorized(request, "An OAuth access token for this MCP server is required")
    audience = frozenset({f"{_issuer(request)}/mcp"})
    try:
        actor: Actor = await request.app.state.resolver.resolve_access_token(token, audience)
    except DomainError as exc:
        if exc.http_status == 401:
            return _unauthorized(request, "Access token invalid or expired")
        return _error(403, None, INVALID_REQUEST, exc.message, {"code": exc.code})
    return actor


def _decode_header(value: str) -> str:
    if value.startswith("=?base64?") and value.endswith("?="):
        try:
            return base64.b64decode(value[9:-2], validate=True).decode("utf-8")
        except ValueError:
            return "\x00invalid"
    return value


def _check_modern_headers(request: Request, method: str, params: dict[str, Any]) -> str | None:
    """Header/body mismatch message, or None when the mirrored headers are right."""
    version = params["_meta"].get(META_VERSION)
    if request.headers.get("mcp-protocol-version") != version:
        return "MCP-Protocol-Version header does not match the body"
    if request.headers.get("mcp-method") != method:
        return "Mcp-Method header does not match the body"
    if method == "tools/call":
        name = request.headers.get("mcp-name")
        if name is None or _decode_header(name) != params.get("name"):
            return "Mcp-Name header does not match the body"
    return None


@router.get("/mcp")
@router.delete("/mcp")
async def mcp_other_methods() -> Response:
    """No standalone stream and no protocol session (revision 2026-07-28)."""
    return Response(status_code=405, headers={"Allow": "POST"})


@router.post("/mcp")
async def mcp_endpoint(request: Request) -> Response:
    if not _origin_allowed(request):
        log.warning("mcp.bad_origin", code=ec.MCP_BAD_ORIGIN.code)
        return _error(403, None, INVALID_REQUEST, "Origin not allowed")
    actor = await _actor(request)
    if isinstance(actor, JSONResponse):
        return actor
    try:
        import orjson

        message = orjson.loads(await request.body())
    except ValueError:
        return _error(400, None, PARSE_ERROR, "Parse error")
    if (
        not isinstance(message, dict)
        or message.get("jsonrpc") != "2.0"
        or not isinstance(message.get("method"), str)
    ):
        return _error(400, None, INVALID_REQUEST, "A single JSON-RPC request is expected")
    method: str = message["method"]
    if "id" not in message:
        return Response(status_code=202)  # notifications (initialized, cancelled…)
    rpc_id = message["id"]
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return _error(400, rpc_id, INVALID_PARAMS, "params must be an object")
    meta = params.get("_meta")
    modern = isinstance(meta, dict) and META_VERSION in meta
    if modern:
        version = meta[META_VERSION]  # type: ignore[index]
        if version not in MODERN_VERSIONS:
            return _error(
                400,
                rpc_id,
                UNSUPPORTED_VERSION,
                "Unsupported protocol version",
                {"supported": list(SUPPORTED_VERSIONS), "requested": str(version)},
            )
        mismatch = _check_modern_headers(request, method, params)
        if mismatch is not None:
            return _error(400, rpc_id, HEADER_MISMATCH, f"Header mismatch: {mismatch}")
    elif method != "initialize":
        header = request.headers.get("mcp-protocol-version", _LEGACY_DEFAULT)
        if header not in LEGACY_VERSIONS:
            return _error(
                400,
                rpc_id,
                UNSUPPORTED_VERSION,
                "Unsupported protocol version",
                {"supported": list(SUPPORTED_VERSIONS), "requested": header},
            )
    result = await _dispatch(request, actor, method, params, modern=modern)
    if result is None:
        return _error(404 if modern else 200, rpc_id, METHOD_NOT_FOUND, "Method not found")
    if isinstance(result, JSONResponse):
        body = result.body
        import orjson

        payload = orjson.loads(body)
        payload["id"] = rpc_id
        return JSONResponse(payload, status_code=result.status_code)
    if modern:
        result.setdefault("resultType", "complete")
        result.setdefault("_meta", {})["io.modelcontextprotocol/serverInfo"] = SERVER_INFO
    return JSONResponse({"jsonrpc": "2.0", "id": rpc_id, "result": result})


async def _dispatch(
    request: Request, actor: Actor, method: str, params: dict[str, Any], *, modern: bool
) -> dict[str, Any] | JSONResponse | None:
    tools = load_tools()
    if method == "ping":
        return {}
    if method == "server/discover":
        return {
            "supportedVersions": list(SUPPORTED_VERSIONS),
            "capabilities": {"tools": {}},
            "instructions": INSTRUCTIONS,
            "ttlMs": LIST_TTL_MS,
            "cacheScope": "public",
        }
    if method == "initialize" and not modern:
        requested = params.get("protocolVersion")
        version = requested if requested in LEGACY_VERSIONS else LEGACY_VERSIONS[0]
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": INSTRUCTIONS,
        }
    if method == "tools/list":
        result: dict[str, Any] = {
            "tools": [t.definition() for t in visible_tools(actor, tools.values())]
        }
        if modern:
            result |= {"ttlMs": LIST_TTL_MS, "cacheScope": "private"}
        return result
    if method == "tools/call":
        name = params.get("name")
        tool = tools.get(name) if isinstance(name, str) else None
        if tool is None or tool not in visible_tools(actor, [tool]):
            return _error(200, None, INVALID_PARAMS, f"Unknown tool: {name}")
        return await call_tool(
            request.app.state, actor, tool, params.get("arguments"), request=request
        )
    return None


def _tool_error(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    import orjson

    error = {"code": code, "message": message, "details": details or {}}
    return {
        "content": [{"type": "text", "text": orjson.dumps({"error": error}).decode()}],
        "structuredContent": {"error": error},
        "isError": True,
    }


async def close_shared(state: Any) -> None:
    """Close the HTTP clients the tools opened (gate shutdown)."""
    for value in (getattr(state, "mcp_shared", None) or {}).values():
        if hasattr(value, "aclose"):
            await value.aclose()


async def call_tool(
    state: Any, actor: Actor, tool: Tool, arguments: Any, *, request: Any = None
) -> dict[str, Any]:
    """Run a tool for ``actor``: quota ``mcp.calls``, argument checks, error mapping."""
    import orjson

    from tower.core.usecases import quotas

    started = time.monotonic()
    shared: dict[str, Any] | None = getattr(state, "mcp_shared", None)
    if shared is None:
        shared = {}
        state.mcp_shared = shared
    ctx = ToolContext(actor=actor, db=state.db, settings=state.settings, shared=shared)
    if request is not None:
        ctx.app = request.app
        ctx.client = (request.client.host, request.client.port) if request.client else None
        ctx.forwarded_for = request.headers.get("x-forwarded-for")
    try:
        args = check_arguments(tool, arguments)
        async with ctx.db.transaction() as session:
            await quotas.consume(session, actor, Quota.MCP_CALLS)
        output = await tool.handler(ctx, args)
    except DomainError as exc:
        log.info("mcp.tool_refused", tool=tool.name, code=exc.code)
        return _tool_error(exc.code, exc.message, {k: str(v) for k, v in exc.details.items()})
    except Exception as exc:
        error_id = capture(ec.MCP_TOOL_FAILED, exc, tool=tool.name)
        return _tool_error(
            ec.MCP_TOOL_FAILED.code, "The tool failed unexpectedly", {"error_id": error_id}
        )
    log.info(
        "mcp.tool_called", tool=tool.name, duration_ms=int((time.monotonic() - started) * 1000)
    )
    return {
        "content": [{"type": "text", "text": orjson.dumps(output).decode()}],
        "structuredContent": output,
    }
