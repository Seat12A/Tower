"""Configuration via environment variables.

All variables are prefixed with ``TOWER_``, except those Railway injects itself
(``DATABASE_URL``, ``PORT``, ``RAILWAY_*``), which are read as-is.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from tower.core.domain.auth import SecurePolicy

Env = Literal["dev", "test", "prod"]
LogFormat = Literal["json", "console"]


DEFAULT_MODEL_SUBSTITUTIONS: dict[str, str] = {
    # Temporary (2026-11-14): Anthropic models are replaced by OpenAI models to cut costs.
    # Only non-free-group OpenAI models: routes without data sharing use the plain key.
    "claude-haiku-5-5": "gpt-6-luna",
    "claude-sonnet-5-5": "gpt-6.1-terra",
    "claude-opus-5-5": "gpt-6.1-terra",
    "claude-fable-5-2": "gpt-6.1-terra",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TOWER_", env_file=".env", extra="ignore", frozen=True
    )

    env: Env = "dev"
    process: str = "tower"
    """Name of the current process (gate, hangar…), set by the CLI and added to every log."""

    # --- Database-------------------------------------------------------
    database_url: str = Field(
        default="postgresql://postgres@localhost:5432/tower",
        validation_alias=AliasChoices("TOWER_DATABASE_URL", "DATABASE_URL"),
    )
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=0, ge=0)
    db_pool_timeout: float = Field(default=10.0, gt=0)
    db_statement_timeout_ms: int = Field(default=30_000, ge=0)

    # --- Logs ------------------------------------------------------------------
    log_level: str = "info"
    log_format: LogFormat | None = None
    """``json`` (Railway) or ``console`` (human-readable, local). Default: json outside dev."""

    # --- gate (API) ------------------------------------------------------------
    host: str = "::"
    """``::`` listens on IPv4 and IPv6, required by Railway's private network."""
    port: int = Field(default=8000, validation_alias=AliasChoices("PORT", "TOWER_PORT"))
    auth_cache_ttl: float = Field(default=15.0, ge=0)
    sse_heartbeat_seconds: float = Field(default=15.0, gt=0)
    sse_batch_size: int = Field(default=200, ge=1, le=1000)
    cors_origins: str = ""
    """Allowed origins, comma-separated (public site, extension)."""
    admin_discord_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    """Owners (Discord ids, comma-separated): every permission, above every role; they
    cannot be ranked, unranked or edited. Critical permissions still need a secure
    session, like everyone."""

    # --- sign-in and sessions (docs/auth.md) -------------------------------------
    public_url: str = ""
    """Public base URL of gate (``https://api.example.org``): OAuth issuer and the
    provider callbacks (``/v1/auth/callback/<provider>``)."""
    web_url: str = ""
    """Website base URL: default return address after sign-in."""
    auth_cookie_domain: str = ""
    """Cookie ``Domain`` (empty: host-only cookie on gate's host)."""
    auth_cookie_secure: bool = True
    """``Secure`` attribute of the session cookies (disable only for local http)."""
    auth_session_days: int = Field(default=30, ge=1, le=365)
    auth_recent_login_seconds: int = Field(default=600, ge=60)
    """Linking or removing a sign-in method, or adding the first second factor, needs a
    sign-in at most this old."""
    auth_secure_presence_seconds: int = Field(default=120, ge=30, le=600)
    auth_secure_idle_seconds: int = Field(default=900, ge=60)
    auth_secure_max_seconds: int = Field(default=3600, ge=300, le=43_200)
    auth_encryption_key: SecretStr | None = None
    """Base64 of 32 random bytes: encrypts TOTP secrets and keys the IP hashes."""
    auth_signups_per_ip_per_day: int = Field(default=5, ge=1)
    auth_factor_failures_per_day: int = Field(default=10, ge=3)
    webauthn_rp_id: str = ""
    """WebAuthn relying party (registrable domain of the site, e.g. ``seat12a.fr``)."""
    webauthn_rp_name: str = "Seat 12A"
    webauthn_origins: str = ""
    """Origins allowed in WebAuthn ceremonies, comma-separated (default: CORS origins)."""
    auth_x_client_id: str = ""
    auth_x_client_secret: SecretStr | None = None
    auth_discord_client_id: str = ""
    auth_discord_client_secret: SecretStr | None = None
    auth_google_client_id: str = ""
    auth_google_client_secret: SecretStr | None = None
    auth_github_client_id: str = ""
    auth_github_client_secret: SecretStr | None = None
    auth_apple_client_id: str = ""
    """Apple Services ID; the client secret is a JWT signed with the key below."""
    auth_apple_team_id: str = ""
    auth_apple_key_id: str = ""
    auth_apple_private_key: SecretStr | None = None
    """PEM of the Apple ``.p8`` key (ES256)."""
    smtp_url: SecretStr | None = None
    """``smtp://user:password@host:587`` (STARTTLS) or ``smtps://…:465``: sign-in links."""
    smtp_from: str = ""
    oauth_access_ttl: int = Field(default=3600, ge=60, le=86_400)
    oauth_refresh_days: int = Field(default=30, ge=1, le=365)

    # --- MCP server (docs/mcp.md) -----------------------------------------------
    mcp_enabled: bool = False
    """Mount the MCP endpoint ``/mcp`` in gate (loaded only when enabled)."""
    mcp_allowed_origins: str = ""
    """Extra browser origins allowed to call ``/mcp`` (comma-separated), besides the
    website origins; requests without an ``Origin`` header are always accepted."""
    mcp_citation_cache_s: int = Field(default=86_400, ge=60, le=30 * 86_400)
    """How long a fetched cited page is reused by ``check_citation``."""

    # --- remote execution (ops:execute, docs/ops.md) -------------------------------
    ops_signing_key: SecretStr | None = None
    """Ops executor secret (dedicated replica only): authenticates trusted keys."""
    ops_database_url: SecretStr | None = None
    """Privileged database URL of the executor (default: TOWER_DATABASE_URL)."""
    ops_command_ttl: int = Field(default=60, ge=15, le=600)
    ops_timeout: float = Field(default=30.0, gt=0, le=600)

    # --- hangar (worker) -------------------------------------------------------
    services: str = "ping"
    """Services enabled in this process, comma-separated."""
    queues: str = ""
    """Queues consumed, comma-separated. Empty: all queues of the enabled services."""
    worker_concurrency: int = Field(default=4, ge=1)
    job_lease_seconds: int = Field(default=300, ge=5)
    job_poll_interval: float = Field(default=5.0, gt=0)
    job_retention_days: int = Field(default=7, ge=1)
    event_retention_days: int = Field(default=30, ge=1)
    error_retention_days: int = Field(default=90, ge=1)
    audit_retention_months: int = Field(default=24, ge=3, le=120)
    """Retention period for *resolved* errors (open ones are kept)."""
    error_flush_interval: float = Field(default=5.0, gt=0)
    shutdown_grace_seconds: float = Field(default=20.0, ge=0)

    # --- LLM providers and router ---------------------------------------------
    openai_api_key: SecretStr | None = None
    """OpenAI organisation WITHOUT data sharing (routes with ``data_sharing_ok = false``)."""
    openai_api_key_shared: SecretStr | None = None
    """OpenAI organisation WITH data sharing (free daily allocation; public data only)."""
    anthropic_api_key: SecretStr | None = None
    openai_usage_tier: int = Field(default=1, ge=1, le=5)
    llm_free_margin: float = Field(default=0.10, ge=0, le=1)
    """Safety margin applied to token estimates before using the free allocation."""
    llm_model_substitutions: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_MODEL_SUBSTITUTIONS)
    )
    """Model name -> replacement model name, applied by the router to every route (main
    model and fallbacks) without touching the stored routes. Temporary default: every
    Anthropic model is served by OpenAI (cost). JSON in the environment; ``{}`` disables."""

    # --- Outbound HTTP ----------------------------------------------------------
    http_user_agent: str = "Seat12A-Tower/0.1"
    """User-Agent of outbound fetches; add a generic contact URL, never a personal address."""

    # --- Fact-check and ingestion ----------------------------------------------
    fc_languages: str = "fr,en"
    """Languages processed by the fact-check pipeline (BCP 47 primary subtags)."""
    ingest_max_items: int = Field(default=50, ge=1, le=500)
    ingest_daily_quota: int = Field(default=500, ge=1)
    """Items per installation and per UTC day."""

    # --- Verification of extension contents (X oEmbed, service ingest) ----------
    oembed_enabled: bool = True
    """Check what the extension declares against the public embed of the post."""
    oembed_url: str = "https://publish.x.com/oembed"
    oembed_per_minute: int = Field(default=30, ge=1, le=120)
    """Embed requests per minute, all replicas together (one batch job per minute)."""
    oembed_daily_max: int = Field(default=20_000, ge=0)
    """Embed requests per UTC day; beyond, contents stay unverified."""
    oembed_concurrency: int = Field(default=2, ge=1, le=8)
    """Simultaneous embed requests within a batch."""
    oembed_max_age_h: int = Field(default=24, ge=1, le=168)
    """Only contents first seen within this window are checked."""
    oembed_timeout_s: float = Field(default=10.0, gt=0, le=60)

    # --- Fact-check pipeline (lot 3, services factcheck and investigate) ----------
    llm_fake: bool = False
    """Fake model provider producing schema-valid outputs (dev, smoke tests, eval demo).
    Refused when ``TOWER_ENV=prod``."""
    fc_draft_daily_quota: int = Field(default=50, ge=0)
    """Drafts sent to review per UTC day; the surplus waits for a free slot."""
    fc_cap_standard_usd: float = Field(default=0.10, ge=0)
    """Per-investigation cost cap at the standard depth: no escalation beyond it."""
    fc_cap_reinforced_usd: float = Field(default=0.40, ge=0)
    fc_cap_n4_usd: float = Field(default=0.60, ge=0)
    # Large-model investigations (frame, judge, second opinion, objection, draft). Off by
    # default (decision of 2026-12-05): requests still read the post and extract its claims.
    fc_ai_investigations: bool = False
    fc_request_level: Literal["N3", "N4"] = "N3"
    """Level of a fact-check requested by the team (bot, ``POST /v1/factcheck/requests``):
    ``N3`` (standard depth, escalates only on doubt) keeps frequent requests affordable;
    ``N4`` always runs the reinforced depth (strongest models)."""
    fc_n4_revalidate_hours: int = Field(default=24, ge=1)
    """N4 continuous revalidation: an N4 verdict expires (and is re-investigated) at most
    this many hours after its validation."""
    fc_searches_standard: int = Field(default=4, ge=0, le=20)
    """Web searches of a standard investigation (after the free sources)."""
    fc_searches_reinforced_extra: int = Field(default=4, ge=0, le=20)
    fc_passages_standard: int = Field(default=30, ge=4, le=200)
    """Passages given to the judge (~160 tokens each)."""
    fc_passage_min_relative_score: float = Field(default=0.15, ge=0.0, le=0.9)
    """A passage scoring below this fraction of the best BM25 score is not given to the
    judge (0 disables the floor)."""
    fc_passages_reinforced: int = Field(default=60, ge=4, le=200)
    fc_passage_words: int = Field(default=120, ge=40, le=400)
    fc_confidence_coefficients: str = ""
    """JSON object overriding coefficients of the confidence regression (pipeline.md E10)."""
    fc_confidence_cap: float = Field(default=0.90, gt=0, le=1)
    fc_confidence_high: float = Field(default=0.80, gt=0, le=1)
    fc_confidence_medium: float = Field(default=0.55, gt=0, le=1)
    fc_escalation_threshold: float = Field(default=0.60, ge=0, le=1)
    fc_loaded_terms_file: str = ""
    """JSON lexicon of loaded terms by language; empty = the packaged default."""
    fc_reference_langs: str = "fr"
    """Reference languages always written besides the post language (``en`` is added for
    English posts)."""
    fc_review_locale_fallback: str = "fr"

    # --- Fact-check V1 (lot 4: embeddings, groups, reuse, profiles) ---------------
    fc_embed_batch_size: int = Field(default=2000, ge=100, le=2000)
    """Contents embedded per ``factcheck.embed_batch`` job (one API request per 256)."""
    fc_embed_debounce_seconds: int = Field(default=30, ge=0, le=600)
    """Delay before a batch runs, so the events of a minute share one batch."""
    fc_embedding_retention_days: int = Field(default=14, ge=7, le=60)
    fc_e1_sample_rate: float = Field(default=0.02, ge=0, le=0.2)
    """Share of contents discarded by E1 kept as a random sample (false negatives)."""
    fc_e1_thresholds: str = '{"N1": 0.15, "N2": 0.15, "N3": 0.05, "N4": 0.0}'
    """Default E1 thresholds by level (JSON), used by the default processing profile."""
    fc_match_candidates: int = Field(default=5, ge=1, le=20)
    """Nearest groups compared by E3."""
    fc_match_same_threshold: float = Field(default=0.92, ge=0.85, le=0.999)
    """Cosine similarity above which an identical-signature pair of the same language is
    the same claim without the arbiter."""
    fc_match_grey_threshold: float = Field(default=0.80, ge=0.5, le=0.99)
    """Lower bound of the grey zone (arbiter); below, the pair is different."""
    fc_current_period_days: int = Field(default=31, ge=1, le=366)
    """Without a reference fact, two "currently" claims share a period when their posts
    are at most this many days apart."""
    fc_band_tau_ratio: float = Field(default=0.05, gt=0, le=0.5)
    """Value band tolerance: tau = max(floor, ratio x |reference|)."""
    fc_band_floor_rate_points: float = Field(default=0.2, ge=0)
    """Tolerance floor for a rate (unit ``%``), in points."""
    fc_band_floor_default: float = Field(default=0.0, ge=0)
    """Tolerance floor for other units (in the unit of the fact)."""
    fc_verdict_ttl_days: str = ""
    """JSON object overriding the validity of a verdict by claim type, in days."""
    fc_level_budgets_usd: str = '{"N0": 1, "N1": 5, "N2": 10, "N3": 20, "N4": 15}'
    """Monthly caps of the budget scopes ``level:N0..N4`` created by ``tower llm seed``."""
    fc_insee_indicators: str = ""
    """JSON list of tracked INSEE indicators fed automatically into reference facts."""
    fc_external_factcheck_lookup: bool = True
    """E3 looks up existing fact-checks (Google Fact Check Tools) for new groups."""

    # --- Fact-check V2 (lot 5: mass flow) ----
    fc_mass_flow: bool = True
    """Extract N1 contents in micro-batches (lot 5). False: E1 classifies only (lot 4)."""
    fc_batch_size: int = Field(default=10, ge=1, le=12)
    fc_batch_max_tokens: int = Field(default=2500, ge=200, le=8000)
    fc_batch_max_wait_s: int = Field(default=21600, ge=60)
    """A batch leaves after this delay even if it is not full."""
    fc_batch_dissimilarity: float = Field(default=0.6, gt=0, le=1)
    """Two posts of a batch never have a cosine above this value."""
    fc_canary_rate: float = Field(default=0.01, ge=0, le=0.5)
    fc_solo_audit_rate: float = Field(default=0.02, ge=0, le=0.5)

    # --- Knowledge sources (Atlas) -------------------------------------------------
    google_api_key: SecretStr | None = None
    """Google Fact Check Tools API key (``claims:search``)."""
    brave_api_key: SecretStr | None = None
    """Brave Search API subscription token."""
    piste_client_id: SecretStr | None = None
    piste_client_secret: SecretStr | None = None
    """Légifrance through PISTE (OAuth2 client credentials)."""
    piste_sandbox: bool = False
    """Use the PISTE sandbox endpoints instead of production."""
    insee_api_key: SecretStr | None = None
    """Unused: the public BDM host (bdm.insee.fr) needs no key. Kept so a configured value
    does not break the settings."""
    insee_series: str = ""
    """JSON object ``{"keyword": "idbank"}`` of the INSEE BDM series used by the selector.
    Empty: the packaged list (``core/adapters/knowledge/insee_series.json``); ``{}``
    disables the source."""
    atlas_wikipedia_concurrency: int = Field(default=3, ge=1, le=3)
    """Concurrent Wikimedia requests per process (Wikimedia limit: 3)."""
    atlas_cache_ttl_s: int = Field(default=7 * 86400, ge=60)
    """Default freshness of ``source_cache`` entries (search results: 1 day)."""
    atlas_http_timeout_s: float = Field(default=10.0, gt=0)
    # Lot 6: complete Atlas (service ``atlas`` for the synchronizations)
    atlas_legi_base_url: str = "https://echanges.dila.gouv.fr/OPENDATA/LEGI/"
    """DILA open-data directory of the LEGI archives (global dump + daily diffs)."""
    atlas_legi_texts: str = ""
    """Comma-separated LEGI text ids mirrored; empty = the priority codes
    (``LEGI_PRIORITY_TEXTS``: penal, criminal procedure, civil, labour, CESEDA, electoral,
    public health, internal security, Constitution)."""
    atlas_legi_max_archive_mb: int = Field(default=2000, ge=1)
    """Download refused above this size (the global dump is about 1.3 GB)."""
    atlas_news_poll_s: int = Field(default=900, ge=60)
    atlas_news_retention_days: int = Field(default=90, ge=1)
    atlas_news_max_items: int = Field(default=50, ge=1, le=500)
    """Items read per feed and poll (newest first)."""
    atlas_news_concurrency: int = Field(default=4, ge=1, le=16)
    atlas_stat_indicators: str = ""
    """JSON list of the international indicators (Eurostat, World Bank, OECD, IMF) used by
    the selector and fed daily as pending reference facts (docs/configuration.md)."""
    atlas_on_demand_legal: str = "eurlex,fedlex,canada_laws,boe"
    """Free on-demand legal adapters enabled (cached in ``source_cache``)."""
    atlas_gdelt_enabled: bool = True
    """GDELT DOC 2.0 (free, no key; one request per 5 s at most)."""

    # --- Budgets ---------------------------------------------------------------
    budget_reservation_ttl_s: int = Field(default=1800, ge=60)
    """A budget/free-allocation reservation not settled after this delay is released."""

    # --- Radar (X official API, hangar service ``radar``) -----------------------
    x_bearer_token: SecretStr | None = None
    """App-only bearer token of the X API (secret, never logged)."""
    x_api_base: str = "https://api.x.com"
    """Base URL of the X API (a local fake server in smoke tests)."""
    x_price_post_read_usd: float = Field(default=0.005, ge=0)
    x_price_user_read_usd: float = Field(default=0.010, ge=0)
    x_monthly_cap_usd: float = Field(default=20.0, ge=0)
    """Initial ``provider:x`` cap created by ``tower llm seed`` (then edited in base)."""
    radar_max_results: int = Field(default=20, ge=5, le=100)
    """Posts requested per timeline page (X bounds: 5..100)."""
    radar_max_pages: int = Field(default=3, ge=1, le=10)
    """Timeline pages read per poll job at most."""
    radar_exclude: str = "retweets"
    """``exclude`` of the timeline call: ``retweets``, ``replies``, both or empty."""
    radar_interval_high_s: int = Field(default=120, ge=30)
    """Base interval for priority >= 50."""
    radar_interval_normal_s: int = Field(default=600, ge=30)
    """Base interval for priority 0..49."""
    radar_interval_low_s: int = Field(default=1800, ge=30)
    """Base interval for priority < 0."""
    radar_interval_min_s: int = Field(default=60, ge=30)
    radar_interval_max_s: int = Field(default=21600, ge=60)
    radar_expected_posts_per_poll: float = Field(default=2.0, gt=0)
    """Average posts returned by one poll (an empty read costs nothing on X): sizes the
    daily poll allowance (remaining budget / days left / average cost)."""
    radar_schedule_batch: int = Field(default=100, ge=1, le=1000)
    """Poll jobs enqueued per scheduling round at most."""

    # --- Badges (hangar service ``badges``, gate lookup) -------------------------
    badges_wikidata_scopes: str = "Q142,Q31,Q39,Q16,Q32,Q235,intl"
    """Wikidata import scopes: country QIDs (citizenship P27 for people, country P17 for
    organisations) and ``intl`` (international organisations). Empty: no automatic import."""
    badges_wikidata_interval_s: int = Field(default=604_800, ge=3600)
    """Delay between two imports of a scope (weekly by default)."""
    badges_wikidata_stale_days: int = Field(default=30, ge=7)
    """A Wikidata badge no longer seen for this many days is revoked (while imports run)."""
    badges_wikidata_endpoint: str = "https://query.wikidata.org/sparql"
    """SPARQL endpoint (a local fake server in smoke tests)."""
    badges_x_daily_checks: int = Field(default=500, ge=0)
    """X accounts checked per UTC day at most (government verification); 0 disables."""
    badges_x_recheck_days: int = Field(default=30, ge=1)
    """An account is checked again on X after this many days (hints and badges)."""
    badges_lookup_max_age_s: int = Field(default=300, ge=0, le=86_400)
    """``Cache-Control: max-age`` of the public badge lookup."""
    public_gate_url: str | None = Field(default=None, pattern=r"^https://[^/\s]+$")
    """Public https origin of gate (no trailing slash), used to build the ``logo_url`` of
    organisation icons stored by Tower. Without it, ``tower badges seed`` fetches none."""

    # --- intercom (Discord bot) -------------------------------------------------
    discord_token: SecretStr | None = None
    discord_guild_id: int | None = None
    """Guild where slash commands are synced (instant); global sync when empty."""
    discord_channel_incidents: int | None = None
    discord_channel_budget: int | None = None
    discord_channel_cases: int | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "TOWER_DISCORD_CHANNEL_CASES", "TOWER_DISCORD_CHANNEL_DOSSIERS"
        ),
    )
    """Text channel of case cards: fallback when no forum is configured."""
    discord_forum_cases: int | None = None
    """Forum of cases: one post per case (preferred over the text channel)."""
    discord_channel_admin: int | None = None
    discord_security_channel_id: int | None = None
    """Owners' alert channel for security events (ip shown there only); None = disabled."""
    gate_url: str = "http://localhost:8000"
    gate_token: SecretStr | None = None
    """Service token of the bot (scopes: see docs/intercom.md)."""
    intercom_cursor_name: str = "intercom"
    discord_locale: str = "en"
    """Deprecated, ignored: public messages are always in English (readers unknown);
    replies follow the member's Discord language."""

    # --- Railway (read-only)----------------------------------------------
    railway_replica_id: str | None = Field(
        default=None, validation_alias=AliasChoices("RAILWAY_REPLICA_ID")
    )
    railway_deployment_id: str | None = Field(
        default=None, validation_alias=AliasChoices("RAILWAY_DEPLOYMENT_ID")
    )

    @model_validator(mode="after")
    def _no_fake_in_prod(self) -> Settings:
        if self.llm_fake and self.env == "prod":
            raise ValueError("TWR-FCK-016: TOWER_LLM_FAKE is refused when TOWER_ENV=prod")
        return self

    @field_validator("admin_discord_ids", mode="before")
    @classmethod
    def _admin_ids(cls, v: object) -> object:
        if isinstance(v, str):
            return [int(part) for part in _split(v)]
        if isinstance(v, int):
            return [v]
        return v

    @field_validator("log_level")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()

    # --- Derived values------------------------------------------------------
    @property
    def effective_log_format(self) -> LogFormat:
        if self.log_format is not None:
            return self.log_format
        return "console" if self.env == "dev" else "json"

    @property
    def service_names(self) -> list[str]:
        return _split(self.services)

    @property
    def queue_names(self) -> list[str]:
        return _split(self.queues)

    @property
    def fc_language_list(self) -> list[str]:
        return [lang.lower() for lang in _split(self.fc_languages)]

    @property
    def fc_reference_lang_list(self) -> list[str]:
        return [lang.lower() for lang in _split(self.fc_reference_langs)]

    @property
    def web_origin_set(self) -> frozenset[str]:
        """Trusted website origins: CORS with credentials, cookie writes, return URLs."""
        origins = {o.rstrip("/").lower() for o in self.cors_origin_list}
        if self.web_url:
            from urllib.parse import urlsplit

            parts = urlsplit(self.web_url)
            origins.add(f"{parts.scheme}://{parts.netloc}".lower())
        return frozenset(origins)

    @property
    def secure_policy(self) -> SecurePolicy:
        return SecurePolicy(
            presence=self.auth_secure_presence_seconds,
            idle=self.auth_secure_idle_seconds,
            max_age=self.auth_secure_max_seconds,
        )

    @property
    def api_audiences(self) -> tuple[str, ...]:
        """Audiences accepted on the REST API for OAuth access tokens."""
        base = self.public_url.rstrip("/")
        return (base,) if base else ()

    @property
    def webauthn_origin_list(self) -> list[str]:
        raw = self.webauthn_origins or ",".join(sorted(self.web_origin_set))
        return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return _split(self.cors_origins)

    @property
    def sqlalchemy_url(self) -> str:
        """URL for SQLAlchemy (asyncpg driver), without parameters asyncpg does not know."""
        scheme, rest = _normalized(self.database_url)
        return f"postgresql+asyncpg{rest}" if scheme else rest

    def sqlalchemy_url_for(self, url: str) -> str:
        """Same normalisation for another database URL (ops executor)."""
        scheme, rest = _normalized(url)
        return f"postgresql+asyncpg{rest}" if scheme else rest

    @property
    def asyncpg_dsn(self) -> str:
        """Raw DSN for a direct asyncpg connection (LISTEN)."""
        _, rest = _normalized(self.database_url)
        return f"postgresql{rest}"

    @property
    def db_ssl(self) -> bool | None:
        mode = dict(parse_qsl(urlsplit(self.database_url).query)).get("sslmode")
        if mode is None:
            return None
        return mode not in {"disable", "allow"}

    @property
    def badges_wikidata_scope_list(self) -> list[str]:
        return _split(self.badges_wikidata_scopes)

    @property
    def radar_exclude_list(self) -> list[str]:
        return _split(self.radar_exclude)

    @property
    def instance_id(self) -> str:
        """Human-readable instance identifier (worker id, application_name)."""
        replica = (self.railway_replica_id or "local")[:8]
        return f"{self.process}-{replica}"


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _normalized(url: str) -> tuple[str, str]:
    """Return (original scheme, rest of the URL from ``://``), without ``sslmode``."""
    parts = urlsplit(url)
    if parts.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"}:
        raise ValueError(f"Expected a PostgreSQL URL, got scheme {parts.scheme!r}")
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if k != "sslmode"])
    rebuilt = urlunsplit(("x", parts.netloc, parts.path, query, parts.fragment))
    return parts.scheme, rebuilt[1:]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
