"""Catalog of the Tower's error codes.

Format: ``TWR-<DOMAIN>-<NNN>``. A code is **stable**: it is never renumbered or reused
(clients, the bot and log searches rely on it). To retire a code, mark it
``deprecated`` without deleting it.

- ``http_status``: status returned by gate when the error reaches the API.
- ``severity``: log level and alert threshold (≥ error: published incident).
- ``store``: the occurrence is recorded in ``error_reports`` (aggregated by fingerprint).
  Client errors (4xx) are not stored: they are only logged.

The page ``docs/errors.md`` is generated from this file (``tower errors catalog``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return ["info", "warning", "error", "critical"].index(self.value)


@dataclass(frozen=True, slots=True)
class ErrorCode:
    code: str
    title: str
    http_status: int = 500
    severity: Severity = Severity.ERROR
    store: bool = False
    retryable: bool = False
    hint: str = ""
    deprecated: bool = False

    def __str__(self) -> str:
        return self.code


CATALOG: dict[str, ErrorCode] = {}


def _define(code: str, title: str, **kwargs: object) -> ErrorCode:
    if code in CATALOG:
        raise ValueError(f"Duplicate error code: {code}")
    entry = ErrorCode(code, title, **kwargs)  # type: ignore[arg-type]
    CATALOG[code] = entry
    return entry


_INFO, _WARN, _ERR, _CRIT = Severity.INFO, Severity.WARNING, Severity.ERROR, Severity.CRITICAL

# --- GEN: general --------------------------------------------------------------
GEN_INVALID_INPUT = _define("TWR-GEN-001", "Invalid input", http_status=422, severity=_INFO)
GEN_NOT_FOUND = _define("TWR-GEN-002", "Resource not found", http_status=404, severity=_INFO)
GEN_CONFLICT = _define(
    "TWR-GEN-003",
    "Concurrent modification (stale version)",
    http_status=409,
    severity=_INFO,
    hint="Re-read the resource, then resend with the new version.",
)
GEN_RATE_LIMITED = _define("TWR-GEN-004", "Too many requests", http_status=429, severity=_INFO)
GEN_AMBIGUOUS_ID = _define(
    "TWR-GEN-005",
    "Identifier prefix matches several items",
    http_status=409,
    severity=_INFO,
    hint="Type more characters of the identifier.",
)

# --- AUTH: authentication and authorization ----------------------------------
AUTH_INVALID_TOKEN = _define(
    "TWR-AUTH-001", "Service token invalid or revoked", http_status=401, severity=_WARN
)
AUTH_ACTING_WITHOUT_TOKEN = _define(
    "TWR-AUTH-002",
    "X-Acting-Discord-Id provided without service token",
    http_status=401,
    severity=_WARN,
)
AUTH_BAD_ACTING_ID = _define(
    "TWR-AUTH-003", "X-Acting-Discord-Id invalid", http_status=401, severity=_WARN
)
AUTH_UNKNOWN_STAFF = _define(
    "TWR-AUTH-004",
    "Staff member unknown or inactive",
    http_status=403,
    severity=_WARN,
    deprecated=True,
    hint="Replaced by accounts: a Discord ID acting through the bot gets an account.",
)
AUTH_FORBIDDEN = _define("TWR-AUTH-005", "Missing permission", http_status=403, severity=_INFO)
AUTH_SECURE_SESSION_REQUIRED = _define(
    "TWR-AUTH-006",
    "Critical permission needs a secure session",
    http_status=403,
    severity=_INFO,
    hint="Open a secure session on the website (second factor). Critical permissions are "
    "never usable through the bot, an OAuth client (MCP) or a normal session.",
)
AUTH_SESSION_INVALID = _define(
    "TWR-AUTH-007", "Session invalid, expired or revoked", http_status=401, severity=_INFO
)
AUTH_PROVIDER_UNAVAILABLE = _define(
    "TWR-AUTH-008",
    "Sign-in method unknown or not configured",
    http_status=404,
    severity=_INFO,
    hint="Each provider is enabled by its TOWER_AUTH_<PROVIDER>_CLIENT_ID/SECRET pair.",
)
AUTH_PROVIDER_FAILED = _define(
    "TWR-AUTH-009",
    "Sign-in with the external provider failed",
    http_status=400,
    severity=_WARN,
    store=True,
    hint="Code exchange or profile read refused by the provider; check the client "
    "credentials and the redirect URL registered at the provider.",
)
AUTH_CHALLENGE_INVALID = _define(
    "TWR-AUTH-010",
    "Challenge or link invalid, expired or already used",
    http_status=400,
    severity=_INFO,
)
AUTH_FACTOR_REJECTED = _define(
    "TWR-AUTH-011", "Second factor or passkey rejected", http_status=401, severity=_WARN
)
AUTH_TOO_MANY_ATTEMPTS = _define(
    "TWR-AUTH-012", "Too many attempts, try again later", http_status=429, severity=_WARN
)
AUTH_IDENTITY_TAKEN = _define(
    "TWR-AUTH-013",
    "This sign-in identity is already linked to another account",
    http_status=409,
    severity=_INFO,
)
AUTH_LAST_METHOD = _define(
    "TWR-AUTH-014", "The last sign-in method cannot be removed", http_status=409, severity=_INFO
)
AUTH_RECENT_LOGIN_REQUIRED = _define(
    "TWR-AUTH-015",
    "A recent sign-in is required",
    http_status=401,
    severity=_INFO,
    hint="Sign in again, then retry within TOWER_AUTH_RECENT_LOGIN_SECONDS.",
)
AUTH_BAD_ORIGIN = _define(
    "TWR-AUTH-016",
    "Request origin not allowed for a cookie session",
    http_status=403,
    severity=_WARN,
    hint="Cookie-authenticated writes must come from an origin in TOWER_WEB_ORIGINS.",
)
AUTH_DISPOSABLE_EMAIL = _define(
    "TWR-AUTH-017", "Disposable e-mail addresses are refused", http_status=422, severity=_INFO
)
AUTH_SIGNUP_LIMIT = _define(
    "TWR-AUTH-018",
    "Too many accounts created from this network today",
    http_status=429,
    severity=_INFO,
    hint="TOWER_AUTH_SIGNUPS_PER_IP_PER_DAY.",
)
AUTH_FACTOR_MISSING = _define(
    "TWR-AUTH-019",
    "No suitable second factor is registered",
    http_status=409,
    severity=_INFO,
    hint="Register a security key or passkey (or an authenticator app, except for "
    "ops:execute) first.",
)
AUTH_NOT_CONFIGURED = _define(
    "TWR-AUTH-020",
    "Authentication setting missing",
    http_status=503,
    severity=_ERR,
    store=True,
    hint="TOWER_AUTH_ENCRYPTION_KEY (TOTP), TOWER_WEBAUTHN_RP_ID/ORIGINS, TOWER_PUBLIC_URL "
    "or the SMTP settings, depending on the feature.",
)
AUTH_CONFIRMATION_REQUIRED = _define(
    "TWR-AUTH-021",
    "This action must be confirmed with a security key",
    http_status=403,
    severity=_INFO,
    hint="Request a confirmation challenge (POST /v1/auth/confirmations), sign it with "
    "the key, then resend the action with X-Tower-Confirmation.",
)

# --- DOS: cases ------------------------------------------------------------
DOS_NOT_FOUND = _define("TWR-DOS-001", "Case not found", http_status=404, severity=_INFO)
DOS_INVALID_TRANSITION = _define(
    "TWR-DOS-002", "Forbidden status transition", http_status=409, severity=_INFO
)
DOS_BAD_PUBLICATION_URL = _define(
    "TWR-DOS-003",
    "Invalid X publication link",
    http_status=422,
    severity=_INFO,
    hint="Expected format: https://x.com/<account>/status/<id>",
)
DOS_PUBLICATION_URL_REQUIRED = _define(
    "TWR-DOS-004", "X publication link required", http_status=422, severity=_INFO
)
DOS_PUBLICATION_URL_UNEXPECTED = _define(
    "TWR-DOS-005",
    "Publication link only accepted for published status",
    http_status=422,
    severity=_INFO,
)
DOS_BAD_PRIORITY = _define(
    "TWR-DOS-006", "Priority out of bounds (-100..100)", http_status=422, severity=_INFO
)
DOS_BAD_THREAD_ID = _define(
    "TWR-DOS-007", "Invalid Discord thread id", http_status=422, severity=_INFO
)
DOS_BAD_SEARCH = _define(
    "TWR-DOS-008",
    "Invalid case search",
    http_status=422,
    severity=_INFO,
    hint="Check the date range (since <= until) and the page depth (page * per_page).",
)
DOS_KIND_NOT_CREATABLE = _define(
    "TWR-DOS-009",
    "Case kind cannot be created",
    http_status=422,
    severity=_INFO,
    hint="Moderation cases are out of scope for now; only fact_check cases can be opened.",
    deprecated=True,
)
DOS_FRAMING_REQUIRED = _define(
    "TWR-DOS-010",
    "Case framing must be written first",
    http_status=409,
    severity=_INFO,
    hint="Write the neutral claim, the truth conditions and the starting intuition "
    "(PUT /v1/cases/{id}/framing) before adding evidence or a verdict.",
)
DOS_BAD_FRAMING = _define("TWR-DOS-011", "Invalid case framing", http_status=422, severity=_INFO)
DOS_REVISION_REASON_REQUIRED = _define(
    "TWR-DOS-012",
    "A reason is required to change the framing after research started",
    http_status=422,
    severity=_INFO,
)
DOS_BAD_EVIDENCE = _define("TWR-DOS-013", "Invalid evidence", http_status=422, severity=_INFO)
DOS_NOT_INVESTIGATOR = _define(
    "TWR-DOS-014",
    "Only the case investigator can do this",
    http_status=403,
    severity=_INFO,
    hint="Take the case first (transition to investigating).",
)
DOS_BAD_VERDICT = _define(
    "TWR-DOS-015",
    "Verdict breaks the methodology rules",
    http_status=422,
    severity=_INFO,
    hint="See docs/methodologie.md, section 4: four verdicts, context coherence, "
    "mechanism of a misleading verdict.",
)
DOS_ORIENTATION_INCOMPLETE = _define(
    "TWR-DOS-016",
    "Orientation check incomplete",
    http_status=422,
    severity=_INFO,
    hint="The six orientation tests must all be checked before review.",
)
DOS_INSUFFICIENT_EVIDENCE = _define(
    "TWR-DOS-017",
    "Not enough evidence for this verdict",
    http_status=422,
    severity=_INFO,
    hint="A true or false verdict needs one accepted primary source, or two accepted "
    "independent sources.",
)
DOS_REVIEW_BY_DRAFTER = _define(
    "TWR-DOS-018",
    "The writer cannot review or validate their own verdict",
    http_status=403,
    severity=_INFO,
)
DOS_BAD_REVIEW = _define("TWR-DOS-019", "Invalid review", http_status=422, severity=_INFO)
DOS_REVIEW_REQUIRED = _define(
    "TWR-DOS-020",
    "An approving review by another person is required",
    http_status=409,
    severity=_INFO,
)
DOS_NO_VERDICT = _define(
    "TWR-DOS-021", "The case has no verdict at this stage", http_status=409, severity=_INFO
)
DOS_REASON_REQUIRED = _define(
    "TWR-DOS-022", "A reason is required for this action", http_status=422, severity=_INFO
)
DOS_BAD_QUEUE_CHANGE = _define(
    "TWR-DOS-023", "Invalid queue change", http_status=422, severity=_INFO
)
DOS_CONTRIBUTION_NOT_FOUND = _define(
    "TWR-DOS-024", "Contribution not found", http_status=404, severity=_INFO
)
DOS_CONTRIBUTION_DECIDED = _define(
    "TWR-DOS-025", "Contribution already decided", http_status=409, severity=_INFO
)
DOS_BAD_CORRECTION = _define("TWR-DOS-026", "Invalid correction", http_status=422, severity=_INFO)
DOS_NO_CONTENT = _define(
    "TWR-DOS-027",
    "The case has no content to investigate",
    http_status=409,
    severity=_INFO,
)
DOS_NOT_CONTRIBUTOR = _define(
    "TWR-DOS-028",
    "Only the contributor can edit or withdraw this contribution",
    http_status=403,
    severity=_INFO,
)

# --- DSC: case discussions ------------------------------------------------------
DSC_BAD_MESSAGE = _define(
    "TWR-DSC-001", "Invalid discussion message", http_status=422, severity=_INFO
)
DSC_NOT_FOUND = _define(
    "TWR-DSC-002", "Discussion message not found", http_status=404, severity=_INFO
)
DSC_THREAD_CLOSED = _define(
    "TWR-DSC-003",
    "The discussion of this case is closed",
    http_status=409,
    severity=_INFO,
)
DSC_SLOW_MODE = _define(
    "TWR-DSC-004",
    "Slow mode: wait before posting again on this discussion",
    http_status=429,
    severity=_INFO,
    retryable=True,
    hint="The context gives the seconds to wait (retry_after_s).",
    deprecated=True,
)
DSC_BAD_PARENT = _define(
    "TWR-DSC-005",
    "Invalid reply: the parent message is not a visible message of this case",
    http_status=422,
    severity=_INFO,
)
DSC_NOT_RESPONDABLE = _define(
    "TWR-DSC-006",
    "Only method objections and correction requests receive a team response",
    http_status=409,
    severity=_INFO,
    deprecated=True,
)
DSC_OWN_MESSAGE = _define(
    "TWR-DSC-007",
    "You cannot respond to, transfer or report your own message this way",
    http_status=403,
    severity=_INFO,
    deprecated=True,
)
DSC_NOT_TRANSFERABLE = _define(
    "TWR-DSC-008",
    "Only a sourced, visible element for or against the claim can be transferred",
    http_status=409,
    severity=_INFO,
    deprecated=True,
)
DSC_ALREADY_REPORTED = _define(
    "TWR-DSC-009",
    "You already reported this message",
    http_status=409,
    severity=_INFO,
    deprecated=True,
)
DSC_REPORT_NOT_FOUND = _define(
    "TWR-DSC-010",
    "Discussion report not found or already handled",
    http_status=404,
    severity=_INFO,
    deprecated=True,
)
DSC_BAD_SETTINGS = _define(
    "TWR-DSC-011", "Invalid discussion settings", http_status=422, severity=_INFO
)
DSC_ACCOUNT_REQUIRED = _define(
    "TWR-DSC-012",
    "Signing in is required to write in a discussion",
    http_status=401,
    severity=_INFO,
)
DSC_BAD_REACTION = _define(
    "TWR-DSC-013",
    "Invalid reaction (one emoji or a :shortcode:)",
    http_status=422,
    severity=_INFO,
)
DSC_TOO_MANY_REACTIONS = _define(
    "TWR-DSC-014", "Too many distinct reactions on this message", http_status=409, severity=_INFO
)

# --- EVT: event bus ----------------------------------------------------
EVT_BAD_CURSOR = _define("TWR-EVT-001", "Invalid event cursor", http_status=422, severity=_INFO)
EVT_CONSUMER_FAILED = _define(
    "TWR-EVT-002",
    "Event consumer failed (batch replayed)",
    severity=_ERR,
    store=True,
    retryable=True,
    hint="The cursor does not advance while the batch fails: fix the handler.",
)
EVT_BAD_CURSOR_NAME = _define(
    "TWR-EVT-003",
    "Invalid client cursor name (1-64 chars: a-z, 0-9, '.', '_', '-')",
    http_status=422,
    severity=_INFO,
)

# --- JOB: job queue -----------------------------------------------------
JOB_UNKNOWN_KIND = _define(
    "TWR-JOB-001",
    "No handler for this job type",
    severity=_ERR,
    store=True,
    hint="The service is not enabled in TOWER_SERVICES on this replica.",
)
JOB_EXHAUSTED = _define("TWR-JOB-002", "Job failed after last attempt", severity=_ERR, store=True)
JOB_PERMANENT = _define(
    "TWR-JOB-003", "Job failed permanently (PermanentError)", severity=_ERR, store=True
)
JOB_LEASE_EXPIRED = _define(
    "TWR-JOB-004",
    "Lease expired: worker lost (OOM, hard kill)",
    severity=_WARN,
    store=True,
    retryable=True,
    hint="Check the replica's memory and drainingSeconds on Railway.",
)
JOB_TIMEOUT = _define(
    "TWR-JOB-005",
    "Job interrupted: execution timeout exceeded",
    severity=_WARN,
    store=True,
    retryable=True,
)
JOB_ATTEMPT_FAILED = _define(
    "TWR-JOB-006",
    "Job attempt failed, retry scheduled",
    severity=_WARN,
    store=True,
    retryable=True,
)
JOB_STATUS_UPDATE_FAILED = _define(
    "TWR-JOB-007",
    "Unable to record job result",
    severity=_ERR,
    store=True,
    hint="The reaper will requeue the job when the lease expires.",
)

# --- DB: database ------------------------------------------------------
DB_UNAVAILABLE = _define(
    "TWR-DB-001",
    "Database unavailable",
    http_status=503,
    severity=_CRIT,
    store=True,
    retryable=True,
)
DB_LISTENER_DOWN = _define(
    "TWR-DB-002",
    "LISTEN connection lost (reconnecting)",
    severity=_WARN,
    store=True,
    retryable=True,
)

# --- MNT: maintenance ---------------------------------------------------------
MNT_TASK_FAILED = _define("TWR-MNT-001", "Maintenance task failed", severity=_ERR, store=True)
MNT_RESERVATIONS_RELEASED = _define(
    "TWR-MNT-002",
    "Expired budget reservations released",
    severity=_WARN,
    store=True,
    hint="A process died between reserving and settling a cost; the hold was released.",
)

# --- INT: internal ----------------------------------------------------------------
INT_UNEXPECTED = _define(
    "TWR-INT-001",
    "Unexpected internal error",
    severity=_ERR,
    store=True,
    hint="Look up the fingerprint in error_reports or the request_id in Railway logs.",
)
INT_SERVICE_CRASHED = _define(
    "TWR-INT-002", "Background task of a process stopped on error", severity=_CRIT, store=True
)

# --- LLM: model router and providers ----------------------------------------------
LLM_BUDGET_EXHAUSTED = _define(
    "TWR-LLM-001",
    "LLM budget exhausted for the current period",
    http_status=503,
    severity=_WARN,
    retryable=True,
    hint="Jobs retry at the start of the next period; raise the cap in budget_counters if needed.",
)
LLM_NO_ROUTE = _define(
    "TWR-LLM-002",
    "No active model route for this role and level",
    severity=_ERR,
    store=True,
    hint="Run `tower llm seed` or add a route in llm_routes.",
)
LLM_UNKNOWN_PROMPT = _define(
    "TWR-LLM-003",
    "Unknown prompt id",
    severity=_ERR,
    store=True,
    hint="Add src/tower/services/<service>/prompts/<prompt_id>.md.",
)
LLM_ALL_REFUSED = _define(
    "TWR-LLM-004",
    "Every model of the route refused the request",
    http_status=422,
    severity=_WARN,
    store=True,
    hint="Sensitive topic: flag the item for a human reviewer.",
)
LLM_INVALID_OUTPUT = _define(
    "TWR-LLM-005",
    "No schema-valid output from any model of the route",
    severity=_ERR,
    store=True,
    retryable=True,
    hint="Check the prompt and the schema; compare the stored outputs in llm_calls.",
)
LLM_PROVIDER_UNAVAILABLE = _define(
    "TWR-LLM-006",
    "Model provider temporarily unavailable (rate limit, timeout, 5xx)",
    http_status=503,
    severity=_WARN,
    retryable=True,
)
LLM_PROVIDER_FATAL = _define(
    "TWR-LLM-007",
    "Model provider rejected the request (authentication, bad request)",
    severity=_ERR,
    store=True,
    hint="Check the API key and the request parameters of the route.",
)
LLM_PROVIDER_NOT_CONFIGURED = _define(
    "TWR-LLM-008",
    "No API key configured for the provider required by the route",
    severity=_ERR,
    store=True,
    hint="Set TOWER_OPENAI_API_KEY, TOWER_OPENAI_API_KEY_SHARED or TOWER_ANTHROPIC_API_KEY.",
)
LLM_UNKNOWN_MODEL = _define(
    "TWR-LLM-009",
    "Route references an unknown or inactive model",
    severity=_ERR,
    store=True,
    hint="Run `tower llm seed` or fix llm_routes.",
)

# --- ING: ingestion ------------------------------------------------------------------
ING_INVALID_INSTALLATION_TOKEN = _define(
    "TWR-ING-001",
    "Invalid installation token",
    http_status=401,
    severity=_INFO,
    hint="X-Installation-Token: base64url, 22 to 64 characters.",
)
ING_QUOTA_EXCEEDED = _define(
    "TWR-ING-002",
    "Daily ingestion quota exceeded for this installation",
    http_status=429,
    severity=_INFO,
    hint="The quota resets at 00:00 UTC.",
)
ING_BATCH_TOO_LARGE = _define(
    "TWR-ING-003", "Too many items in the batch", http_status=422, severity=_INFO
)
ING_BODY_TOO_LARGE = _define(
    "TWR-ING-004", "Request body too large", http_status=413, severity=_INFO
)
ING_UNKNOWN_PLATFORM = _define("TWR-ING-005", "Unknown platform", http_status=422, severity=_INFO)
ING_BAD_EXTERNAL_ID = _define(
    "TWR-ING-006", "Invalid platform identifier", http_status=422, severity=_INFO
)
ING_RATE_LIMITED = _define(
    "TWR-ING-007", "Too many ingestion requests", http_status=429, severity=_INFO
)
ING_WATCHED_NOT_FOUND = _define(
    "TWR-ING-008", "Watched account not found", http_status=404, severity=_INFO
)
ING_WATCHED_EXISTS = _define(
    "TWR-ING-009", "Account is already on the watchlist", http_status=409, severity=_INFO
)
ING_PARTITION_MISSING = _define(
    "TWR-ING-010",
    "No observations partition for this timestamp",
    http_status=503,
    severity=_ERR,
    store=True,
    retryable=True,
    hint="The ingest service creates partitions ahead; check that a hangar runs it.",
)
ING_BAD_FILTERS = _define(
    "TWR-ING-011", "Invalid extension filter definition", http_status=422, severity=_INFO
)
ING_CONTENT_MISMATCH = _define(
    "TWR-ING-012",
    "Extension content contradicts the public embed of the post",
    severity=_WARN,
    store=True,
    hint="Text or author declared by an installation differs from X: possible forged "
    "submission. The content is marked mismatch and never opens a targeted fact-check.",
)
ING_EMBED_UNAVAILABLE = _define(
    "TWR-ING-013",
    "Public embed (X oEmbed) unavailable",
    severity=_WARN,
    store=True,
    retryable=True,
    hint="Network error, 5xx or 403 from publish.x.com; the content stays unverified.",
)
ING_EMBED_RATE_LIMITED = _define(
    "TWR-ING-014",
    "Public embed (X oEmbed) rate limited: verification paused",
    severity=_WARN,
    store=True,
    retryable=True,
    hint="Lower TOWER_OEMBED_PER_MINUTE if it recurs.",
)

# --- WEB: outbound HTTP fetches ------------------------------------------------------
WEB_BLOCKED_URL = _define(
    "TWR-WEB-001",
    "URL refused (scheme, port or non-public address)",
    http_status=422,
    severity=_WARN,
    hint="SSRF protection: only public http(s) addresses are fetched.",
)
WEB_TOO_LARGE = _define("TWR-WEB-002", "Fetched content exceeds the size cap", severity=_INFO)
WEB_BAD_CONTENT_TYPE = _define("TWR-WEB-003", "Content type not allowed", severity=_INFO)
WEB_ROBOTS_DISALLOWED = _define("TWR-WEB-004", "Disallowed by robots.txt", severity=_INFO)
WEB_FETCH_FAILED = _define(
    "TWR-WEB-005",
    "Fetch failed (network, timeout, too many redirects, HTTP error)",
    severity=_WARN,
    retryable=True,
)

# --- RAD: radar (official platform APIs) ---------------------------------------------
RAD_AUTH_FAILED = _define(
    "TWR-RAD-001",
    "Platform API refused the credentials (401/403)",
    http_status=502,
    severity=_ERR,
    store=True,
    hint="Check TOWER_X_BEARER_TOKEN and the app's access level on the developer portal.",
)
RAD_RATE_LIMITED = _define(
    "TWR-RAD-002",
    "Platform API rate limit reached (429)",
    http_status=503,
    severity=_INFO,
    retryable=True,
    hint="The job waits until the reset time given by the API.",
)
RAD_UNAVAILABLE = _define(
    "TWR-RAD-003",
    "Platform API unavailable (5xx, network, timeout)",
    http_status=503,
    severity=_WARN,
    store=True,
    retryable=True,
)
RAD_BAD_RESPONSE = _define(
    "TWR-RAD-004",
    "Unexpected platform API response",
    http_status=502,
    severity=_ERR,
    store=True,
)
RAD_BUDGET_EXHAUSTED = _define(
    "TWR-RAD-005",
    "Platform read budget exhausted for the period",
    http_status=503,
    severity=_WARN,
    retryable=True,
    hint="Reads resume next period, or raise the provider:x cap.",
)
RAD_ACCOUNT_NOT_FOUND = _define(
    "TWR-RAD-006",
    "Watched account not found on the platform",
    http_status=404,
    severity=_WARN,
    store=True,
    hint="Fix the handle with /watchlist edit, or deactivate the account.",
)
RAD_NOT_CONFIGURED = _define(
    "TWR-RAD-007",
    "Platform API credentials not configured",
    severity=_ERR,
    store=True,
    hint="Set TOWER_X_BEARER_TOKEN on the hangar replica running radar.",
)

# --- BOT: intercom (Discord bot; logged by the bot, which has no database) -----------
BOT_GATE_UNREACHABLE = _define(
    "TWR-BOT-001", "Gate unreachable from the bot", severity=_WARN, retryable=True
)
BOT_STREAM_INTERRUPTED = _define(
    "TWR-BOT-002",
    "Event stream interrupted, resuming from the cursor",
    severity=_WARN,
    retryable=True,
)
BOT_DELIVERY_FAILED = _define(
    "TWR-BOT-003", "Discord message could not be delivered", severity=_WARN, retryable=True
)
BOT_BAD_CONFIG = _define(
    "TWR-BOT-004",
    "Bot configuration missing or invalid",
    severity=_CRIT,
    hint="TOWER_DISCORD_TOKEN, TOWER_GATE_URL and TOWER_GATE_TOKEN are required.",
)

# --- FCK: fact-check pipeline -------------------------------------------------------
FCK_EXTRACTION_UNFAITHFUL = _define(
    "TWR-FCK-001",
    "Extracted claim not faithful to its post (number or entity absent, omission)",
    severity=_INFO,
    hint="The post is replayed alone; repeated failures leave it without claims.",
)
FCK_MODEL_OUTPUT_INVALID = _define(
    "TWR-FCK-002",
    "Model output rejected by a pipeline check after validation",
    severity=_WARN,
    store=True,
    retryable=True,
)
FCK_BUDGET_EXHAUSTED = _define(
    "TWR-FCK-003",
    "Model budget exhausted: the investigation waits for the next period",
    http_status=503,
    severity=_WARN,
    retryable=True,
    hint="Raise the level:N3/level:N4 or global cap with tower llm budget, or wait.",
)
FCK_INVESTIGATION_CAP = _define(
    "TWR-FCK-004",
    "Per-investigation cost cap reached: no escalation, draft flagged",
    severity=_INFO,
)
FCK_MODEL_REFUSED = _define(
    "TWR-FCK-005",
    "Every model of the route refused: the draft is flagged for the reviewer",
    severity=_WARN,
    store=True,
)
FCK_STAGE_FAILED = _define(
    "TWR-FCK-006",
    "Investigation stage failed",
    severity=_ERR,
    store=True,
    retryable=True,
)
FCK_DRAFT_NOT_FOUND = _define("TWR-FCK-007", "Draft not found", http_status=404, severity=_INFO)
FCK_DRAFT_ALREADY_REVIEWED = _define(
    "TWR-FCK-008",
    "The draft was already decided",
    http_status=409,
    severity=_INFO,
)
FCK_BAD_REVIEW = _define(
    "TWR-FCK-009",
    "Invalid review (missing veracity or note for an edit, missing reason for a rejection)",
    http_status=422,
    severity=_INFO,
)
FCK_DRAFT_QUOTA_REACHED = _define(
    "TWR-FCK-010",
    "Daily draft quota reached: the draft waits for a free slot",
    severity=_INFO,
    hint="TOWER_FC_DRAFT_DAILY_QUOTA (50 by default).",
)
FCK_CONTENT_NOT_FOUND = _define(
    "TWR-FCK-011",
    "Content not found on the platform",
    http_status=404,
    severity=_INFO,
)
FCK_BAD_URL = _define(
    "TWR-FCK-012",
    "Unsupported or invalid content URL",
    http_status=422,
    severity=_INFO,
)
FCK_VERDICT_NOT_FOUND = _define(
    "TWR-FCK-013",
    "No validated verdict for this content",
    http_status=404,
    severity=_INFO,
)
FCK_CITATION_INVALID = _define(
    "TWR-FCK-014",
    "Quote not found verbatim in its passage",
    severity=_WARN,
    store=True,
    hint="The citation is dropped from the draft; stored for prompt analysis.",
)
FCK_POST_CHANGED = _define(
    "TWR-FCK-015",
    "Post deleted or modified since its ingestion (recheck)",
    severity=_INFO,
)
FCK_FAKE_LLM_IN_PROD = _define(
    "TWR-FCK-016",
    "TOWER_LLM_FAKE is refused in production",
    severity=_CRIT,
    hint="Unset TOWER_LLM_FAKE; the fake provider is for development and smoke tests only.",
)
FCK_TRANSLATION_FAILED = _define(
    "TWR-FCK-017",
    "Note translation failed",
    severity=_WARN,
    store=True,
    retryable=True,
)
FCK_LANGUAGE_NOT_PROCESSED = _define(
    "TWR-FCK-018",
    "Content language not processed by the fact-check pipeline",
    http_status=422,
    severity=_INFO,
    hint="TOWER_FC_LANGUAGES lists the processed languages.",
)
FCK_PLATFORM_UNAVAILABLE = _define(
    "TWR-FCK-019",
    "Platform read failed during a manual request or a recheck",
    http_status=503,
    severity=_WARN,
    store=True,
    retryable=True,
)

# Lot 4: groups, reuse, reference facts, bands, profiles, levels
FCK_GROUP_NOT_FOUND = _define(
    "TWR-FCK-020", "Claim group not found", http_status=404, severity=_INFO
)
FCK_GROUP_MERGED = _define(
    "TWR-FCK-021",
    "Claim group already merged into another group",
    http_status=409,
    severity=_INFO,
    hint="Act on the group it was merged into (merged_into in the group).",
)
FCK_MERGE_CONFLICT = _define(
    "TWR-FCK-022",
    "Both groups hold active verdicts with different outcomes",
    http_status=409,
    severity=_INFO,
    hint="Expire or reject one verdict first; a merge never overrides a verdict.",
)
FCK_MERGE_DIRECTION = _define(
    "TWR-FCK-023",
    "Only the target group of a merge may hold the active verdict",
    http_status=409,
    severity=_INFO,
    hint="Merge into the group that holds the verdict.",
)
FCK_SPLIT_INVALID = _define(
    "TWR-FCK-024",
    "Invalid split (claims not active members, or the group would be empty)",
    http_status=422,
    severity=_INFO,
)
FCK_FACT_NOT_FOUND = _define(
    "TWR-FCK-025", "Reference fact not found", http_status=404, severity=_INFO
)
FCK_FACT_INVALID = _define("TWR-FCK-026", "Invalid reference fact", http_status=422, severity=_INFO)
FCK_FACT_NOT_VALIDATED = _define(
    "TWR-FCK-027",
    "Reference fact not validated by a reviewer",
    http_status=409,
    severity=_INFO,
    hint="A reference fact serves only once validated (POST /v1/reference-facts/{id}/validate).",
)
FCK_BAND_INVALID = _define(
    "TWR-FCK-028",
    "Value band cannot be validated (no validated fact, no band, or no outcome)",
    http_status=422,
    severity=_INFO,
)
FCK_PROFILE_NOT_FOUND = _define(
    "TWR-FCK-029",
    "Processing profile version not found",
    http_status=404,
    severity=_INFO,
    deprecated=True,
)
FCK_PROFILE_OUT_OF_BOUNDS = _define(
    "TWR-FCK-030",
    "Processing profile outside the safety bounds",
    http_status=422,
    severity=_INFO,
    hint="See the bounds in docs/fact-check.md (Profils et niveaux).",
    deprecated=True,
)
FCK_OVERRIDE_INVALID = _define(
    "TWR-FCK-031",
    "Invalid level override",
    http_status=422,
    severity=_INFO,
    deprecated=True,
)
FCK_OVERRIDE_NOT_FOUND = _define(
    "TWR-FCK-032",
    "Level override not found",
    http_status=404,
    severity=_INFO,
    deprecated=True,
)
FCK_EMBEDDING_FAILED = _define(
    "TWR-FCK-033",
    "Embedding request failed",
    severity=_WARN,
    store=True,
    retryable=True,
)
FCK_ARBITER_FAILED = _define(
    "TWR-FCK-034",
    "Pair arbiter failed: the pair is treated as different",
    severity=_WARN,
    store=True,
    retryable=True,
    hint="Safe default: no grouping and no reuse without the arbiter.",
)
FCK_VECTOR_EXTENSION_MISSING = _define(
    "TWR-FCK-035",
    "PostgreSQL extension pgvector (>= 0.8) is not available",
    severity=_CRIT,
    hint="Use a PostgreSQL image that ships pgvector (Railway: pgvector template).",
)
FCK_ROUTER_MODEL_INVALID = _define(
    "TWR-FCK-036",
    "Invalid E1 router model (weights, dimensions or metrics)",
    http_status=422,
    severity=_INFO,
)
FCK_REVALIDATION_FAILED = _define(
    "TWR-FCK-037",
    "Verdict revalidation failed",
    severity=_WARN,
    store=True,
    retryable=True,
)
FCK_REFERENCE_FEED_FAILED = _define(
    "TWR-FCK-038",
    "Automatic reference fact feed failed (INSEE)",
    severity=_WARN,
    store=True,
    retryable=True,
)

# Lot 5: mass flow, scheduler, light check, narratives and waves
FCK_BATCH_INVALID = _define(
    "TWR-FCK-039",
    "Batch extraction output invalid (missing or unknown post ids)",
    severity=_WARN,
    store=True,
    retryable=True,
    hint="Missing posts are replayed alone.",
)
FCK_BATCH_CONTAMINATION = _define(
    "TWR-FCK-040",
    "Batch extraction contamination detected (canary or foreign figure)",
    severity=_ERR,
    store=True,
    hint="The batch is replayed post by post; lower TOWER_FC_BATCH_SIZE if it repeats.",
)
FCK_LIGHT_CHECK_FAILED = _define(
    "TWR-FCK-041",
    "Light check (E5) failed: the group keeps its priority without signal",
    severity=_WARN,
    store=True,
    retryable=True,
    deprecated=True,
)
FCK_PROMOTION_UNCONFIRMED = _define(
    "TWR-FCK-042",
    "Promotion not confirmed by the platform (metrics read failed or below threshold)",
    severity=_INFO,
    deprecated=True,
)
FCK_NARRATIVE_NOT_FOUND = _define(
    "TWR-FCK-043",
    "Narrative not found",
    http_status=404,
    severity=_INFO,
    deprecated=True,
)
FCK_NARRATIVE_INVALID = _define(
    "TWR-FCK-044",
    "Invalid narrative operation (closed narrative, same narrative, unknown groups)",
    http_status=422,
    severity=_INFO,
    deprecated=True,
)
FCK_SCHEDULER_BACKPRESSURE = _define(
    "TWR-FCK-045",
    "Scheduler held work back: queue at capacity",
    severity=_INFO,
    deprecated=True,
)

# --- ATL: knowledge sources (Atlas) and web search ---------------------------------
ATL_SOURCE_UNAVAILABLE = _define(
    "TWR-ATL-001",
    "Knowledge source unavailable (network, timeout, 5xx): skipped",
    severity=_WARN,
    store=True,
    retryable=True,
)
ATL_RATE_LIMITED = _define(
    "TWR-ATL-002",
    "Knowledge source rate limit reached: skipped",
    severity=_INFO,
    retryable=True,
)
ATL_BAD_RESPONSE = _define(
    "TWR-ATL-003",
    "Unexpected knowledge source response",
    severity=_ERR,
    store=True,
)
ATL_NOT_CONFIGURED = _define(
    "TWR-ATL-004",
    "Knowledge source not configured (missing key): skipped",
    severity=_INFO,
    hint="TOWER_BRAVE_API_KEY, TOWER_GOOGLE_API_KEY, TOWER_PISTE_CLIENT_ID/SECRET…",
)
ATL_AUTH_FAILED = _define(
    "TWR-ATL-005",
    "Knowledge source refused the credentials",
    severity=_ERR,
    store=True,
)
ATL_REVISION_RISKY = _define(
    "TWR-ATL-006",
    "Recent Wikipedia revision with a high revert risk: last stable revision used",
    severity=_INFO,
)
ATL_SEARCH_BUDGET = _define(
    "TWR-ATL-007",
    "Search budget exhausted: web search skipped",
    severity=_WARN,
    retryable=True,
)

# Lot 6: complete Atlas
ATL_LEGI_SYNC_FAILED = _define(
    "TWR-ATL-008",
    "LEGI mirror synchronization failed",
    severity=_ERR,
    store=True,
    retryable=True,
    hint="Check that echanges.dila.gouv.fr answers; the next daily run resumes from the "
    "last applied archive (atlas_sync_state).",
)
ATL_FEED_FAILED = _define(
    "TWR-ATL-009",
    "News feed could not be read: skipped until the next poll",
    severity=_WARN,
    store=True,
    retryable=True,
)
ATL_UNSAFE_XML = _define(
    "TWR-ATL-010",
    "XML document rejected (entity declaration, external entity or size limit)",
    severity=_WARN,
    store=True,
)
ATL_NO_VALUE = _define(
    "TWR-ATL-011",
    "Statistical indicator returned no usable value",
    severity=_INFO,
)
ATL_REGISTRY_NOT_FOUND = _define(
    "TWR-ATL-012", "Registry entry not found", http_status=404, severity=_INFO
)
ATL_REGISTRY_INVALID = _define(
    "TWR-ATL-013", "Invalid registry entry", http_status=422, severity=_INFO
)
ATL_REGISTRY_CONFLICT = _define(
    "TWR-ATL-014",
    "Registry entry changed meanwhile (stale version)",
    http_status=409,
    severity=_INFO,
    hint="Re-read the entry and resend with its current version.",
)
ATL_CONTROL_SEED_FAILED = _define(
    "TWR-ATL-015",
    "Wikidata seeding of controlled_by failed",
    severity=_WARN,
    store=True,
    retryable=True,
)
ATL_IDENTITY_REFRESH_FAILED = _define(
    "TWR-ATL-016",
    "Wikidata refresh of the domain identities failed",
    severity=_WARN,
    store=True,
    retryable=True,
    hint="query.wikidata.org unreachable or slow: the job is retried, the existing "
    "identities stay in use (stale rows are purged only after 21 days).",
)
ATL_SUBJECT_SITES_FAILED = _define(
    "TWR-ATL-017",
    "Official sites of the claim's subject could not be read from Wikidata",
    severity=_INFO,
    store=True,
    retryable=True,
    hint="The investigation goes on without the first-party rule for this claim.",
)
ATL_PROPOSAL_NOT_FOUND = _define(
    "TWR-ATL-018", "Registry proposal not found", http_status=404, severity=_INFO
)
ATL_PROPOSAL_DECIDED = _define(
    "TWR-ATL-019",
    "Registry proposal already decided",
    http_status=409,
    severity=_INFO,
    hint="Only a proposal still in 'proposed' is accepted or rejected.",
)
FCK_CALIBRATION_REFUSED = _define(
    "TWR-FCK-046",
    "Not enough reviewed data to fit a model (threshold not reached): nothing produced",
    http_status=422,
    severity=_INFO,
    hint="Confidence: 200 reviews for the reduced model, 100 refusals for the full one; "
    "E1 distillation: 200 labelled cases.",
    deprecated=True,
)
FCK_CALIBRATION_NOT_FOUND = _define(
    "TWR-FCK-047",
    "Calibration model not found",
    http_status=404,
    severity=_INFO,
    deprecated=True,
)
FCK_CALIBRATION_NOT_BETTER = _define(
    "TWR-FCK-048",
    "Candidate model not activated: its measurement does not beat the current one",
    http_status=409,
    severity=_INFO,
    deprecated=True,
)
FCK_MANUAL_INVALID = _define(
    "TWR-FCK-049",
    "Invalid manual note",
    http_status=422,
    severity=_INFO,
    hint="details.field names the field; see docs/fact-check.md (Notes manuelles).",
)
FCK_BAD_INDEX_BUCKET = _define(
    "TWR-FCK-050",
    "Invalid verdict index bucket (4 lowercase hex characters) or platform",
    http_status=422,
    severity=_INFO,
    hint="Bucket = first 4 hex characters of sha256(UTF-8 native id); see docs/extension-api.md.",
)
FCK_AI_INVESTIGATIONS_DISABLED = _define(
    "TWR-FCK-051",
    "AI investigations are disabled",
    http_status=409,
    severity=_INFO,
    hint="TOWER_FC_AI_INVESTIGATIONS is false: no large-model investigation runs; "
    "see docs/configuration.md.",
)

# --- STF: team ranks and individual permissions -------------------------------
STF_NOT_RANKED = _define(
    "TWR-STF-001", "Member not ranked", http_status=404, severity=_INFO, deprecated=True
)
STF_ALREADY_RANKED = _define(
    "TWR-STF-002", "Member already ranked", http_status=409, severity=_INFO, deprecated=True
)
STF_ADMIN_PROTECTED = _define(
    "TWR-STF-003",
    "Hard-coded administrator cannot be ranked, unranked or edited",
    http_status=409,
    severity=_INFO,
    deprecated=True,
    hint="Replaced by TWR-ACC-002 (owners).",
)
STF_SELF_FORBIDDEN = _define(
    "TWR-STF-004",
    "You cannot rank or unrank yourself",
    http_status=403,
    severity=_INFO,
    deprecated=True,
)
STF_TARGET_NOT_RANKED = _define(
    "TWR-STF-005",
    "Only ranked members can receive permissions",
    http_status=409,
    severity=_INFO,
    deprecated=True,
)
STF_ESCALATION = _define(
    "TWR-STF-006",
    "A permission you do not hold cannot be granted or removed",
    http_status=403,
    severity=_INFO,
)
STF_BAD_PERMISSION = _define(
    "TWR-STF-007", "Unknown or non-grantable permission", http_status=422, severity=_INFO
)

# --- ACC: accounts, roles, personal permissions and audit log ----------------------
ACC_NOT_FOUND = _define("TWR-ACC-001", "Account not found", http_status=404, severity=_INFO)
ACC_OWNER_PROTECTED = _define(
    "TWR-ACC-002",
    "Owners cannot be modified",
    http_status=403,
    severity=_INFO,
    hint="Owners come from TOWER_ADMIN_DISCORD_IDS: every permission, no deny applies.",
)
ACC_HIERARCHY = _define(
    "TWR-ACC-003",
    "Target ranks equal to or above your highest role",
    http_status=403,
    severity=_INFO,
    hint="Only roles and people strictly below your highest role can be managed "
    "(hierarchy:bypass lifts this, never towards an owner).",
)
ACC_ROLE_NOT_FOUND = _define("TWR-ACC-004", "Role not found", http_status=404, severity=_INFO)
ACC_ROLE_NAME_TAKEN = _define(
    "TWR-ACC-005", "A role with this name already exists", http_status=409, severity=_INFO
)
ACC_ROLE_PROTECTED = _define(
    "TWR-ACC-006",
    "The base and Visitors roles cannot be deleted, moved or assigned",
    http_status=409,
    severity=_INFO,
    hint="Every signed-in account holds the base role; edit its permissions instead.",
)
ACC_BANNED = _define("TWR-ACC-007", "Account is banned", http_status=403, severity=_INFO)
ACC_BAD_AUDIT_FILTER = _define(
    "TWR-ACC-008", "Invalid audit log filter", http_status=422, severity=_INFO
)
ACC_AUDIT_PARTITION_FAILED = _define(
    "TWR-ACC-009",
    "Audit log partition maintenance failed",
    severity=_ERR,
    store=True,
    retryable=True,
    hint="Monthly partitions are created ahead by the hangar maintenance loop; rows "
    "land in audit_log_default meanwhile.",
)

# --- OAU: OAuth authorization server (MCP and other clients) ------------------
OAU_INVALID_REQUEST = _define(
    "TWR-OAU-001", "Invalid OAuth request", http_status=400, severity=_INFO
)
OAU_INVALID_CLIENT = _define("TWR-OAU-002", "Unknown OAuth client", http_status=401, severity=_INFO)
OAU_INVALID_GRANT = _define(
    "TWR-OAU-003",
    "Authorization code or refresh token invalid, expired or already used",
    http_status=400,
    severity=_INFO,
)
OAU_BAD_REDIRECT = _define(
    "TWR-OAU-004",
    "Redirect URI not allowed",
    http_status=400,
    severity=_INFO,
    hint="HTTPS, or http on a loopback address, without fragment; registered exactly.",
)
OAU_UNSUPPORTED = _define(
    "TWR-OAU-005",
    "Unsupported grant type, response type or PKCE method",
    http_status=400,
    severity=_INFO,
)

# --- MCP: MCP server (/mcp) -----------------------------------------------------
MCP_BAD_REQUEST = _define(
    "TWR-MCP-001",
    "Malformed MCP request (JSON-RPC, headers or protocol version)",
    http_status=400,
    severity=_INFO,
)
MCP_BAD_ORIGIN = _define(
    "TWR-MCP-002",
    "MCP request from an origin that is not allowed",
    http_status=403,
    severity=_WARN,
    hint="Add the client origin to TOWER_MCP_ALLOWED_ORIGINS if it is legitimate.",
)
MCP_UNKNOWN_TOOL = _define(
    "TWR-MCP-003", "Unknown MCP tool or invalid arguments", http_status=422, severity=_INFO
)
MCP_TOOL_FAILED = _define(
    "TWR-MCP-004",
    "MCP tool failed unexpectedly",
    http_status=500,
    severity=_ERR,
    store=True,
    retryable=True,
)
MCP_POST_NOT_FOUND = _define(
    "TWR-MCP-005",
    "Post not known to Seat 12A",
    http_status=404,
    severity=_INFO,
    hint="Request a fact-check (request_factcheck) to have it ingested.",
)
MCP_CITATION_UNREACHABLE = _define(
    "TWR-MCP-006",
    "Cited page could not be fetched",
    http_status=502,
    severity=_INFO,
    retryable=True,
)
MCP_BENCH_FAILED = _define(
    "TWR-MCP-007", "MCP benchmark run failed", http_status=500, severity=_WARN
)
MCP_UNKNOWN_ACTION = _define(
    "TWR-MCP-008",
    "Unknown API action or invalid action parameters",
    http_status=404,
    severity=_INFO,
    hint="List the available actions with list_actions.",
)

# --- OPS: remote execution (ops:execute) ---------------------------------------
OPS_NOT_FOUND = _define("TWR-OPS-001", "Remote command not found", http_status=404, severity=_INFO)
OPS_BAD_STATE = _define(
    "TWR-OPS-002",
    "Remote command is not in a state that allows this",
    http_status=409,
    severity=_INFO,
)
OPS_SIGNATURE_REJECTED = _define(
    "TWR-OPS-003",
    "Remote command signature rejected",
    http_status=403,
    severity=_WARN,
    store=True,
    hint="The executor verifies each signature itself: trusted key (ops_mac), challenge "
    "bound to the command, validity window, single use, signer still holds ops:execute.",
)
OPS_EXPIRED = _define(
    "TWR-OPS-004",
    "Remote command expired before execution",
    http_status=409,
    severity=_INFO,
    hint="A signed command is valid for TOWER_OPS_COMMAND_TTL seconds.",
)
OPS_EXECUTION_FAILED = _define(
    "TWR-OPS-005",
    "Remote command failed",
    severity=_WARN,
    hint="The error is stored on the command (result).",
)
OPS_NOT_CONFIGURED = _define(
    "TWR-OPS-006",
    "Ops executor not configured",
    http_status=503,
    severity=_ERR,
    store=True,
    hint="TOWER_OPS_SIGNING_KEY must be set on the dedicated ops hangar replica only.",
)
OPS_KEY_NOT_TRUSTED = _define(
    "TWR-OPS-007",
    "This security key is not trusted for remote execution",
    http_status=403,
    severity=_WARN,
    hint="Trust it once from the ops replica: tower ops trust-key <credential id>.",
)

# --- QTA: quotas -----------------------------------------------------------------
QTA_EXCEEDED = _define(
    "TWR-QTA-001",
    "Daily quota reached",
    http_status=429,
    severity=_INFO,
    hint="The counter resets at the next UTC midnight; a role can raise the limit.",
)
QTA_UNKNOWN = _define(
    "TWR-QTA-002", "Unknown quota or invalid limit", http_status=422, severity=_INFO
)

# --- BDG: verification badges and affiliations ----------------------------------
BDG_NOT_FOUND = _define(
    "TWR-BDG-001", "Badge or account not found", http_status=404, severity=_INFO
)
BDG_BAD_CATEGORY = _define("TWR-BDG-002", "Unknown badge category", http_status=422, severity=_INFO)
BDG_BAD_LOOKUP = _define(
    "TWR-BDG-003",
    "Invalid badge lookup (platform, ids or batch size)",
    http_status=422,
    severity=_INFO,
    hint="1 to 100 native ids per lookup, never handles",
)
BDG_ACCOUNT_BLOCKED = _define(
    "TWR-BDG-004",
    "Account is blocked from badges",
    http_status=409,
    severity=_INFO,
    hint="Unblock the account first",
)
BDG_VERSION_CONFLICT = _define(
    "TWR-BDG-005", "Badge was modified in the meantime", http_status=409, severity=_INFO
)
BDG_NOT_AFFILIABLE = _define(
    "TWR-BDG-006",
    "Organisation has no active organisation, media or institutional badge",
    http_status=409,
    severity=_INFO,
)
BDG_AFFILIATION_NOT_FOUND = _define(
    "TWR-BDG-007", "Affiliation not found", http_status=404, severity=_INFO
)
BDG_AFFILIATION_TRANSITION = _define(
    "TWR-BDG-008",
    "Affiliation cannot change to this status from its current one",
    http_status=409,
    severity=_INFO,
)
BDG_AFFILIATION_EXISTS = _define(
    "TWR-BDG-009", "Affiliation already pending or active", http_status=409, severity=_INFO
)
BDG_BAD_TEXT = _define("TWR-BDG-010", "Invalid text or URL field", http_status=422, severity=_INFO)
BDG_REQUEST_NOT_FOUND = _define(
    "TWR-BDG-011", "Badge request not found", http_status=404, severity=_INFO
)
BDG_REQUEST_DECIDED = _define(
    "TWR-BDG-012", "Badge request already decided", http_status=409, severity=_INFO
)
BDG_REQUEST_DUPLICATE = _define(
    "TWR-BDG-013",
    "A pending request already exists for this account",
    http_status=409,
    severity=_INFO,
)
BDG_REPORT_NOT_FOUND = _define(
    "TWR-BDG-014", "Badge report not found", http_status=404, severity=_INFO
)
BDG_REPORT_HANDLED = _define(
    "TWR-BDG-015", "Badge report already handled", http_status=409, severity=_INFO
)
BDG_ORG_TOKEN_INVALID = _define(
    "TWR-BDG-016",
    "Organisation token is invalid or revoked",
    http_status=401,
    severity=_INFO,
)
BDG_ORG_TOKEN_MIXED = _define(
    "TWR-BDG-017",
    "X-Organization-Token cannot be combined with another credential",
    http_status=401,
    severity=_INFO,
)
BDG_NOT_YOUR_AFFILIATION = _define(
    "TWR-BDG-018",
    "Affiliation belongs to another organisation",
    http_status=403,
    severity=_INFO,
)
BDG_RATE_LIMITED = _define(
    "TWR-BDG-019", "Too many badge submissions", http_status=429, severity=_INFO
)
BDG_SELF_AFFILIATION = _define(
    "TWR-BDG-020",
    "An account cannot be affiliated with itself",
    http_status=422,
    severity=_INFO,
)
BDG_WIKIDATA_FAILED = _define(
    "TWR-BDG-021",
    "Wikidata import failed (SPARQL endpoint error or unexpected payload)",
    severity=_WARN,
    store=True,
    retryable=True,
    hint="The job retries with backoff; check query.wikidata.org status",
)
BDG_X_CHECK_FAILED = _define(
    "TWR-BDG-022",
    "X government verification check failed",
    severity=_WARN,
    store=True,
    retryable=True,
)
BDG_ORG_KEY_NOT_FOUND = _define(
    "TWR-BDG-023", "Organisation key not found", http_status=404, severity=_INFO
)
BDG_X_BUDGET = _define(
    "TWR-BDG-024",
    "X budget exhausted: the handle cannot be looked up now",
    http_status=409,
    severity=_WARN,
    hint="Raise the provider:x cap or wait for the next month",
)
BDG_X_NOT_FOUND = _define(
    "TWR-BDG-025",
    "No X account with this handle (or suspended, or protected and hidden)",
    http_status=404,
    severity=_INFO,
)
BDG_X_UNAVAILABLE = _define(
    "TWR-BDG-026",
    "X API not configured on gate or unavailable",
    http_status=503,
    severity=_WARN,
    store=True,
    retryable=True,
    hint="Set TOWER_X_BEARER_TOKEN on the gate service",
)
BDG_EXPERTISE_NOT_EXPERT = _define(
    "TWR-BDG-027",
    "A field of expertise is only allowed on an expert badge",
    http_status=422,
    severity=_INFO,
)
BDG_BAD_LOGO = _define(
    "TWR-BDG-028",
    "Not an accepted organisation icon (PNG, ICO, JPEG, GIF or WebP, at most 200 kB)",
    http_status=422,
    severity=_INFO,
)
BDG_LOGO_NOT_FOUND = _define(
    "TWR-BDG-029", "Organisation icon not found", http_status=404, severity=_INFO
)


def get(code: str) -> ErrorCode:
    return CATALOG[code]
