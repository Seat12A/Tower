# Catalogue des codes d'erreur

> Page générée par `tower errors catalog --markdown > docs/errors.md`.
> Ne pas éditer à la main : la source est `src/tower/core/domain/error_codes.py`.

Format : `TWR-<DOMAINE>-<NNN>`. Un code n'est jamais renuméroté ni réutilisé.
« Stocké » : l'occurrence est agrégée dans la table `error_reports`.

## ACC : ACC

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-ACC-001` | Account not found | 404 | info | non | non |  |
| `TWR-ACC-002` | Owners cannot be modified | 403 | info | non | non | Owners come from TOWER_ADMIN_DISCORD_IDS: every permission, no deny applies. |
| `TWR-ACC-003` | Target ranks equal to or above your highest role | 403 | info | non | non | Only roles and people strictly below your highest role can be managed (hierarchy:bypass lifts this, never towards an owner). |
| `TWR-ACC-004` | Role not found | 404 | info | non | non |  |
| `TWR-ACC-005` | A role with this name already exists | 409 | info | non | non |  |
| `TWR-ACC-006` | The base and Visitors roles cannot be deleted, moved or assigned | 409 | info | non | non | Every signed-in account holds the base role; edit its permissions instead. |
| `TWR-ACC-007` | Account is banned | 403 | info | non | non |  |
| `TWR-ACC-008` | Invalid audit log filter | 422 | info | non | non |  |
| `TWR-ACC-009` | Audit log partition maintenance failed | 500 | error | oui | oui | Monthly partitions are created ahead by the hangar maintenance loop; rows land in audit_log_default meanwhile. |

## ATL : ATL

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-ATL-001` | Knowledge source unavailable (network, timeout, 5xx): skipped | 500 | warning | oui | oui |  |
| `TWR-ATL-002` | Knowledge source rate limit reached: skipped | 500 | info | non | oui |  |
| `TWR-ATL-003` | Unexpected knowledge source response | 500 | error | oui | non |  |
| `TWR-ATL-004` | Knowledge source not configured (missing key): skipped | 500 | info | non | non | TOWER_BRAVE_API_KEY, TOWER_GOOGLE_API_KEY, TOWER_PISTE_CLIENT_ID/SECRET… |
| `TWR-ATL-005` | Knowledge source refused the credentials | 500 | error | oui | non |  |
| `TWR-ATL-006` | Recent Wikipedia revision with a high revert risk: last stable revision used | 500 | info | non | non |  |
| `TWR-ATL-007` | Search budget exhausted: web search skipped | 500 | warning | non | oui |  |
| `TWR-ATL-008` | LEGI mirror synchronization failed | 500 | error | oui | oui | Check that echanges.dila.gouv.fr answers; the next daily run resumes from the last applied archive (atlas_sync_state). |
| `TWR-ATL-009` | News feed could not be read: skipped until the next poll | 500 | warning | oui | oui |  |
| `TWR-ATL-010` | XML document rejected (entity declaration, external entity or size limit) | 500 | warning | oui | non |  |
| `TWR-ATL-011` | Statistical indicator returned no usable value | 500 | info | non | non |  |
| `TWR-ATL-012` | Registry entry not found | 404 | info | non | non |  |
| `TWR-ATL-013` | Invalid registry entry | 422 | info | non | non |  |
| `TWR-ATL-014` | Registry entry changed meanwhile (stale version) | 409 | info | non | non | Re-read the entry and resend with its current version. |
| `TWR-ATL-015` | Wikidata seeding of controlled_by failed | 500 | warning | oui | oui |  |
| `TWR-ATL-016` | Wikidata refresh of the domain identities failed | 500 | warning | oui | oui | query.wikidata.org unreachable or slow: the job is retried, the existing identities stay in use (stale rows are purged only after 21 days). |
| `TWR-ATL-017` | Official sites of the claim's subject could not be read from Wikidata | 500 | info | oui | oui | The investigation goes on without the first-party rule for this claim. |
| `TWR-ATL-018` | Registry proposal not found | 404 | info | non | non |  |
| `TWR-ATL-019` | Registry proposal already decided | 409 | info | non | non | Only a proposal still in 'proposed' is accepted or rejected. |

