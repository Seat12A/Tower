"""Markdown reference of the HTTP API, generated from the gate OpenAPI schema.

``tower api reference > docs/api-reference.md`` (a test fails when the page is stale).
Every endpoint with its parameters, body and response fields, then every schema once.
"""

from __future__ import annotations

import re
from typing import Any

from tower.core.config import Settings

__all__ = ["render_markdown"]

_COMMON_HEADERS = {"authorization", "x-acting-discord-id", "x-organization-token"}
_PERMISSION = re.compile(r"``([a-z_]+:[a-z_]+)``")


def _anchor(name: str) -> str:
    return "schema-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _ref_name(ref: str) -> str:
    return ref.rsplit("/", 1)[-1]


def _cell(text: str) -> str:
    """Text safe for a table cell (one line, pipes escaped, RST quotes as Markdown)."""
    flat = " ".join(text.split()).replace("|", "\\|")
    return flat.replace("``", "`")


def _type(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        name = _ref_name(schema["$ref"])
        return f"[{name}](#{_anchor(name)})"
    if "allOf" in schema and len(schema["allOf"]) == 1:
        return _type(schema["allOf"][0])
    for key in ("anyOf", "oneOf"):
        if key in schema:
            parts = [_type(s) for s in schema[key]]
            return " \\| ".join(dict.fromkeys(parts))
    if "enum" in schema:
        return " \\| ".join(f'`"{v}"`' if isinstance(v, str) else f"`{v}`" for v in schema["enum"])
    if "const" in schema:
        return f'`"{schema["const"]}"`'
    kind = schema.get("type")
    if kind == "array":
        return f"list[{_type(schema.get('items', {}))}]"
    if kind == "object":
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict) and extra:
            return f"dict[string, {_type(extra)}]"
        return "object"
    if kind is None:
        return "any"
    fmt = schema.get("format")
    return f"{kind} ({fmt})" if fmt else str(kind)


def _constraints(schema: dict[str, Any]) -> str:
    out = []
    for key, label in (
        ("minLength", "min. length"),
        ("maxLength", "max. length"),
        ("minimum", "≥"),
        ("exclusiveMinimum", ">"),
        ("maximum", "≤"),
        ("exclusiveMaximum", "<"),
        ("minItems", "min. items"),
        ("maxItems", "max. items"),
    ):
        if key in schema:
            out.append(f"{label} {schema[key]}")
    if "pattern" in schema:
        out.append(f"pattern `{schema['pattern']}`")
    for sub in schema.get("anyOf", []):
        if sub.get("type") != "null":
            inner = _constraints(sub)
            if inner:
                out.append(inner)
    if "default" in schema and schema["default"] is not None:
        default = schema["default"]
        out.append(
            f"default `{default}`" if not isinstance(default, str) else f'default `"{default}"`'
        )
    return ", ".join(out)


def _fields_table(schema: dict[str, Any]) -> list[str]:
    props: dict[str, Any] = schema.get("properties", {})
    if not props:
        return ["_No field._", ""]
    required = set(schema.get("required", []))
    lines = ["| Field | Type | Required | Constraints | Description |", "|---|---|---|---|---|"]
    for name, prop in props.items():
        lines.append(
            f"| `{name}` | {_type(prop)} | {'yes' if name in required else 'no'} | "
            f"{_cell(_constraints(prop))} | {_cell(prop.get('description', ''))} |"
        )
    return [*lines, ""]


def _schema_link(schema: dict[str, Any]) -> str:
    return _type(schema)


