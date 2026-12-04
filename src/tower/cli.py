"""Single entry point: ``tower <command>``.

Imports are done inside each command: ``tower hangar`` loads neither FastAPI
nor uvicorn, which reduces the memory of each process.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence


def _settings(process: str):  # type: ignore[no-untyped-def]
    os.environ.setdefault("TOWER_PROCESS", process)
    from tower.core.config import get_settings
    from tower.core.logging import configure_logging

    settings = get_settings()
    configure_logging(settings)
    return settings


def cmd_gate(_: argparse.Namespace) -> None:
    settings = _settings("gate")
    from tower.gate.server import serve

    serve(settings)


def cmd_hangar(_: argparse.Namespace) -> None:
    settings = _settings("hangar")
    from tower.core import runtime
    from tower.hangar.main import serve

    runtime.run(lambda stop: serve(settings, stop))


def cmd_intercom(args: argparse.Namespace) -> None:
    settings = _settings("intercom")
    from tower.core import runtime
    from tower.intercom.app import serve

    runtime.run(lambda stop: serve(settings, stop, dry_run=args.dry_run))


def cmd_migrate(args: argparse.Namespace) -> None:
    settings = _settings("migrate")
    from tower.core.migrations import downgrade, upgrade

    if args.downgrade:
        downgrade(settings, args.downgrade)
    else:
        upgrade(settings, args.revision)


def cmd_create_service_token(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.admin import create_service_client

    token = asyncio.run(create_service_client(settings, args.name, args.scopes))
    sys.stdout.write(f"{token}\n")
    sys.stderr.write("Store this token now: it will never be shown again.\n")


def cmd_account(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.admin import upsert_account

    asyncio.run(upsert_account(settings, args.discord_id, args.roles, args.name))


def cmd_audit(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.admin import verify_audit_chain

    broken = asyncio.run(verify_audit_chain(settings))
    if broken is None:
        sys.stdout.write("audit chain intact\n")
        return
    sys.stdout.write(f"audit chain broken at entry {broken}\n")
    raise SystemExit(1)


def cmd_ops(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.admin import set_ops_trust

    message = asyncio.run(
        set_ops_trust(settings, args.credential_id, trusted=args.action == "trust-key")
    )
    sys.stdout.write(message + "\n")


def cmd_api(args: argparse.Namespace) -> None:
    from tower.gate.api_doc import render_markdown

    sys.stdout.write(render_markdown())


def cmd_errors(args: argparse.Namespace) -> None:
    if args.action == "catalog":
        from tower.core.errors.catalog_doc import render_markdown

        sys.stdout.write(render_markdown() + "\n")
        return
    settings = _settings("cli")
    from tower.core.admin import list_errors, resolve_error

    if args.action == "list":
        asyncio.run(list_errors(settings, include_resolved=args.all))
    else:
        if not args.fingerprint:
            raise SystemExit("Fingerprint required: tower errors resolve <fingerprint>")
        asyncio.run(resolve_error(settings, args.fingerprint, args.note))


def cmd_llm(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.llm.admin import run_budget, run_seed, run_usage

    if args.action == "seed":
        asyncio.run(run_seed(settings))
    elif args.action == "usage":
        asyncio.run(run_usage(settings))
    else:
        if args.scope is None or args.usd is None:
            raise SystemExit("usage: tower llm budget <scope> <usd>")
        asyncio.run(run_budget(settings, args.scope, args.usd))


def cmd_ingest(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.admin import publish_filters_from_file

    asyncio.run(publish_filters_from_file(settings, args.file, args.version))


def cmd_atlas(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.atlas_admin import run_legi_sync, run_seed

    if args.action == "seed":
        asyncio.run(run_seed(settings))
    else:
        asyncio.run(run_legi_sync(settings))


def cmd_mcp(args: argparse.Namespace) -> None:
    import json
    from pathlib import Path

    from tower.gate.mcp.bench import SAMPLE, markdown, run_bench

    settings = _settings("cli")
    report = asyncio.run(
        run_bench(
            settings,
            dataset=Path(args.set) if args.set else SAMPLE,
            discord_id=args.discord_id,
            provider_name=args.provider,
            model=args.model,
            max_steps=args.max_steps,
            limit=args.limit,
        )
    )
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2))
    sys.stdout.write(markdown(report["summary"], model=report["model"], fake=report["fake"]))


def cmd_factcheck(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    if args.action == "seed-registry":
        from tower.core.factcheck.registry_seed import run_seed_registry

        asyncio.run(run_seed_registry(settings))
        return
    if args.batch:
        from tower.services.investigate.evaluation_batch import run_batch_command

        code = asyncio.run(
            run_batch_command(
                settings,
                set_path=args.set,
                limit=args.limit,
                report=args.report,
                batch_size=args.batch_size,
            )
        )
        if code:
            raise SystemExit(code)
        return
    from tower.services.investigate.evaluation import run_command

    code = asyncio.run(
        run_command(
            settings,
            set_path=args.set,
            limit=args.limit,
            report=args.report,
            level=args.level,
            concurrency=args.concurrency,
            e3_only=args.e3_only,
        )
    )
    if code:
        raise SystemExit(code)


def cmd_badges(args: argparse.Namespace) -> None:
    settings = _settings("cli")
    from tower.core.badge_seed import run_seed

    code = asyncio.run(
        run_seed(
            settings,
            path=args.file,
            apply=args.apply,
            category=args.category,
            limit=args.limit,
            include_review=args.include_review,
            use_wikidata=not args.no_wikidata,
            icons_only=args.icons_only,
        )
    )
    if code:
        raise SystemExit(code)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tower", description="12A Tower")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("gate", help="Public and internal API (FastAPI)").set_defaults(func=cmd_gate)
    sub.add_parser("hangar", help="Service worker").set_defaults(func=cmd_hangar)
    p = sub.add_parser("intercom", help="Discord bot (gate client)")
    p.add_argument("--dry-run", action="store_true", help="start without connecting to Discord")
    p.set_defaults(func=cmd_intercom)

    p = sub.add_parser("migrate", help="Apply Alembic migrations")
    p.add_argument("revision", nargs="?", default="head")
    p.add_argument("--downgrade", metavar="REV")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("create-service-token", help="Create a service client")
    p.add_argument("name")
    p.add_argument("--scopes", nargs="+", required=True, help="e.g. cases:read events:read")
    p.set_defaults(func=cmd_create_service_token)

    p = sub.add_parser("account", help="Create the account of a Discord ID, add roles")
    p.add_argument("discord_id", type=int)
    p.add_argument("--roles", nargs="*", default=[], help="role names, e.g. Editors")
    p.add_argument("--name")
    p.set_defaults(func=cmd_account)

    p = sub.add_parser("audit", help="Action log tools")
    p.add_argument("action", choices=["verify"], help="verify: check the critical hash chain")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("ops", help="Remote execution: trust security keys (ops replica only)")
    p.add_argument("action", choices=["trust-key", "untrust-key"])
    p.add_argument("credential_id", type=int, help="Key id (GET /v1/auth/factors)")
    p.set_defaults(func=cmd_ops)

    p = sub.add_parser("api", help="HTTP API reference (Markdown, from the OpenAPI schema)")
    p.add_argument("action", choices=["reference"])
    p.set_defaults(func=cmd_api)

    p = sub.add_parser("errors", help="Stored errors and the error code catalog")
    p.add_argument("action", choices=["list", "resolve", "catalog"])
    p.add_argument("fingerprint", nargs="?")
    p.add_argument("--all", action="store_true", help="include resolved errors")
    p.add_argument("--note", help="resolution note")
    p.add_argument("--markdown", action="store_true", help="(catalog) Markdown output")
    p.set_defaults(func=cmd_errors)

    p = sub.add_parser("llm", help="Model router: seed models, routes and budgets; usage")
    p.add_argument("action", choices=["seed", "usage", "budget"])
    p.add_argument("scope", nargs="?", help="(budget) e.g. global, provider:x")
    p.add_argument("usd", nargs="?", type=float, help="(budget) monthly cap in USD")
    p.set_defaults(func=cmd_llm)

    p = sub.add_parser("ingest", help="Ingestion administration")
    isub = p.add_subparsers(dest="action", required=True)
    pf = isub.add_parser("publish-filters", help="Publish and activate extension filters")
    pf.add_argument("file", help="JSON file: {keywords, accounts, thresholds}")
    pf.add_argument("--version", required=True)
    pf.set_defaults(func=cmd_ingest)

    p = sub.add_parser("atlas", help="Atlas tools: seeds and LEGI mirror synchronization")
    asub = p.add_subparsers(dest="action", required=True)
    asub.add_parser(
        "seed", help="Seed the reference news feeds and the country registries"
    ).set_defaults(func=cmd_atlas)
    asub.add_parser(
        "legi-sync", help="Synchronize the LEGI mirror now (global dump, then daily diffs)"
    ).set_defaults(func=cmd_atlas)
    p = sub.add_parser("badges", help="Badge tools: bulk seed from a curated list")
    bsub = p.add_subparsers(dest="action", required=True)
    pb = bsub.add_parser(
        "seed", help="Grant badges from a CSV list (Wikidata ids first; dry run unless --apply)"
    )
    pb.add_argument("--file", help="CSV file (default: the list shipped with the package)")
    pb.add_argument("--apply", action="store_true", help="Resolve with the X API and grant")
    pb.add_argument(
        "--category",
        choices=["institutional", "organization", "media", "expert", "verified"],
        help="Only rows of this category",
    )
    pb.add_argument("--limit", type=int, help="At most this many rows")
    pb.add_argument(
        "--include-review",
        action="store_true",
        help="Also grant review rows without the X government check",
    )
    pb.add_argument(
        "--no-wikidata", action="store_true", help="Resolve every handle with the X API"
    )
    pb.add_argument(
        "--icons-only",
        action="store_true",
        help="Only set the icon of organisation and media badges granted without one",
    )
    pb.set_defaults(func=cmd_badges)

    p = sub.add_parser("mcp", help="MCP server tools: benchmark with and without MCP")
    msub = p.add_subparsers(dest="action", required=True)
    pm = msub.add_parser("bench", help="Score a model with and without the MCP tools")
    pm.add_argument("--set", metavar="PATH", help="JSONL claims (default: built-in sample)")
    pm.add_argument("--discord-id", type=int, required=True, help="benchmark account")
    pm.add_argument("--provider", default="anthropic", help="anthropic, openai…")
    pm.add_argument("--model", default="claude-sonnet-5-5", help="model id of the provider")
    pm.add_argument("--max-steps", type=int, default=6, metavar="N")
    pm.add_argument("--limit", type=int, metavar="N", help="only the first N claims")
    pm.add_argument("--report", metavar="PATH", help="write the JSON report here")
    pm.set_defaults(func=cmd_mcp)
    p = sub.add_parser("factcheck", help="Fact-check tools: evaluation and registry seed")
    fsub = p.add_subparsers(dest="action", required=True)
    pe = fsub.add_parser("eval", help="Run an evaluation set (JSONL) through the pipeline")
    pe.add_argument("--set", required=True, metavar="PATH", help="JSONL evaluation set")
    pe.add_argument("--limit", type=int, metavar="N", help="only the first N cases")
    pe.add_argument("--report", metavar="PATH", help="write the Markdown report here")
    pe.add_argument("--level", choices=["N3", "N4"], default="N3")
    pe.add_argument("--concurrency", type=int, default=2, metavar="K")
    pe.add_argument("--e3-only", action="store_true", help="matching layer only (skip E6-E10)")
    pe.add_argument(
        "--batch", action="store_true", help="E2 micro-batch contamination and omission instead"
    )
    pe.add_argument("--batch-size", type=int, default=10, metavar="N", help="(--batch) 1 to 12")
    pe.set_defaults(func=cmd_factcheck)
    ps = fsub.add_parser("seed-registry", help="Seed the source registry")
    ps.set_defaults(func=cmd_factcheck)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