## AUTH : Authentification et autorisations

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-AUTH-001` | Service token invalid or revoked | 401 | warning | non | non |  |
| `TWR-AUTH-002` | X-Acting-Discord-Id provided without service token | 401 | warning | non | non |  |
| `TWR-AUTH-003` | X-Acting-Discord-Id invalid | 401 | warning | non | non |  |
| `TWR-AUTH-004` | ~~Staff member unknown or inactive~~ (obsolète) | 403 | warning | non | non | Replaced by accounts: a Discord ID acting through the bot gets an account. |
| `TWR-AUTH-005` | Missing permission | 403 | info | non | non |  |
| `TWR-AUTH-006` | Critical permission needs a secure session | 403 | info | non | non | Open a secure session on the website (second factor). Critical permissions are never usable through the bot, an OAuth client (MCP) or a normal session. |
| `TWR-AUTH-007` | Session invalid, expired or revoked | 401 | info | non | non |  |
| `TWR-AUTH-008` | Sign-in method unknown or not configured | 404 | info | non | non | Each provider is enabled by its TOWER_AUTH_<PROVIDER>_CLIENT_ID/SECRET pair. |
| `TWR-AUTH-009` | Sign-in with the external provider failed | 400 | warning | oui | non | Code exchange or profile read refused by the provider; check the client credentials and the redirect URL registered at the provider. |
| `TWR-AUTH-010` | Challenge or link invalid, expired or already used | 400 | info | non | non |  |
| `TWR-AUTH-011` | Second factor or passkey rejected | 401 | warning | non | non |  |
| `TWR-AUTH-012` | Too many attempts, try again later | 429 | warning | non | non |  |
| `TWR-AUTH-013` | This sign-in identity is already linked to another account | 409 | info | non | non |  |
| `TWR-AUTH-014` | The last sign-in method cannot be removed | 409 | info | non | non |  |
| `TWR-AUTH-015` | A recent sign-in is required | 401 | info | non | non | Sign in again, then retry within TOWER_AUTH_RECENT_LOGIN_SECONDS. |
| `TWR-AUTH-016` | Request origin not allowed for a cookie session | 403 | warning | non | non | Cookie-authenticated writes must come from an origin in TOWER_WEB_ORIGINS. |
| `TWR-AUTH-017` | Disposable e-mail addresses are refused | 422 | info | non | non |  |
| `TWR-AUTH-018` | Too many accounts created from this network today | 429 | info | non | non | TOWER_AUTH_SIGNUPS_PER_IP_PER_DAY. |
| `TWR-AUTH-019` | No suitable second factor is registered | 409 | info | non | non | Register a security key or passkey (or an authenticator app, except for ops:execute) first. |
| `TWR-AUTH-020` | Authentication setting missing | 503 | error | oui | non | TOWER_AUTH_ENCRYPTION_KEY (TOTP), TOWER_WEBAUTHN_RP_ID/ORIGINS, TOWER_PUBLIC_URL or the SMTP settings, depending on the feature. |
| `TWR-AUTH-021` | This action must be confirmed with a security key | 403 | info | non | non | Request a confirmation challenge (POST /v1/auth/confirmations), sign it with the key, then resend the action with X-Tower-Confirmation. |

## BDG : BDG

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-BDG-001` | Badge or account not found | 404 | info | non | non |  |
| `TWR-BDG-002` | Unknown badge category | 422 | info | non | non |  |
| `TWR-BDG-003` | Invalid badge lookup (platform, ids or batch size) | 422 | info | non | non | 1 to 100 native ids per lookup, never handles |
| `TWR-BDG-004` | Account is blocked from badges | 409 | info | non | non | Unblock the account first |
| `TWR-BDG-005` | Badge was modified in the meantime | 409 | info | non | non |  |
| `TWR-BDG-006` | Organisation has no active organisation, media or institutional badge | 409 | info | non | non |  |
| `TWR-BDG-007` | Affiliation not found | 404 | info | non | non |  |
| `TWR-BDG-008` | Affiliation cannot change to this status from its current one | 409 | info | non | non |  |
| `TWR-BDG-009` | Affiliation already pending or active | 409 | info | non | non |  |
| `TWR-BDG-010` | Invalid text or URL field | 422 | info | non | non |  |
| `TWR-BDG-011` | Badge request not found | 404 | info | non | non |  |
| `TWR-BDG-012` | Badge request already decided | 409 | info | non | non |  |
| `TWR-BDG-013` | A pending request already exists for this account | 409 | info | non | non |  |
| `TWR-BDG-014` | Badge report not found | 404 | info | non | non |  |
| `TWR-BDG-015` | Badge report already handled | 409 | info | non | non |  |
| `TWR-BDG-016` | Organisation token is invalid or revoked | 401 | info | non | non |  |
| `TWR-BDG-017` | X-Organization-Token cannot be combined with another credential | 401 | info | non | non |  |
| `TWR-BDG-018` | Affiliation belongs to another organisation | 403 | info | non | non |  |
| `TWR-BDG-019` | Too many badge submissions | 429 | info | non | non |  |
| `TWR-BDG-020` | An account cannot be affiliated with itself | 422 | info | non | non |  |
| `TWR-BDG-021` | Wikidata import failed (SPARQL endpoint error or unexpected payload) | 500 | warning | oui | oui | The job retries with backoff; check query.wikidata.org status |
| `TWR-BDG-022` | X government verification check failed | 500 | warning | oui | oui |  |
| `TWR-BDG-023` | Organisation key not found | 404 | info | non | non |  |
| `TWR-BDG-024` | X budget exhausted: the handle cannot be looked up now | 409 | warning | non | non | Raise the provider:x cap or wait for the next month |
| `TWR-BDG-025` | No X account with this handle (or suspended, or protected and hidden) | 404 | info | non | non |  |
| `TWR-BDG-026` | X API not configured on gate or unavailable | 503 | warning | oui | oui | Set TOWER_X_BEARER_TOKEN on the gate service |
| `TWR-BDG-027` | A field of expertise is only allowed on an expert badge | 422 | info | non | non |  |
| `TWR-BDG-028` | Not an accepted organisation icon (PNG, ICO, JPEG, GIF or WebP, at most 200 kB) | 422 | info | non | non |  |
| `TWR-BDG-029` | Organisation icon not found | 404 | info | non | non |  |