def _operation(method: str, path: str, op: dict[str, Any]) -> list[str]:
    lines = [f"### `{method.upper()} {path}`", ""]
    text = op.get("description") or op.get("summary", "")
    if text:
        lines += [_cell(text), ""]
    perms = sorted(set(_PERMISSION.findall(op.get("description", ""))))
    if perms:
        lines += ["Permissions named: " + ", ".join(f"`{p}`" for p in perms), ""]
    params = [
        p
        for p in op.get("parameters", [])
        if not (p["in"] == "header" and p["name"].lower() in _COMMON_HEADERS)
        and p["in"] != "cookie"
    ]
    if params:
        lines += [
            "| Parameter | In | Type | Required | Constraints | Description |",
            "|---|---|---|---|---|---|",
        ]
        for p in params:
            schema = p.get("schema", {})
            lines.append(
                f"| `{p['name']}` | {p['in']} | {_type(schema)} | "
                f"{'yes' if p.get('required') else 'no'} | {_cell(_constraints(schema))} | "
                f"{_cell(p.get('description') or schema.get('description', ''))} |"
            )
        lines.append("")
    body = op.get("requestBody", {}).get("content", {})
    for media, entry in body.items():
        lines += [f"**Body** (`{media}`): {_schema_link(entry.get('schema', {}))}", ""]
    for status, response in op.get("responses", {}).items():
        if status == "422":
            continue  # validation error: the common error format (docs/error-handling.md)
        content: dict[str, Any] = response.get("content", {})
        first: dict[str, Any] = next(iter(content.values()), {})
        schema = first.get("schema")
        kind = _schema_link(schema) if schema else "no body"
        media = next(iter(content), "")
        suffix = f" (`{media}`)" if media and media != "application/json" else ""
        lines += [f"**Response `{status}`**{suffix}: {kind}", ""]
    return lines


def render_markdown(spec: dict[str, Any] | None = None) -> str:
    if spec is None:
        from tower.gate.app import create_app

        spec = create_app(Settings(env="dev", mcp_enabled=True)).openapi()
    lines = [
        "# Référence de l'API HTTP (générée)",
        "",
        "> Page générée par `tower api reference > docs/api-reference.md` depuis le schéma",
        "> OpenAPI de gate. Ne pas éditer à la main : la source est le code de `src/tower/gate/`.",
        "> Vue d'ensemble, règles et codes d'erreur par endpoint : [api.md](api.md).",
        "",
        "Conventions : identifiants X, Discord et de compte en chaînes ; dates ISO 8601 avec",
        "fuseau ; en-têtes d'authentification communs (`Authorization`, `X-Acting-Discord-Id`,",
        "cookies du site) décrits dans [api.md](api.md#en-têtes) et omis ici. Toute erreur suit",
        "le format commun `{error: {code, message, details, request_id}}`",
        "([error-handling.md](error-handling.md), [errors.md](errors.md)) ; la réponse `422`",
        "de validation n'est pas répétée. Les descriptions viennent du code (en anglais).",
        "",
    ]
    by_tag: dict[str, list[tuple[str, str, dict[str, Any]]]] = {}
    for path, item in spec.get("paths", {}).items():
        for method, op in item.items():
            tag = (op.get("tags") or ["other"])[0]
            by_tag.setdefault(tag, []).append((method, path, op))
    lines += ["## Sommaire", ""]
    for tag in sorted(by_tag):
        lines.append(
            f"- [{tag}](#{re.sub(r'[^a-z0-9]+', '-', tag.lower()).strip('-')}) ({len(by_tag[tag])})"
        )
    lines += ["- [Schémas](#schémas)", ""]
    for tag in sorted(by_tag):
        lines += [f"## {tag}", ""]
        for method, path, op in sorted(by_tag[tag], key=lambda x: (x[1], x[0])):
            lines += _operation(method, path, op)
    lines += ["## Schémas", ""]
    schemas: dict[str, Any] = spec.get("components", {}).get("schemas", {})
    for name in sorted(schemas):
        if name in ("HTTPValidationError", "ValidationError"):
            continue
        schema = schemas[name]
        lines += [f'<a id="{_anchor(name)}"></a>', "", f"### {name}", ""]
        if schema.get("description"):
            lines += [_cell(schema["description"]), ""]
        if "enum" in schema:
            lines += [f"Values: {_type(schema)}", ""]
            continue
        if schema.get("additionalProperties") is False:
            lines += ['Unknown fields are refused (`extra="forbid"`).', ""]
        lines += _fields_table(schema)
    return "\n".join(lines).rstrip() + "\n"
