"""RAM guard: processes only load what they run (Railway bills memory).

Each check runs in a fresh interpreter so that modules imported by other tests do not
leak into ``sys.modules``.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

HEAVY_SDKS = ("openai", "anthropic")


def _loaded_after(code: str, modules: tuple[str, ...]) -> list[str]:
    script = f"import sys\n{code}\nprint(','.join(m for m in {modules!r} if m in sys.modules))\n"
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", script], capture_output=True, text=True, check=True, timeout=60
    )
    return [m for m in out.stdout.strip().split(",") if m]


def test_gate_does_not_load_llm_sdks() -> None:
    assert _loaded_after("import tower.gate.app", HEAVY_SDKS) == []


@pytest.mark.parametrize("services", [["ping"], ["ping", "ingest"]])
def test_hangar_does_not_load_llm_sdks_nor_fastapi(services: list[str]) -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        f"load_services({services!r}).validate(lease_seconds=300)\n"
    )
    assert _loaded_after(code, (*HEAVY_SDKS, "fastapi", "httpx")) == []


def test_core_llm_does_not_load_sdks() -> None:
    code = "import tower.core.llm.router, tower.core.llm.prompts, tower.core.adapters.factory"
    assert _loaded_after(code, (*HEAVY_SDKS, "httpx")) == []


KNOWLEDGE_ADAPTERS = (
    "tower.core.adapters.knowledge.wikipedia",
    "tower.core.adapters.knowledge.wikidata",
    "tower.core.adapters.knowledge.brave",
    "tower.core.adapters.knowledge.legifrance",
    "tower.core.adapters.knowledge.insee",
    "tower.core.adapters.knowledge.factcheck_tools",
    "tower.core.adapters.knowledge.factory",
    # lot 6
    "tower.core.adapters.knowledge.eurostat",
    "tower.core.adapters.knowledge.worldbank",
    "tower.core.adapters.knowledge.oecd",
    "tower.core.adapters.knowledge.imf",
    "tower.core.adapters.knowledge.legi_mirror",
    "tower.core.adapters.knowledge.eurlex",
    "tower.core.adapters.knowledge.fedlex",
    "tower.core.adapters.knowledge.canada_laws",
    "tower.core.adapters.knowledge.news_index",
    "tower.core.adapters.knowledge.gdelt",
)
ATLAS_SYNC = (
    "tower.services.atlas",
    "tower.core.adapters.knowledge.legi_sync",
    "tower.core.adapters.knowledge.rss",
    "tower.core.adapters.knowledge.safe_xml",
    "tower.core.atlas_seed_feeds",
    "tower.core.atlas_seed_registries",
)
FACTCHECK_SERVICES = ("tower.services.factcheck", "tower.services.investigate")


def test_gate_does_not_load_factcheck_adapters_nor_services() -> None:
    code = "import tower.gate.app\ntower.gate.app.create_app"
    assert _loaded_after(code, (*KNOWLEDGE_ADAPTERS, *FACTCHECK_SERVICES, *ATLAS_SYNC)) == []


@pytest.mark.parametrize("services", [["ping", "ingest"], ["factcheck", "investigate"]])
def test_hangar_without_atlas_loads_none_of_its_synchronizations(services: list[str]) -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        f"load_services({services!r}).validate(lease_seconds=300)\n"
    )
    assert _loaded_after(code, ATLAS_SYNC) == []


def test_hangar_with_atlas_loads_no_sdk_nor_fastapi() -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        "load_services(['atlas']).validate(lease_seconds=300)\n"
    )
    assert _loaded_after(code, (*HEAVY_SDKS, "fastapi", "httpx")) == []


@pytest.mark.parametrize("services", [["ping", "ingest"], ["ping", "ingest", "radar"]])
def test_hangar_without_factcheck_loads_none_of_it(services: list[str]) -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        f"load_services({services!r}).validate(lease_seconds=300)\n"
    )
    modules = (
        *HEAVY_SDKS,
        *KNOWLEDGE_ADAPTERS,
        *FACTCHECK_SERVICES,
        "tower.core.factcheck.schemas",
    )
    assert _loaded_after(code, modules) == []


def test_hangar_with_factcheck_loads_no_sdk_nor_httpx_at_start() -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        "load_services(['ping', 'ingest', 'radar', 'factcheck', 'investigate'])"
        ".validate(lease_seconds=300)\n"
    )
    assert _loaded_after(code, (*HEAVY_SDKS, "httpx", "fastapi", *KNOWLEDGE_ADAPTERS)) == []


# Lot 4: embeddings and E3 stay out of gate and of the replicas without fact-check.
FACTCHECK_V1 = (
    "tower.core.llm.embeddings",
    "tower.core.adapters.openai_embedder",
    "tower.core.adapters.fake_llm",
    "tower.core.usecases.routing",
)
"""``core/factcheck/candidates.py`` (SQL only, no SDK) is reachable from gate through the
claims use cases: it is light and deliberately not listed."""


def test_gate_does_not_load_embeddings_nor_matching() -> None:
    code = "import tower.gate.app\ntower.gate.app.create_app"
    assert _loaded_after(code, FACTCHECK_V1) == []


@pytest.mark.parametrize("services", [["ping", "ingest"], ["ping", "ingest", "radar"]])
def test_hangar_without_factcheck_loads_no_lot4_module(services: list[str]) -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        f"load_services({services!r}).validate(lease_seconds=300)\n"
    )
    assert _loaded_after(code, FACTCHECK_V1) == []


def test_hangar_with_factcheck_loads_no_embedder_at_start() -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        "load_services(['factcheck', 'investigate']).validate(lease_seconds=300)\n"
    )
    loaded = _loaded_after(
        code,
        (
            "tower.core.adapters.openai_embedder",
            "tower.core.adapters.fake_llm",
        ),
    )
    assert loaded == []


FACTCHECK_V2 = ("tower.core.domain.factcheck.batching",)
"""Lot 5 modules: none of them may load in a hangar without the fact-check services."""


@pytest.mark.parametrize("services", [["ping", "ingest"], ["ping", "ingest", "radar"]])
def test_hangar_without_factcheck_loads_no_lot5_module(services: list[str]) -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        f"load_services({services!r}).validate(lease_seconds=300)\n"
    )
    assert _loaded_after(code, FACTCHECK_V2) == []


def test_gate_loads_no_lot5_service_logic() -> None:
    # Gate never loads the batching logic, which belongs to the hangar services.
    code = "import tower.gate.app\ntower.gate.app.create_app"
    assert "tower.core.domain.factcheck.batching" not in set(_loaded_after(code, FACTCHECK_V2))


BADGE_CODE = (
    "tower.services.badges",
    "tower.services.badges.clients",
    "tower.core.adapters.wikidata_badges",
    "tower.core.adapters.x_client",
)


def test_gate_does_not_load_badge_service_nor_adapters() -> None:
    code = "import tower.gate.app\ntower.gate.app.create_app"
    assert _loaded_after(code, (*BADGE_CODE, "tower.core.adapters.knowledge.http")) == []


def test_hangar_without_badges_loads_nothing_of_it() -> None:
    code = (
        "import tower.hangar.main\n"
        "from tower.core.services.registry import load_services\n"
        "load_services(['ping', 'ingest']).validate(lease_seconds=300)\n"
    )
    assert _loaded_after(code, (*BADGE_CODE, "tower.core.usecases.badge_sources")) == []


def test_badges_service_loads_adapters_lazily() -> None:
    code = (
        "from tower.core.services.registry import load_services\n"
        "load_services(['badges']).validate(lease_seconds=300)\n"
    )
    loaded = _loaded_after(code, (*HEAVY_SDKS, "fastapi", "httpx", *BADGE_CODE[2:]))
    assert loaded == []


def test_hangar_ping_loads_no_orm_model_nor_webauthn() -> None:
    code = (
        "import tower.hangar.main, tower.core.jobs.maintenance\n"
        "from tower.core.services.registry import load_services\n"
        "load_services(['ping']).validate(lease_seconds=300)\n"
    )
    mods = ("tower.core.models.login", "tower.core.usecases.signin", "webauthn", "cryptography")
    assert _loaded_after(code, mods) == []


def test_gate_loads_the_mcp_only_when_enabled() -> None:
    build = (
        "from tower.core.config import Settings\nfrom tower.gate.app import create_app\n"
        "create_app(Settings(mcp_enabled={}, public_url='https://api.test'))"
    )
    mcp = ("tower.gate.mcp.server", "tower.gate.mcp.tools_read", "tower.gate.mcp.bench")
    assert _loaded_after(build.format(False), mcp) == []
    loaded = _loaded_after(build.format(True), (*mcp, *HEAVY_SDKS))
    assert loaded == ["tower.gate.mcp.server"]  # tools load at the first request


def test_gate_does_not_load_pdf_reader() -> None:
    """pypdf is imported by check_citation only when a PDF is read."""
    build = (
        "from tower.core.config import Settings\nfrom tower.gate.app import create_app\n"
        "create_app(Settings(mcp_enabled=True, public_url='https://api.test'))\n"
        "import tower.gate.mcp.tools_read, tower.gate.mcp.citations"
    )
    assert _loaded_after(build, ("pypdf",)) == []