## BOT : BOT

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-BOT-001` | Gate unreachable from the bot | 500 | warning | non | oui |  |
| `TWR-BOT-002` | Event stream interrupted, resuming from the cursor | 500 | warning | non | oui |  |
| `TWR-BOT-003` | Discord message could not be delivered | 500 | warning | non | oui |  |
| `TWR-BOT-004` | Bot configuration missing or invalid | 500 | critical | non | non | TOWER_DISCORD_TOKEN, TOWER_GATE_URL and TOWER_GATE_TOKEN are required. |

## DB : Base de données

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-DB-001` | Database unavailable | 503 | critical | oui | oui |  |
| `TWR-DB-002` | LISTEN connection lost (reconnecting) | 500 | warning | oui | oui |  |

## DOS : Cases

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-DOS-001` | Case not found | 404 | info | non | non |  |
| `TWR-DOS-002` | Forbidden status transition | 409 | info | non | non |  |
| `TWR-DOS-003` | Invalid X publication link | 422 | info | non | non | Expected format: https://x.com/<account>/status/<id> |
| `TWR-DOS-004` | X publication link required | 422 | info | non | non |  |
| `TWR-DOS-005` | Publication link only accepted for published status | 422 | info | non | non |  |
| `TWR-DOS-006` | Priority out of bounds (-100..100) | 422 | info | non | non |  |
| `TWR-DOS-007` | Invalid Discord thread id | 422 | info | non | non |  |
| `TWR-DOS-008` | Invalid case search | 422 | info | non | non | Check the date range (since <= until) and the page depth (page * per_page). |
| `TWR-DOS-009` | ~~Case kind cannot be created~~ (obsolète) | 422 | info | non | non | Moderation cases are out of scope for now; only fact_check cases can be opened. |
| `TWR-DOS-010` | Case framing must be written first | 409 | info | non | non | Write the neutral claim, the truth conditions and the starting intuition (PUT /v1/cases/{id}/framing) before adding evidence or a verdict. |
| `TWR-DOS-011` | Invalid case framing | 422 | info | non | non |  |
| `TWR-DOS-012` | A reason is required to change the framing after research started | 422 | info | non | non |  |
| `TWR-DOS-013` | Invalid evidence | 422 | info | non | non |  |
| `TWR-DOS-014` | Only the case investigator can do this | 403 | info | non | non | Take the case first (transition to investigating). |
| `TWR-DOS-015` | Verdict breaks the methodology rules | 422 | info | non | non | See docs/methodologie.md, section 4: four verdicts, context coherence, mechanism of a misleading verdict. |
| `TWR-DOS-016` | Orientation check incomplete | 422 | info | non | non | The six orientation tests must all be checked before review. |
| `TWR-DOS-017` | Not enough evidence for this verdict | 422 | info | non | non | A true or false verdict needs one accepted primary source, or two accepted independent sources. |
| `TWR-DOS-018` | The writer cannot review or validate their own verdict | 403 | info | non | non |  |
| `TWR-DOS-019` | Invalid review | 422 | info | non | non |  |
| `TWR-DOS-020` | An approving review by another person is required | 409 | info | non | non |  |
| `TWR-DOS-021` | The case has no verdict at this stage | 409 | info | non | non |  |
| `TWR-DOS-022` | A reason is required for this action | 422 | info | non | non |  |
| `TWR-DOS-023` | Invalid queue change | 422 | info | non | non |  |
| `TWR-DOS-024` | Contribution not found | 404 | info | non | non |  |
| `TWR-DOS-025` | Contribution already decided | 409 | info | non | non |  |
| `TWR-DOS-026` | Invalid correction | 422 | info | non | non |  |
| `TWR-DOS-027` | The case has no content to investigate | 409 | info | non | non |  |
| `TWR-DOS-028` | Only the contributor can edit or withdraw this contribution | 403 | info | non | non |  |

## DSC : Discussions des cases

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-DSC-001` | Invalid discussion message | 422 | info | non | non |  |
| `TWR-DSC-002` | Discussion message not found | 404 | info | non | non |  |
| `TWR-DSC-003` | The discussion of this case is closed | 409 | info | non | non |  |
| `TWR-DSC-004` | ~~Slow mode: wait before posting again on this discussion~~ (obsolète) | 429 | info | non | oui | The context gives the seconds to wait (retry_after_s). |
| `TWR-DSC-005` | Invalid reply: the parent message is not a visible message of this case | 422 | info | non | non |  |
| `TWR-DSC-006` | ~~Only method objections and correction requests receive a team response~~ (obsolète) | 409 | info | non | non |  |
| `TWR-DSC-007` | ~~You cannot respond to, transfer or report your own message this way~~ (obsolète) | 403 | info | non | non |  |
| `TWR-DSC-008` | ~~Only a sourced, visible element for or against the claim can be transferred~~ (obsolète) | 409 | info | non | non |  |
| `TWR-DSC-009` | ~~You already reported this message~~ (obsolète) | 409 | info | non | non |  |
| `TWR-DSC-010` | ~~Discussion report not found or already handled~~ (obsolète) | 404 | info | non | non |  |
| `TWR-DSC-011` | Invalid discussion settings | 422 | info | non | non |  |
| `TWR-DSC-012` | Signing in is required to write in a discussion | 401 | info | non | non |  |
| `TWR-DSC-013` | Invalid reaction (one emoji or a :shortcode:) | 422 | info | non | non |  |
| `TWR-DSC-014` | Too many distinct reactions on this message | 409 | info | non | non |  |

## EVT : Bus d'événements

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-EVT-001` | Invalid event cursor | 422 | info | non | non |  |
| `TWR-EVT-002` | Event consumer failed (batch replayed) | 500 | error | oui | oui | The cursor does not advance while the batch fails: fix the handler. |
| `TWR-EVT-003` | Invalid client cursor name (1-64 chars: a-z, 0-9, '.', '_', '-') | 422 | info | non | non |  |

## FCK : FCK

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-FCK-001` | Extracted claim not faithful to its post (number or entity absent, omission) | 500 | info | non | non | The post is replayed alone; repeated failures leave it without claims. |
| `TWR-FCK-002` | Model output rejected by a pipeline check after validation | 500 | warning | oui | oui |  |
| `TWR-FCK-003` | Model budget exhausted: the investigation waits for the next period | 503 | warning | non | oui | Raise the level:N3/level:N4 or global cap with tower llm budget, or wait. |
| `TWR-FCK-004` | Per-investigation cost cap reached: no escalation, draft flagged | 500 | info | non | non |  |
| `TWR-FCK-005` | Every model of the route refused: the draft is flagged for the reviewer | 500 | warning | oui | non |  |
| `TWR-FCK-006` | Investigation stage failed | 500 | error | oui | oui |  |
| `TWR-FCK-007` | Draft not found | 404 | info | non | non |  |
| `TWR-FCK-008` | The draft was already decided | 409 | info | non | non |  |
| `TWR-FCK-009` | Invalid review (missing veracity or note for an edit, missing reason for a rejection) | 422 | info | non | non |  |
| `TWR-FCK-010` | Daily draft quota reached: the draft waits for a free slot | 500 | info | non | non | TOWER_FC_DRAFT_DAILY_QUOTA (50 by default). |
| `TWR-FCK-011` | Content not found on the platform | 404 | info | non | non |  |
| `TWR-FCK-012` | Unsupported or invalid content URL | 422 | info | non | non |  |
| `TWR-FCK-013` | No validated verdict for this content | 404 | info | non | non |  |
| `TWR-FCK-014` | Quote not found verbatim in its passage | 500 | warning | oui | non | The citation is dropped from the draft; stored for prompt analysis. |
| `TWR-FCK-015` | Post deleted or modified since its ingestion (recheck) | 500 | info | non | non |  |
| `TWR-FCK-016` | TOWER_LLM_FAKE is refused in production | 500 | critical | non | non | Unset TOWER_LLM_FAKE; the fake provider is for development and smoke tests only. |
| `TWR-FCK-017` | Note translation failed | 500 | warning | oui | oui |  |
| `TWR-FCK-018` | Content language not processed by the fact-check pipeline | 422 | info | non | non | TOWER_FC_LANGUAGES lists the processed languages. |
| `TWR-FCK-019` | Platform read failed during a manual request or a recheck | 503 | warning | oui | oui |  |
| `TWR-FCK-020` | Claim group not found | 404 | info | non | non |  |
| `TWR-FCK-021` | Claim group already merged into another group | 409 | info | non | non | Act on the group it was merged into (merged_into in the group). |
| `TWR-FCK-022` | Both groups hold active verdicts with different outcomes | 409 | info | non | non | Expire or reject one verdict first; a merge never overrides a verdict. |
| `TWR-FCK-023` | Only the target group of a merge may hold the active verdict | 409 | info | non | non | Merge into the group that holds the verdict. |
| `TWR-FCK-024` | Invalid split (claims not active members, or the group would be empty) | 422 | info | non | non |  |
| `TWR-FCK-025` | Reference fact not found | 404 | info | non | non |  |
| `TWR-FCK-026` | Invalid reference fact | 422 | info | non | non |  |
| `TWR-FCK-027` | Reference fact not validated by a reviewer | 409 | info | non | non | A reference fact serves only once validated (POST /v1/reference-facts/{id}/validate). |
| `TWR-FCK-028` | Value band cannot be validated (no validated fact, no band, or no outcome) | 422 | info | non | non |  |
| `TWR-FCK-029` | ~~Processing profile version not found~~ (obsolète) | 404 | info | non | non |  |
| `TWR-FCK-030` | ~~Processing profile outside the safety bounds~~ (obsolète) | 422 | info | non | non | See the bounds in docs/fact-check.md (Profils et niveaux). |
| `TWR-FCK-031` | ~~Invalid level override~~ (obsolète) | 422 | info | non | non |  |
| `TWR-FCK-032` | ~~Level override not found~~ (obsolète) | 404 | info | non | non |  |
| `TWR-FCK-033` | Embedding request failed | 500 | warning | oui | oui |  |
| `TWR-FCK-034` | Pair arbiter failed: the pair is treated as different | 500 | warning | oui | oui | Safe default: no grouping and no reuse without the arbiter. |
| `TWR-FCK-035` | PostgreSQL extension pgvector (>= 0.8) is not available | 500 | critical | non | non | Use a PostgreSQL image that ships pgvector (Railway: pgvector template). |
| `TWR-FCK-036` | Invalid E1 router model (weights, dimensions or metrics) | 422 | info | non | non |  |
| `TWR-FCK-037` | Verdict revalidation failed | 500 | warning | oui | oui |  |
| `TWR-FCK-038` | Automatic reference fact feed failed (INSEE) | 500 | warning | oui | oui |  |
| `TWR-FCK-039` | Batch extraction output invalid (missing or unknown post ids) | 500 | warning | oui | oui | Missing posts are replayed alone. |
| `TWR-FCK-040` | Batch extraction contamination detected (canary or foreign figure) | 500 | error | oui | non | The batch is replayed post by post; lower TOWER_FC_BATCH_SIZE if it repeats. |
| `TWR-FCK-041` | ~~Light check (E5) failed: the group keeps its priority without signal~~ (obsolète) | 500 | warning | oui | oui |  |
| `TWR-FCK-042` | ~~Promotion not confirmed by the platform (metrics read failed or below threshold)~~ (obsolète) | 500 | info | non | non |  |
| `TWR-FCK-043` | ~~Narrative not found~~ (obsolète) | 404 | info | non | non |  |
| `TWR-FCK-044` | ~~Invalid narrative operation (closed narrative, same narrative, unknown groups)~~ (obsolète) | 422 | info | non | non |  |
| `TWR-FCK-045` | ~~Scheduler held work back: queue at capacity~~ (obsolète) | 500 | info | non | non |  |
| `TWR-FCK-046` | ~~Not enough reviewed data to fit a model (threshold not reached): nothing produced~~ (obsolète) | 422 | info | non | non | Confidence: 200 reviews for the reduced model, 100 refusals for the full one; E1 distillation: 200 labelled cases. |
| `TWR-FCK-047` | ~~Calibration model not found~~ (obsolète) | 404 | info | non | non |  |
| `TWR-FCK-048` | ~~Candidate model not activated: its measurement does not beat the current one~~ (obsolète) | 409 | info | non | non |  |
| `TWR-FCK-049` | Invalid manual note | 422 | info | non | non | details.field names the field; see docs/fact-check.md (Notes manuelles). |
| `TWR-FCK-050` | Invalid verdict index bucket (4 lowercase hex characters) or platform | 422 | info | non | non | Bucket = first 4 hex characters of sha256(UTF-8 native id); see docs/extension-api.md. |
| `TWR-FCK-051` | AI investigations are disabled | 409 | info | non | non | TOWER_FC_AI_INVESTIGATIONS is false: no large-model investigation runs; see docs/configuration.md. |

## GEN : Général

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-GEN-001` | Invalid input | 422 | info | non | non |  |
| `TWR-GEN-002` | Resource not found | 404 | info | non | non |  |
| `TWR-GEN-003` | Concurrent modification (stale version) | 409 | info | non | non | Re-read the resource, then resend with the new version. |
| `TWR-GEN-004` | Too many requests | 429 | info | non | non |  |
| `TWR-GEN-005` | Identifier prefix matches several items | 409 | info | non | non | Type more characters of the identifier. |

## ING : ING

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-ING-001` | Invalid installation token | 401 | info | non | non | X-Installation-Token: base64url, 22 to 64 characters. |
| `TWR-ING-002` | Daily ingestion quota exceeded for this installation | 429 | info | non | non | The quota resets at 00:00 UTC. |
| `TWR-ING-003` | Too many items in the batch | 422 | info | non | non |  |
| `TWR-ING-004` | Request body too large | 413 | info | non | non |  |
| `TWR-ING-005` | Unknown platform | 422 | info | non | non |  |
| `TWR-ING-006` | Invalid platform identifier | 422 | info | non | non |  |
| `TWR-ING-007` | Too many ingestion requests | 429 | info | non | non |  |
| `TWR-ING-008` | Watched account not found | 404 | info | non | non |  |
| `TWR-ING-009` | Account is already on the watchlist | 409 | info | non | non |  |
| `TWR-ING-010` | No observations partition for this timestamp | 503 | error | oui | oui | The ingest service creates partitions ahead; check that a hangar runs it. |
| `TWR-ING-011` | Invalid extension filter definition | 422 | info | non | non |  |
| `TWR-ING-012` | Extension content contradicts the public embed of the post | 500 | warning | oui | non | Text or author declared by an installation differs from X: possible forged submission. The content is marked mismatch and never opens a targeted fact-check. |
| `TWR-ING-013` | Public embed (X oEmbed) unavailable | 500 | warning | oui | oui | Network error, 5xx or 403 from publish.x.com; the content stays unverified. |
| `TWR-ING-014` | Public embed (X oEmbed) rate limited: verification paused | 500 | warning | oui | oui | Lower TOWER_OEMBED_PER_MINUTE if it recurs. |

## INT : Interne

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-INT-001` | Unexpected internal error | 500 | error | oui | non | Look up the fingerprint in error_reports or the request_id in Railway logs. |
| `TWR-INT-002` | Background task of a process stopped on error | 500 | critical | oui | non |  |

## JOB : File de travaux

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-JOB-001` | No handler for this job type | 500 | error | oui | non | The service is not enabled in TOWER_SERVICES on this replica. |
| `TWR-JOB-002` | Job failed after last attempt | 500 | error | oui | non |  |
| `TWR-JOB-003` | Job failed permanently (PermanentError) | 500 | error | oui | non |  |
| `TWR-JOB-004` | Lease expired: worker lost (OOM, hard kill) | 500 | warning | oui | oui | Check the replica's memory and drainingSeconds on Railway. |
| `TWR-JOB-005` | Job interrupted: execution timeout exceeded | 500 | warning | oui | oui |  |
| `TWR-JOB-006` | Job attempt failed, retry scheduled | 500 | warning | oui | oui |  |
| `TWR-JOB-007` | Unable to record job result | 500 | error | oui | non | The reaper will requeue the job when the lease expires. |

## LLM : LLM

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-LLM-001` | LLM budget exhausted for the current period | 503 | warning | non | oui | Jobs retry at the start of the next period; raise the cap in budget_counters if needed. |
| `TWR-LLM-002` | No active model route for this role and level | 500 | error | oui | non | Run `tower llm seed` or add a route in llm_routes. |
| `TWR-LLM-003` | Unknown prompt id | 500 | error | oui | non | Add src/tower/services/<service>/prompts/<prompt_id>.md. |
| `TWR-LLM-004` | Every model of the route refused the request | 422 | warning | oui | non | Sensitive topic: flag the item for a human reviewer. |
| `TWR-LLM-005` | No schema-valid output from any model of the route | 500 | error | oui | oui | Check the prompt and the schema; compare the stored outputs in llm_calls. |
| `TWR-LLM-006` | Model provider temporarily unavailable (rate limit, timeout, 5xx) | 503 | warning | non | oui |  |
| `TWR-LLM-007` | Model provider rejected the request (authentication, bad request) | 500 | error | oui | non | Check the API key and the request parameters of the route. |
| `TWR-LLM-008` | No API key configured for the provider required by the route | 500 | error | oui | non | Set TOWER_OPENAI_API_KEY, TOWER_OPENAI_API_KEY_SHARED or TOWER_ANTHROPIC_API_KEY. |
| `TWR-LLM-009` | Route references an unknown or inactive model | 500 | error | oui | non | Run `tower llm seed` or fix llm_routes. |

## MCP : MCP

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-MCP-001` | Malformed MCP request (JSON-RPC, headers or protocol version) | 400 | info | non | non |  |
| `TWR-MCP-002` | MCP request from an origin that is not allowed | 403 | warning | non | non | Add the client origin to TOWER_MCP_ALLOWED_ORIGINS if it is legitimate. |
| `TWR-MCP-003` | Unknown MCP tool or invalid arguments | 422 | info | non | non |  |
| `TWR-MCP-004` | MCP tool failed unexpectedly | 500 | error | oui | oui |  |
| `TWR-MCP-005` | Post not known to Seat 12A | 404 | info | non | non | Request a fact-check (request_factcheck) to have it ingested. |
| `TWR-MCP-006` | Cited page could not be fetched | 502 | info | non | oui |  |
| `TWR-MCP-007` | MCP benchmark run failed | 500 | warning | non | non |  |
| `TWR-MCP-008` | Unknown API action or invalid action parameters | 404 | info | non | non | List the available actions with list_actions. |

## MNT : Maintenance

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-MNT-001` | Maintenance task failed | 500 | error | oui | non |  |
| `TWR-MNT-002` | Expired budget reservations released | 500 | warning | oui | non | A process died between reserving and settling a cost; the hold was released. |

## OAU : OAU

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-OAU-001` | Invalid OAuth request | 400 | info | non | non |  |
| `TWR-OAU-002` | Unknown OAuth client | 401 | info | non | non |  |
| `TWR-OAU-003` | Authorization code or refresh token invalid, expired or already used | 400 | info | non | non |  |
| `TWR-OAU-004` | Redirect URI not allowed | 400 | info | non | non | HTTPS, or http on a loopback address, without fragment; registered exactly. |
| `TWR-OAU-005` | Unsupported grant type, response type or PKCE method | 400 | info | non | non |  |

## OPS : OPS

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-OPS-001` | Remote command not found | 404 | info | non | non |  |
| `TWR-OPS-002` | Remote command is not in a state that allows this | 409 | info | non | non |  |
| `TWR-OPS-003` | Remote command signature rejected | 403 | warning | oui | non | The executor verifies each signature itself: trusted key (ops_mac), challenge bound to the command, validity window, single use, signer still holds ops:execute. |
| `TWR-OPS-004` | Remote command expired before execution | 409 | info | non | non | A signed command is valid for TOWER_OPS_COMMAND_TTL seconds. |
| `TWR-OPS-005` | Remote command failed | 500 | warning | non | non | The error is stored on the command (result). |
| `TWR-OPS-006` | Ops executor not configured | 503 | error | oui | non | TOWER_OPS_SIGNING_KEY must be set on the dedicated ops hangar replica only. |
| `TWR-OPS-007` | This security key is not trusted for remote execution | 403 | warning | non | non | Trust it once from the ops replica: tower ops trust-key <credential id>. |

## QTA : QTA

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-QTA-001` | Daily quota reached | 429 | info | non | non | The counter resets at the next UTC midnight; a role can raise the limit. |
| `TWR-QTA-002` | Unknown quota or invalid limit | 422 | info | non | non |  |

## RAD : RAD

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-RAD-001` | Platform API refused the credentials (401/403) | 502 | error | oui | non | Check TOWER_X_BEARER_TOKEN and the app's access level on the developer portal. |
| `TWR-RAD-002` | Platform API rate limit reached (429) | 503 | info | non | oui | The job waits until the reset time given by the API. |
| `TWR-RAD-003` | Platform API unavailable (5xx, network, timeout) | 503 | warning | oui | oui |  |
| `TWR-RAD-004` | Unexpected platform API response | 502 | error | oui | non |  |
| `TWR-RAD-005` | Platform read budget exhausted for the period | 503 | warning | non | oui | Reads resume next period, or raise the provider:x cap. |
| `TWR-RAD-006` | Watched account not found on the platform | 404 | warning | oui | non | Fix the handle with /watchlist edit, or deactivate the account. |
| `TWR-RAD-007` | Platform API credentials not configured | 500 | error | oui | non | Set TOWER_X_BEARER_TOKEN on the hangar replica running radar. |

## STF : STF

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-STF-001` | ~~Member not ranked~~ (obsolète) | 404 | info | non | non |  |
| `TWR-STF-002` | ~~Member already ranked~~ (obsolète) | 409 | info | non | non |  |
| `TWR-STF-003` | ~~Hard-coded administrator cannot be ranked, unranked or edited~~ (obsolète) | 409 | info | non | non | Replaced by TWR-ACC-002 (owners). |
| `TWR-STF-004` | ~~You cannot rank or unrank yourself~~ (obsolète) | 403 | info | non | non |  |
| `TWR-STF-005` | ~~Only ranked members can receive permissions~~ (obsolète) | 409 | info | non | non |  |
| `TWR-STF-006` | A permission you do not hold cannot be granted or removed | 403 | info | non | non |  |
| `TWR-STF-007` | Unknown or non-grantable permission | 422 | info | non | non |  |

## WEB : WEB

| Code | Titre | HTTP | Sévérité | Stocké | Relançable | Piste |
|---|---|---|---|---|---|---|
| `TWR-WEB-001` | URL refused (scheme, port or non-public address) | 422 | warning | non | non | SSRF protection: only public http(s) addresses are fetched. |
| `TWR-WEB-002` | Fetched content exceeds the size cap | 500 | info | non | non |  |
| `TWR-WEB-003` | Content type not allowed | 500 | info | non | non |  |
| `TWR-WEB-004` | Disallowed by robots.txt | 500 | info | non | non |  |
| `TWR-WEB-005` | Fetch failed (network, timeout, too many redirects, HTTP error) | 500 | warning | non | oui |  |

