# Référence de l'API HTTP (générée)

> Page générée par `tower api reference > docs/api-reference.md` depuis le schéma
> OpenAPI de gate. Ne pas éditer à la main : la source est le code de `src/tower/gate/`.
> Vue d'ensemble, règles et codes d'erreur par endpoint : [api.md](api.md).

Conventions : identifiants X, Discord et de compte en chaînes ; dates ISO 8601 avec
fuseau ; en-têtes d'authentification communs (`Authorization`, `X-Acting-Discord-Id`,
cookies du site) décrits dans [api.md](api.md#en-têtes) et omis ici. Toute erreur suit
le format commun `{error: {code, message, details, request_id}}`
([error-handling.md](error-handling.md), [errors.md](errors.md)) ; la réponse `422`
de validation n'est pas répétée. Les descriptions viennent du code (en anglais).

## Sommaire

- [accounts](#accounts) (12)
- [auth](#auth) (24)
- [badges](#badges) (38)
- [cases](#cases) (33)
- [discussions](#discussions) (7)
- [drafts](#drafts) (4)
- [errors](#errors) (4)
- [events](#events) (3)
- [factcheck](#factcheck) (3)
- [groups](#groups) (4)
- [health](#health) (2)
- [ids](#ids) (1)
- [ingestion](#ingestion) (2)
- [llm](#llm) (1)
- [ops](#ops) (5)
- [public](#public) (2)
- [quotas](#quotas) (3)
- [references](#references) (10)
- [registry](#registry) (17)
- [watchlist](#watchlist) (3)
- [Schémas](#schémas)

## accounts

### `GET /v1/accounts`

List Accounts

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `role_id` | query | integer \| null | no | ≥ 1 |  |
| `after` | query | integer \| null | no | ≥ 0 |  |
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `100` |  |

**Response `200`**: [AccountList](#schema-accountlist)

### `PUT /v1/accounts/discord/{discord_id}`

Account of a Discord user, created if needed (the bot, before giving a role).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `discord_id` | path | integer | yes | ≥ 1 | Discord id |

**Response `200`**: [AccountOut](#schema-accountout)

### `GET /v1/accounts/{account_id}`

Get Account

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `account_id` | path | integer | yes | ≥ 1 | Account id |

**Response `200`**: [AccountOut](#schema-accountout)

### `PATCH /v1/accounts/{account_id}/permissions`

Change Account Permissions

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `account_id` | path | integer | yes | ≥ 1 | Account id |

**Body** (`application/json`): [PermissionsChange](#schema-permissionschange)

**Response `200`**: [AccountOut](#schema-accountout)

### `PATCH /v1/accounts/{account_id}/roles`

Change Account Roles

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `account_id` | path | integer | yes | ≥ 1 | Account id |

**Body** (`application/json`): [RolesChange](#schema-roleschange)

**Response `200`**: [AccountOut](#schema-accountout)

### `POST /v1/accounts/{account_id}/status`

Restrict (`users:restrict`), ban or unban (`users:ban`, secure session, key confirmation for a ban).

Permissions named: `users:ban`, `users:restrict`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `account_id` | path | integer | yes | ≥ 1 | Account id |

**Body** (`application/json`): [StatusChange](#schema-statuschange)

**Response `200`**: [AccountOut](#schema-accountout)

### `GET /v1/audit`

`audit:read`; without it, only one's own actions (`account_id` = oneself).

Permissions named: `audit:read`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `account_id` | query | integer \| null | no | ≥ 1 |  |
| `action` | query | string \| null | no | max. length 64 |  |
| `target_type` | query | string \| null | no | max. length 64 |  |
| `target_id` | query | string \| null | no | max. length 128 |  |
| `outcome` | query | `"done"` \| `"denied"` \| null | no |  |  |
| `before` | query | integer \| null | no | ≥ 1 |  |
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `50` |  |

**Response `200`**: [AuditPage](#schema-auditpage)

### `GET /v1/me`

Get Me

**Response `200`**: [MeOut](#schema-meout)

### `GET /v1/roles`

List Roles

**Response `200`**: [RoleList](#schema-rolelist)

### `POST /v1/roles`

Create Role

**Body** (`application/json`): [RoleCreate](#schema-rolecreate)

**Response `201`**: [RoleOut](#schema-roleout)

### `DELETE /v1/roles/{role_id}`

Delete Role

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `role_id` | path | integer | yes | ≥ 1 | Role id |

**Response `204`**: no body

### `PATCH /v1/roles/{role_id}`

Update Role

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `role_id` | path | integer | yes | ≥ 1 | Role id |

**Body** (`application/json`): [RoleUpdate](#schema-roleupdate)

**Response `200`**: [RoleOut](#schema-roleout)

## auth

### `POST /v1/auth/confirmations`

Confirm an action by key

**Body** (`application/json`): [ConfirmationIn](#schema-confirmationin)

**Response `200`**: [CeremonyOut](#schema-ceremonyout)

### `POST /v1/auth/email`

Send a sign-in link by e-mail

**Body** (`application/json`): [EmailIn](#schema-emailin)

**Response `202`**: dict[string, string]

### `GET /v1/auth/factors`

My second factors

**Response `200`**: [FactorsOut](#schema-factorsout)

### `GET /v1/auth/login/{provider}`

Start a sign-in (or a link) with a provider

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `provider` | path | string | yes |  |  |
| `return_to` | query | string \| null | no |  |  |
| `link` | query | boolean | no | default `False` |  |

**Response `200`**: no body

### `POST /v1/auth/logout`

Sign out of this session

**Response `204`**: no body

### `GET /v1/auth/methods`

My sign-in methods

**Response `200`**: list[[MethodOut](#schema-methodout)]

### `DELETE /v1/auth/methods/{kind}/{method_id}`

Remove a method

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `kind` | path | string | yes |  |  |
| `method_id` | path | integer | yes | ≥ 1 |  |

**Response `204`**: no body

### `POST /v1/auth/passkey`

Sign in with a passkey

**Body** (`application/json`): [CeremonyIn](#schema-ceremonyin)

**Response `200`**: dict[string, string]

### `POST /v1/auth/passkey/options`

Passkey sign-in options

**Response `200`**: [CeremonyOut](#schema-ceremonyout)

### `GET /v1/auth/providers`

Available sign-in methods

**Response `200`**: [ProvidersOut](#schema-providersout)

### `POST /v1/auth/recovery-codes`

New recovery codes

**Response `200`**: [RecoveryOut](#schema-recoveryout)

### `DELETE /v1/auth/secure`

Close the secure session

**Response `204`**: no body

### `POST /v1/auth/secure`

Open a secure session

**Body** (`application/json`): [SecureOpenIn](#schema-secureopenin)

**Response `200`**: [SecureOut](#schema-secureout)

### `POST /v1/auth/secure/options`

Secure session options

**Response `200`**: [SecureOptionsOut](#schema-secureoptionsout)

### `POST /v1/auth/secure/presence`

Window presence signal

**Response `200`**: [PresenceOut](#schema-presenceout)

### `GET /v1/auth/session`

Current session

**Response `200`**: [CurrentSessionOut](#schema-currentsessionout)

### `GET /v1/auth/sessions`

My open sessions

**Response `200`**: list[[SessionOut](#schema-sessionout)]

### `DELETE /v1/auth/sessions/{session_id}`

Revoke one of my sessions

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `session_id` | path | integer | yes | ≥ 1 |  |

**Response `204`**: no body

### `DELETE /v1/auth/totp`

Remove the authenticator app

**Response `204`**: no body

### `POST /v1/auth/totp`

Start authenticator-app setup

**Response `200`**: [TotpEnrollOut](#schema-totpenrollout)

### `POST /v1/auth/totp/confirm`

Activate the app

**Body** (`application/json`): [CodeIn](#schema-codein)

**Response `200`**: [RecoveryOut](#schema-recoveryout)

### `POST /v1/auth/webauthn`

Register a security key or passkey

**Body** (`application/json`): [RegisterIn](#schema-registerin)

**Response `201`**: dict[string, string]

### `POST /v1/auth/webauthn/options`

Register a key: options

**Body** (`application/json`): [RegisterOptionsIn](#schema-registeroptionsin)

**Response `200`**: [CeremonyOut](#schema-ceremonyout)

### `DELETE /v1/auth/webauthn/{credential_id}`

Remove a key

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `credential_id` | path | integer | yes | ≥ 1 |  |

**Response `204`**: no body

## badges

### `GET /v1/badges`

List Badges

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | `"active"` \| `"revoked"` \| `"blocked"` \| null | no | default `"active"` |  |
| `category` | query | [BadgeCategory](#schema-badgecategory) \| null | no |  |  |
| `source` | query | `"manual"` \| `"request"` \| `"wikidata"` \| `"x_government"` \| null | no |  |  |
| `platform` | query | string \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |
| `offset` | query | integer | no | ≥ 0, default `0` |  |

**Response `200`**: list[object]

### `GET /v1/badges/accounts/{platform}/{external_id}`

Public details of one account: badge and all active affiliations.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Response `200`**: object

### `PUT /v1/badges/accounts/{platform}/{external_id}`

Grant or update a badge (manual). Refused on a blocked account (`TWR-BDG-004`).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Body** (`application/json`): [BadgeIn](#schema-badgein)

**Response `200`**: object

### `GET /v1/badges/accounts/{platform}/{external_id}/badge`

Team view of the badge row (any status, internal fields).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Response `200`**: object

### `POST /v1/badges/accounts/{platform}/{external_id}/block`

Block from badges (even if Wikidata or X would give one).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__badges__ReasonIn](#schema-tower-gate-routes-badges-reasonin)

**Response `200`**: object

### `GET /v1/badges/accounts/{platform}/{external_id}/history`

Grants, revocations, blocks and affiliations of the account, with who did them.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |

**Response `200`**: list[object]

### `GET /v1/badges/accounts/{platform}/{external_id}/org-keys`

List Org Keys

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Response `200`**: list[object]

### `POST /v1/badges/accounts/{platform}/{external_id}/org-keys`

New organisation key. The token is shown **once**: give it to the organisation.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Body** (`application/json`): [OrgKeyIn](#schema-orgkeyin)

**Response `201`**: object

### `POST /v1/badges/accounts/{platform}/{external_id}/revoke`

Revoke Badge

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__badges__ReasonIn](#schema-tower-gate-routes-badges-reasonin)

**Response `200`**: object

### `POST /v1/badges/accounts/{platform}/{external_id}/unblock`

Unblock Account

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |

**Response `200`**: object

### `GET /v1/badges/affiliations`

List Affiliations

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | `"pending"` \| `"active"` \| `"rejected"` \| `"revoked"` \| `"expired"` \| null | no |  |  |
| `org_platform` | query | string | no | default `"x"` |  |
| `org_id` | query | string \| null | no |  |  |
| `member_platform` | query | string | no | default `"x"` |  |
| `member_id` | query | string \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |
| `offset` | query | integer | no | ≥ 0, default `0` |  |

**Response `200`**: list[object]

### `POST /v1/badges/affiliations`

Create Affiliation

**Body** (`application/json`): [AffiliationIn](#schema-affiliationin)

**Response `201`**: object

### `GET /v1/badges/affiliations/{public_id}`

Get Affiliation

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Response `200`**: object

### `POST /v1/badges/affiliations/{public_id}/primary`

Make this active affiliation the displayed one (team).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Response `200`**: object

### `POST /v1/badges/affiliations/{public_id}/reconfirm`

Renew an active affiliation for one more year (team or the organisation).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Response `200`**: object

### `POST /v1/badges/affiliations/{public_id}/reject`

Reject Affiliation

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__badges__ReasonIn](#schema-tower-gate-routes-badges-reasonin)

**Response `200`**: object

### `POST /v1/badges/affiliations/{public_id}/revoke`

Revoke Affiliation

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__badges__ReasonIn](#schema-tower-gate-routes-badges-reasonin)

**Response `200`**: object

### `POST /v1/badges/affiliations/{public_id}/validate`

`pending` or `expired` → `active` for one year (team or the organisation).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Response `200`**: object

### `GET /v1/badges/categories`

Categories, colours and priority order (static: cache it).

**Response `200`**: list[[CategoryOut](#schema-categoryout)]

### `GET /v1/badges/imports`

Imports

**Response `200`**: list[object]

### `POST /v1/badges/imports/wikidata`

Start a Wikidata import now (needs a hangar running the `badges` service).

**Body** (`application/json`): [ImportIn](#schema-importin)

**Response `202`**: object

### `GET /v1/badges/logos/{name}`

Organisation icon stored by Tower (public, immutable: `{sha256}.{ext}`).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | pattern `^[0-9a-f]{64}\.(png\|ico\|jpg\|gif\|webp)$` |  |

**Response `200`**: no body

### `GET /v1/badges/lookup`

Batch lookup for the extension: `ids` = up to 100 comma-separated native ids. Cacheable: `Cache-Control: public, max-age=…` and a strong `ETag` (send it back in `If-None-Match` to get a 304). Sort the ids for better shared-cache hits.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `ids` | query | string | yes | max. length 2100 |  |
| `platform` | query | string | no | max. length 32, default `"x"` |  |

**Response `200`**: [LookupOut](#schema-lookupout)

### `POST /v1/badges/org-keys/{public_id}/revoke`

Revoke Org Key

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Response `204`**: no body

### `GET /v1/badges/reports`

List Reports

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | `"open"` \| `"resolved"` \| `"dismissed"` \| null | no | default `"open"` |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |
| `offset` | query | integer | no | ≥ 0, default `0` |  |

**Response `200`**: list[object]

### `POST /v1/badges/reports`

Report a wrong badge or affiliation. Nothing about the reporter is stored.

**Body** (`application/json`): [ReportIn](#schema-reportin)

**Response `201`**: [SubmittedOut](#schema-submittedout)

### `GET /v1/badges/reports/{public_id}`

Get Report

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Response `200`**: object

### `POST /v1/badges/reports/{public_id}/resolve`

Resolve Report

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__badges__ResolveIn](#schema-tower-gate-routes-badges-resolvein)

**Response `200`**: object

### `GET /v1/badges/requests`

List Requests

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | `"pending"` \| `"approved"` \| `"rejected"` \| null | no | default `"pending"` |  |
| `kind` | query | `"badge"` \| `"affiliation"` \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |
| `offset` | query | integer | no | ≥ 0, default `0` |  |

**Response `200`**: list[object]

### `POST /v1/badges/requests`

Badge or affiliation request (website, organisation). Rate-limited per IP.

**Body** (`application/json`): [RequestIn](#schema-requestin)

**Response `201`**: [SubmittedOut](#schema-submittedout)

### `GET /v1/badges/requests/{public_id}`

Get Request

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Response `200`**: object

### `POST /v1/badges/requests/{public_id}/approve`

Approve Request

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__badges__DecisionIn](#schema-tower-gate-routes-badges-decisionin)

**Response `200`**: object

### `POST /v1/badges/requests/{public_id}/reject`

Reject Request

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__badges__DecisionIn](#schema-tower-gate-routes-badges-decisionin)

**Response `200`**: object

### `GET /v1/badges/resolve/x/{handle}`

Native id of an X handle, read with the official X API (`badges:manage`; one billable user read on `provider:x`). The account is then known by its id only.

Permissions named: `badges:manage`, `provider:x`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `handle` | path | string | yes |  |  |

**Response `200`**: object

### `POST /v1/badges/x-government-hints`

X ids the extension saw with a government check mark. Checked with the X API before any badge (hints are never trusted).

**Body** (`application/json`): [HintsIn](#schema-hintsin)

**Response `202`**: [HintsOut](#schema-hintsout)

### `GET /v1/org/affiliations`

List Affiliations

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | `"pending"` \| `"active"` \| `"rejected"` \| `"revoked"` \| `"expired"` \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |
| `offset` | query | integer | no | ≥ 0, default `0` |  |

**Response `200`**: list[object]

### `POST /v1/org/affiliations`

Affiliate an account: active at once (validated by the organisation), one year.

**Body** (`application/json`): [OrgAffiliationIn](#schema-orgaffiliationin)

**Response `201`**: object

### `GET /v1/org/me`

The organisation behind the token and its badge.

**Response `200`**: object

## cases

### `GET /v1/cases`

List Cases

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | [CaseStatus](#schema-casestatus) \| null | no |  |  |
| `kind` | query | [CaseKind](#schema-casekind) \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `50` |  |
| `before_id` | query | integer \| null | no |  |  |

**Response `200`**: list[[CaseOut](#schema-caseout)] \| list[[CasePublicOut](#schema-casepublicout)]

### `POST /v1/cases`

Open Case

**Body** (`application/json`): [CaseCreate](#schema-casecreate)

**Response `201`**: [CaseOut](#schema-caseout)

### `GET /v1/cases/queue`

Requested cases, highest score first (`cases:read`).

Permissions named: `cases:read`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `50` |  |
| `offset` | query | integer | no | ≥ 0, ≤ 10000, default `0` |  |

**Response `200`**: list[[QueueEntryOut](#schema-queueentryout)]

### `GET /v1/cases/search`

Search and filter cases, numbered pages with the total (public: published only).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `q` | query | string \| null | no | max. length 200 | Text searched in the title and the claim |
| `kind` | query | [CaseKind](#schema-casekind) \| null | no |  |  |
| `status` | query | [CaseStatus](#schema-casestatus) \| null | no |  | Team only (public: published) |
| `veracity` | query | list[[Veracity](#schema-veracity)] \| null | no |  | Repeatable (OR) |
| `claim_type` | query | list[[ClaimType](#schema-claimtype)] \| null | no |  | Repeatable (OR) |
| `context_need` | query | [ContextNeed](#schema-contextneed) \| null | no |  |  |
| `context_type` | query | list[[ContextType](#schema-contexttype)] \| null | no |  | Context mechanism of the published verdict, repeatable (OR) |
| `lang` | query | string \| null | no | pattern `^[A-Za-z]{2,3}$` | Original claim language |
| `jurisdiction` | query | string \| null | no | pattern `^[A-Za-z]{2,3}$` | ISO 3166 code, EU or INT |
| `platform` | query | [Platform](#schema-platform) \| null | no |  |  |
| `since` | query | string (date-time) \| null | no |  | Created at or after (ISO 8601) |
| `until` | query | string (date-time) \| null | no |  | Created before (ISO 8601) |
| `sort` | query | [SearchSort](#schema-searchsort) | no | default `"newest"` |  |
| `page` | query | integer | no | ≥ 1, default `1` |  |
| `per_page` | query | integer | no | ≥ 1, ≤ 100, default `20` |  |

**Response `200`**: [CasePageOut](#schema-casepageout)

### `GET /v1/cases/stats`

Counts of the cases matching the same filters as the search.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `q` | query | string \| null | no | max. length 200 | Text searched in the title and the claim |
| `kind` | query | [CaseKind](#schema-casekind) \| null | no |  |  |
| `status` | query | [CaseStatus](#schema-casestatus) \| null | no |  | Team only (public: published) |
| `veracity` | query | list[[Veracity](#schema-veracity)] \| null | no |  | Repeatable (OR) |
| `claim_type` | query | list[[ClaimType](#schema-claimtype)] \| null | no |  | Repeatable (OR) |
| `context_need` | query | [ContextNeed](#schema-contextneed) \| null | no |  |  |
| `context_type` | query | list[[ContextType](#schema-contexttype)] \| null | no |  | Context mechanism of the published verdict, repeatable (OR) |
| `lang` | query | string \| null | no | pattern `^[A-Za-z]{2,3}$` | Original claim language |
| `jurisdiction` | query | string \| null | no | pattern `^[A-Za-z]{2,3}$` | ISO 3166 code, EU or INT |
| `platform` | query | [Platform](#schema-platform) \| null | no |  |  |
| `since` | query | string (date-time) \| null | no |  | Created at or after (ISO 8601) |
| `until` | query | string (date-time) \| null | no |  | Created before (ISO 8601) |
| `interval` | query | [StatsInterval](#schema-statsinterval) | no | default `"month"` |  |

**Response `200`**: [CaseStatsOut](#schema-casestatsout)

### `GET /v1/cases/{case_id}`

Get Case

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Response `200`**: [CaseOut](#schema-caseout) \| [CasePublicOut](#schema-casepublicout)

### `POST /v1/cases/{case_id}/ai-request`

Queue the automatic investigation of the case content (`factcheck:ai_request`).

Permissions named: `factcheck:ai_request`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Response `202`**: [AiRequestOut](#schema-airequestout)

### `POST /v1/cases/{case_id}/corrections`

Publish a corrected version of a published verdict (`cases:decide`).

Permissions named: `cases:decide`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [CorrectionIn](#schema-correctionin)

**Response `201`**: [VerdictOut](#schema-verdictout)

### `GET /v1/cases/{case_id}/details`

Everything about a case (public: published cases, validated verdicts).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `lang` | query | string \| null | no | max. length 16 | Note language |

**Response `200`**: [CaseDetailsOut](#schema-casedetailsout)

### `PUT /v1/cases/{case_id}/discord-thread`

Record the Discord forum post showing the case (intercom).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [DiscordThreadIn](#schema-discordthreadin)

**Response `204`**: no body

### `POST /v1/cases/{case_id}/evidence`

Add evidence: accepted for the investigator, proposed for a contributor (`cases:contribute`).

Permissions named: `cases:contribute`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [EvidenceIn](#schema-evidencein)

**Response `201`**: [EvidenceOut](#schema-evidenceout)

### `PATCH /v1/cases/{case_id}/evidence/{evidence_id}`

Correct your own evidence (only the given fields). Accepted evidence edited by anyone but the investigator goes back to review.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `evidence_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [EvidenceEditIn](#schema-evidenceeditin)

**Response `200`**: [EvidenceOut](#schema-evidenceout)

### `POST /v1/cases/{case_id}/evidence/{evidence_id}/decision`

Accept or reject proposed evidence (investigator or `cases:decide`).

Permissions named: `cases:decide`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `evidence_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [tower__gate__schemas_instruction__DecisionIn](#schema-tower-gate-schemas-instruction-decisionin)

**Response `200`**: [EvidenceOut](#schema-evidenceout)

### `POST /v1/cases/{case_id}/evidence/{evidence_id}/withdraw`

Withdraw your own evidence (kept, marked rejected « withdrawn by its contributor »).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `evidence_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [WithdrawIn](#schema-withdrawin)

**Response `200`**: [EvidenceOut](#schema-evidenceout)

### `PUT /v1/cases/{case_id}/framing`

Write or revise the framing (investigator; reason once research started).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [FramingIn](#schema-framingin)

**Response `200`**: [FramingOut](#schema-framingout)

### `GET /v1/cases/{case_id}/history`

Case History

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Response `200`**: list[[CaseEventOut](#schema-caseeventout)]

### `GET /v1/cases/{case_id}/instruction`

Framing, evidence and note proposals (`cases:read`). Rejected rows and contributor identities are for `cases:review` holders.

Permissions named: `cases:read`, `cases:review`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Response `200`**: [InstructionOut](#schema-instructionout)

### `POST /v1/cases/{case_id}/notes`

Propose the wording of the context note (`cases:contribute`).

Permissions named: `cases:contribute`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [NoteIn](#schema-notein)

**Response `201`**: [NoteProposalOut](#schema-noteproposalout)

### `PATCH /v1/cases/{case_id}/notes/{note_id}`

Rewrite your own note proposal (back to review if it was accepted).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `note_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [NoteEditIn](#schema-noteeditin)

**Response `200`**: [NoteProposalOut](#schema-noteproposalout)

### `POST /v1/cases/{case_id}/notes/{note_id}/decision`

Accept or reject a proposed note (investigator or `cases:decide`).

Permissions named: `cases:decide`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `note_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [tower__gate__schemas_instruction__DecisionIn](#schema-tower-gate-schemas-instruction-decisionin)

**Response `200`**: [NoteProposalOut](#schema-noteproposalout)

### `POST /v1/cases/{case_id}/notes/{note_id}/withdraw`

Withdraw your own note proposal.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `note_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [WithdrawIn](#schema-withdrawin)

**Response `200`**: [NoteProposalOut](#schema-noteproposalout)

### `POST /v1/cases/{case_id}/publish`

Mark Published

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [PublishIn](#schema-publishin)

**Response `200`**: [CaseOut](#schema-caseout)

### `POST /v1/cases/{case_id}/queue`

Move a case in the queue or set its risk and reach (`queue:manage`, reason).

Permissions named: `queue:manage`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [QueueChangeIn](#schema-queuechangein)

**Response `200`**: [QueueEntryOut](#schema-queueentryout)

### `POST /v1/cases/{case_id}/requests`

« Me too »: one more person asks for this fact-check (`cases:create`).

Permissions named: `cases:create`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Response `200`**: [CaseOut](#schema-caseout)

### `POST /v1/cases/{case_id}/reviews`

Review the submitted verdict (`cases:review`, never its writer). With `publish`, an editor (`cases:decide`) approves and publishes in one action.

Permissions named: `cases:decide`, `cases:review`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [tower__gate__schemas_verdicts__ReviewIn](#schema-tower-gate-schemas-verdicts-reviewin)

**Response `201`**: [tower__gate__schemas_verdicts__ReviewOut](#schema-tower-gate-schemas-verdicts-reviewout)

### `POST /v1/cases/{case_id}/transitions`

Transition

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [TransitionIn](#schema-transitionin)

**Response `200`**: [CaseOut](#schema-caseout)

### `POST /v1/cases/{case_id}/validate`

Validate and publish the verdict (`cases:decide`).

Permissions named: `cases:decide`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [ValidateIn](#schema-validatein)

**Response `200`**: [CaseOut](#schema-caseout)

### `GET /v1/cases/{case_id}/verdict`

Published verdict (`cases:read_public`); the open draft and its reviews are only given to `cases:review` holders.

Permissions named: `cases:read_public`, `cases:review`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Response `200`**: [VerdictViewOut](#schema-verdictviewout)

### `PUT /v1/cases/{case_id}/verdict`

Write or replace the draft verdict (investigator, `cases:review`).

Permissions named: `cases:review`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [VerdictIn](#schema-verdictin)

**Response `200`**: [VerdictOut](#schema-verdictout)

### `POST /v1/cases/{case_id}/verdict/check`

Dry run of the submission (`cases:review`): every blocking problem at once, and warnings. Checks the given fields, or the stored draft when none is given.

Permissions named: `cases:review`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [VerdictCheckIn](#schema-verdictcheckin) \| null

**Response `200`**: [ReadinessOut](#schema-readinessout)

### `POST /v1/cases/{case_id}/verdict/submit`

Submit the draft for review (investigator): six tests checked, evidence sufficient.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [SubmitIn](#schema-submitin)

**Response `200`**: [CaseOut](#schema-caseout)

### `GET /v1/corrections`

Public correction log, newest first (`cases:read_public`).

Permissions named: `cases:read_public`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `50` |  |
| `before` | query | string (uuid) \| null | no |  | Id of the last entry seen. |

**Response `200`**: list[[CorrectionOut](#schema-correctionout)]

### `GET /v1/factcheck/status`

Fact-check state of a content: unverified, in progress or verified.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | query | string | yes | max. length 32 |  |
| `external_id` | query | string | yes | max. length 256 |  |

**Response `200`**: [FactcheckStatusOut](#schema-factcheckstatusout)

## discussions

### `GET /v1/cases/{case_id}/discussion`

Thread of a case, chronological (`discussions:read` and the case readable).

Permissions named: `discussions:read`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |
| `after` | query | string \| null | no | max. length 64 |  |
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `50` |  |

**Response `200`**: [ThreadOut](#schema-threadout)

### `PUT /v1/cases/{case_id}/discussion/closure`

Close or reopen the discussion of a case (`discussions:moderate`).

Permissions named: `discussions:moderate`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [ClosureIn](#schema-closurein)

**Response `200`**: [ClosureOut](#schema-closureout)

### `POST /v1/cases/{case_id}/discussion/messages`

Post a Markdown message or a reply (`discussions:post`; refused when closed).

Permissions named: `discussions:post`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `case_id` | path | string | yes | min. length 8, max. length 36 | Short id of the case (8 hex characters or more); the full public id is still accepted during the transition. |

**Body** (`application/json`): [PostIn](#schema-postin)

**Response `201`**: [PostedOut](#schema-postedout)

### `POST /v1/discussion/messages/{message_id}/hide`

Hide a message with a public reason (`discussions:moderate`).

Permissions named: `discussions:moderate`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `message_id` | path | string (uuid) | yes |  | Id of the discussion message |

**Body** (`application/json`): [tower__gate__routes__discussions__ReasonIn](#schema-tower-gate-routes-discussions-reasonin)

**Response `200`**: [MessageStateOut](#schema-messagestateout)

### `DELETE /v1/discussion/messages/{message_id}/reactions/{emoji}`

Remove one's own reaction (idempotent).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `message_id` | path | string (uuid) | yes |  | Id of the discussion message |
| `emoji` | path | string | yes | max. length 64 | Emoji or :shortcode: (URL-encoded) |

**Response `200`**: list[[ReactionOut](#schema-reactionout)]

### `PUT /v1/discussion/messages/{message_id}/reactions/{emoji}`

React to a message (`discussions:post`; idempotent).

Permissions named: `discussions:post`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `message_id` | path | string (uuid) | yes |  | Id of the discussion message |
| `emoji` | path | string | yes | max. length 64 | Emoji or :shortcode: (URL-encoded) |

**Response `200`**: list[[ReactionOut](#schema-reactionout)]

### `POST /v1/discussion/messages/{message_id}/restore`

Show a hidden message again (`discussions:moderate`).

Permissions named: `discussions:moderate`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `message_id` | path | string (uuid) | yes |  | Id of the discussion message |

**Response `200`**: [MessageStateOut](#schema-messagestateout)

## drafts

### `GET /v1/drafts`

List Drafts

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | `"pending"` | no | default `"pending"` |  |
| `notified` | query | boolean \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `50` |  |
| `before_id` | query | integer \| null | no |  |  |

**Response `200`**: list[[DraftOut](#schema-draftout)]

### `GET /v1/drafts/{draft_id}`

Get Draft

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `draft_id` | path | string (uuid) | yes |  |  |

**Response `200`**: [DraftOut](#schema-draftout)

### `POST /v1/drafts/{draft_id}/notified`

Mark Notified

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `draft_id` | path | string (uuid) | yes |  |  |

**Response `204`**: no body

### `POST /v1/drafts/{draft_id}/review`

Review Draft

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `draft_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [tower__gate__schemas__ReviewIn](#schema-tower-gate-schemas-reviewin)

**Response `200`**: [tower__gate__schemas__ReviewOut](#schema-tower-gate-schemas-reviewout)

## errors

### `GET /v1/errors`

List Errors

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `include_resolved` | query | boolean | no | default `False` |  |
| `code` | query | string \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 200, default `50` |  |

**Response `200`**: list[[ErrorReportOut](#schema-errorreportout)]

### `GET /v1/errors/catalog`

Public error code catalog (for clients: website, extension, bot).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `prefix` | query | string \| null | no | max. length 40 | Only codes starting with this prefix, e.g. TWR-DOS or TWR-DOS-01. |

**Response `200`**: list[[ErrorCodeOut](#schema-errorcodeout)]

### `GET /v1/errors/{fingerprint}`

Get Error

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `fingerprint` | path | string | yes |  |  |

**Response `200`**: [ErrorReportDetail](#schema-errorreportdetail)

### `POST /v1/errors/{fingerprint}/resolve`

Resolve Error

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `fingerprint` | path | string | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__errors__ResolveIn](#schema-tower-gate-routes-errors-resolvein)

**Response `200`**: [ErrorReportOut](#schema-errorreportout)

## events

### `GET /v1/events`

Stream Events

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `after` | query | string \| null | no |  |  |
| `topics` | query | list[string] \| null | no |  |  |
| `last-event-id` | header | string \| null | no |  |  |

**Response `200`**: no body

### `GET /v1/events/cursors/{name}`

Stored SSE position of a service client (null when never stored).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes |  |  |

**Response `200`**: [CursorOut](#schema-cursorout)

### `PUT /v1/events/cursors/{name}`

Store the SSE position of a service client (resume without loss).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes |  |  |

**Body** (`application/json`): [CursorIn](#schema-cursorin)

**Response `200`**: [CursorOut](#schema-cursorout)

## factcheck

### `GET /v1/factcheck/in-progress`

Fact-checks being prepared: team requests not yet extracted and investigations not yet assembled into a draft (failed ones for 24 hours), newest first.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | ≥ 1, ≤ 100, default `25` |  |

**Response `200`**: [FactcheckInProgressOut](#schema-factcheckinprogressout)

### `POST /v1/factcheck/manual`

Manual note: a draft written by the team, reviewed like the others (no model).

**Body** (`application/json`): [ManualNoteIn](#schema-manualnotein)

**Response `202`**: [ManualNoteOut](#schema-manualnoteout)

### `POST /v1/factcheck/requests`

Request Factcheck

**Body** (`application/json`): [FactcheckRequestIn](#schema-factcheckrequestin)

**Response `202`**: [FactcheckRequestOut](#schema-factcheckrequestout)

## groups

### `GET /v1/groups/{group_id}`

Group with its reference fact and band, active verdict, active members, journal.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `group_id` | path | string (uuid) | yes |  |  |

**Response `200`**: [GroupOut](#schema-groupout)

### `GET /v1/groups/{group_id}/members`

Claims of the group (`include_removed`: also those moved by a merge or split).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `group_id` | path | string (uuid) | yes |  |  |
| `include_removed` | query | boolean | no | default `False` |  |

**Response `200`**: list[[MemberOut](#schema-memberout)]

### `POST /v1/groups/{group_id}/split`

Move claims into a NEW group without verdict (no verdict is ever propagated).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `group_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [SplitIn](#schema-splitin)

**Response `200`**: [GroupOut](#schema-groupout)

### `POST /v1/groups/{target}/merge`

Absorb `source_group_id` into `target` (errors TWR-FCK-021 to 023).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `target` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [MergeIn](#schema-mergein)

**Response `200`**: [GroupOut](#schema-groupout)

## health

### `GET /health`

Liveness: does not touch the database (Railway healthcheck).

**Response `200`**: dict[string, string]

### `GET /ready`

Readiness: the database responds.

**Response `200`**: no body

## ids

### `GET /v1/ids/{kind}/{ref}`

Full public id of the item whose id starts with `ref` (6 characters or more). `TWR-GEN-002` when none matches, `TWR-GEN-005` when several do.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `kind` | path | `"case"` \| `"group"` \| `"claim"` \| `"draft"` \| `"affiliation"` \| `"badge_request"` \| `"badge_report"` \| `"org_key"` | yes |  |  |
| `ref` | path | string | yes |  |  |

**Response `200`**: [ResolvedId](#schema-resolvedid)

## ingestion

### `GET /v1/ingest/config`

Ingest Config

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `if-none-match` | header | string \| null | no |  |  |

**Response `200`**: [FiltersOut](#schema-filtersout)

### `POST /v1/ingest/observations`

Ingest Observations

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `x-installation-token` | header | string \| null | no |  |  |

**Response `202`**: [IngestOut](#schema-ingestout)

## llm

### `GET /v1/llm/usage`

Llm Usage

**Response `200`**: [UsageOut](#schema-usageout)

## ops

### `GET /v1/ops/commands`

List Commands

**Response `200`**: list[[CommandOut](#schema-commandout)]

### `POST /v1/ops/commands`

Create

**Body** (`application/json`): [CommandIn](#schema-commandin)

**Response `201`**: [CommandOut](#schema-commandout)

### `GET /v1/ops/commands/{command_id}`

Get

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `command_id` | path | integer | yes | ≥ 1 |  |

**Response `200`**: [CommandOut](#schema-commandout)

### `POST /v1/ops/commands/{command_id}/options`

WebAuthn options whose challenge is bound to the exact command and stage.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `command_id` | path | integer | yes | ≥ 1 |  |

**Response `200`**: object

### `POST /v1/ops/commands/{command_id}/signatures`

Sign

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `command_id` | path | integer | yes | ≥ 1 |  |

**Body** (`application/json`): [SignatureIn](#schema-signaturein)

**Response `200`**: [CommandOut](#schema-commandout)

## public

### `GET /v1/content/{platform}/{external_id}/verdict`

Public Verdict

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `external_id` | path | string | yes |  |  |
| `lang` | query | string \| null | no | max. length 16 |  |

**Response `200`**: [PublicVerdictOut](#schema-publicverdictout)

### `GET /v1/verdict-index/{platform}/{bucket}`

Posts of a hash bucket that have a visible verdict (extension, all posts). `bucket` = first 4 hex characters of `sha256(UTF-8 native id)`. Compare the full hashes locally, then call `/v1/content/{platform}/{external_id}/verdict` on a match only. Cacheable: `Cache-Control` and a strong `ETag` (`If-None-Match` → 304).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `platform` | path | string | yes |  |  |
| `bucket` | path | string | yes |  |  |

**Response `200`**: [VerdictBucketOut](#schema-verdictbucketout)

## quotas

### `GET /v1/me/quotas`

My Quotas

**Response `200`**: [MyQuotas](#schema-myquotas)

### `GET /v1/quotas`

Quota Catalog

**Response `200`**: [QuotaCatalog](#schema-quotacatalog)

### `PUT /v1/roles/{role_id}/quotas`

Put Role Quotas

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `role_id` | path | integer | yes | ≥ 1 | Role id |

**Body** (`application/json`): [RoleQuotasIn](#schema-rolequotasin)

**Response `200`**: [RoleQuotasOut](#schema-rolequotasout)

## references

### `GET /v1/reference-facts`

List Facts

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | string \| null | no | max. length 16 |  |
| `indicator` | query | string \| null | no | max. length 100 |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |

**Response `200`**: list[[FactOut](#schema-factout)]

### `POST /v1/reference-facts`

New pending fact (it serves only once a reviewer validated it).

**Body** (`application/json`): [FactIn](#schema-factin)

**Response `201`**: [FactOut](#schema-factout)

### `POST /v1/reference-facts/from-verdict`

Fact sheet created from an active verdict of a statistic claim.

**Body** (`application/json`): [FactFromVerdictIn](#schema-factfromverdictin)

**Response `201`**: [FactOut](#schema-factout)

### `GET /v1/reference-facts/{fact_id}`

Get Fact

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `fact_id` | path | string (uuid) | yes |  |  |

**Response `200`**: [FactOut](#schema-factout)

### `GET /v1/reference-facts/{fact_id}/bands`

List Bands

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `fact_id` | path | string (uuid) | yes |  |  |

**Response `200`**: list[[BandOut](#schema-bandout)]

### `POST /v1/reference-facts/{fact_id}/reject`

Reject Fact

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `fact_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__references__ReasonIn](#schema-tower-gate-routes-references-reasonin)

**Response `200`**: [FactOut](#schema-factout)

### `POST /v1/reference-facts/{fact_id}/validate`

pending -> validated; the bands of the linked groups are computed.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `fact_id` | path | string (uuid) | yes |  |  |

**Response `200`**: [FactOut](#schema-factout)

### `POST /v1/verdict-bands`

Validate the outcome of (fact, band, side) once; new variants inherit it.

**Body** (`application/json`): [BandIn](#schema-bandin)

**Response `201`**: [BandOut](#schema-bandout)

### `POST /v1/verdict-bands/from-verdict`

Band outcome taken from an active verdict (its own veracity and context).

**Body** (`application/json`): [BandFromVerdictIn](#schema-bandfromverdictin)

**Response `201`**: [BandOut](#schema-bandout)

### `POST /v1/verdict-bands/{band_id}/revoke`

Revoke Band

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `band_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [tower__gate__routes__references__ReasonIn](#schema-tower-gate-routes-references-reasonin)

**Response `200`**: [BandOut](#schema-bandout)

## registry

### `GET /v1/countries/{country}/elections`

List Country Elections

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `country` | path | string | yes |  |  |
| `upcoming_from` | query | string (date) \| null | no |  |  |

**Response `200`**: list[[ElectionOut](#schema-electionout)]

### `PUT /v1/countries/{country}/elections`

Upsert one election, identified by `(kind, first_round)`.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `country` | path | string | yes |  |  |

**Body** (`application/json`): [ElectionIn](#schema-electionin)

**Response `200`**: [ElectionOut](#schema-electionout)

### `GET /v1/countries/{country}/legal-portals`

List Portals

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `country` | path | string | yes |  |  |

**Response `200`**: list[[PortalOut](#schema-portalout)]

### `PUT /v1/countries/{country}/legal-portals`

Upsert one legal portal of the country, identified by its URL.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `country` | path | string | yes |  |  |

**Body** (`application/json`): [PortalIn](#schema-portalin)

**Response `200`**: [PortalOut](#schema-portalout)

### `GET /v1/countries/{country}/sources`

List Sources

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `country` | path | string | yes |  |  |
| `source_type` | query | string \| null | no | max. length 32 |  |

**Response `200`**: list[[SourceOut](#schema-sourceout)]

### `PUT /v1/countries/{country}/sources`

Upsert one source of the country, identified by `(source_type, key)`.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `country` | path | string | yes |  |  |

**Body** (`application/json`): [SourceIn](#schema-sourcein)

**Response `200`**: [SourceOut](#schema-sourceout)

### `GET /v1/registry`

List Entries

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `country` | query | string \| null | no | max. length 8 |  |
| `tier` | query | string \| null | no | max. length 16 |  |
| `active` | query | boolean \| null | no | default `True` |  |
| `q` | query | string \| null | no | max. length 100 |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |
| `offset` | query | integer | no | ≥ 0, default `0` |  |

**Response `200`**: list[[EntryOut](#schema-entryout)]

### `POST /v1/registry`

Create Entry

**Body** (`application/json`): [EntryIn](#schema-entryin)

**Response `201`**: [EntryOut](#schema-entryout)

### `GET /v1/registry/export`

Published registry: every active entry, with a content digest.

**Response `200`**: [ExportOut](#schema-exportout)

### `GET /v1/registry/proposals`

Rating proposals: all of them for `registry:write`, one's own otherwise.

Permissions named: `registry:write`

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `status` | query | string \| null | no | max. length 16, default `"proposed"` |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |

**Response `200`**: list[[ProposalOut](#schema-proposalout)]

### `POST /v1/registry/proposals`

Propose a rating for an unrated source; the team accepts or rejects it.

**Body** (`application/json`): [ProposalIn](#schema-proposalin)

**Response `201`**: [ProposalOut](#schema-proposalout)

### `POST /v1/registry/proposals/{proposal_id}/decision`

Accept (creates the registry entry) or reject a pending proposal.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `proposal_id` | path | string | yes |  |  |

**Body** (`application/json`): [ProposalDecisionIn](#schema-proposaldecisionin)

**Response `200`**: [ProposalOut](#schema-proposalout)

### `GET /v1/registry/{ref}`

By numeric id or by domain.

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `ref` | path | string | yes |  |  |

**Response `200`**: [EntryOut](#schema-entryout)

### `PATCH /v1/registry/{ref}`

Update Entry

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `ref` | path | string | yes |  |  |

**Body** (`application/json`): [EntryPatch](#schema-entrypatch)

**Response `200`**: [EntryOut](#schema-entryout)

### `POST /v1/registry/{ref}/deactivate`

Deactivate Entry

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `ref` | path | string | yes |  |  |

**Body** (`application/json`): [DeactivateIn](#schema-deactivatein)

**Response `200`**: [EntryOut](#schema-entryout)

### `GET /v1/registry/{ref}/history`

History

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `ref` | path | string | yes |  |  |

**Response `200`**: list[[VersionOut](#schema-versionout)]

### `POST /v1/registry/{ref}/seed-control`

Enqueue the Wikidata seeding of `controlled_by` (never overwrites a team value).

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `ref` | path | string | yes |  |  |

**Response `202`**: [SeedControlOut](#schema-seedcontrolout)

## watchlist

### `GET /v1/watched-accounts`

List Watched

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `active` | query | boolean \| null | no |  |  |
| `platform` | query | string \| null | no |  |  |
| `limit` | query | integer | no | ≥ 1, ≤ 500, default `100` |  |
| `offset` | query | integer | no | ≥ 0, default `0` |  |

**Response `200`**: list[[WatchedOut](#schema-watchedout)]

### `POST /v1/watched-accounts`

Add Watched

**Body** (`application/json`): [WatchedCreate](#schema-watchedcreate)

**Response `201`**: [WatchedOut](#schema-watchedout)

### `PATCH /v1/watched-accounts/{public_id}`

Update Watched

| Parameter | In | Type | Required | Constraints | Description |
|---|---|---|---|---|---|
| `public_id` | path | string (uuid) | yes |  |  |

**Body** (`application/json`): [WatchedUpdate](#schema-watchedupdate)

**Response `200`**: [WatchedOut](#schema-watchedout)

## Schémas

<a id="schema-accountin"></a>

### AccountIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | no | max. length 32, default `"x"` |  |
| `external_id` | string | yes | max. length 512 |  |
| `handle` | string \| null | no | max. length 100 | Informative only: accounts are always identified by their native id. |

<a id="schema-accountlist"></a>

### AccountList

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `items` | list[[AccountOut](#schema-accountout)] | yes |  |  |

<a id="schema-accountout"></a>

### AccountOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `display_name` | string \| null | yes |  |  |
| `status` | string | yes |  |  |
| `discord_id` | string \| null | yes |  |  |
| `is_owner` | boolean | yes |  |  |
| `rank` | integer | yes |  |  |
| `roles` | list[[RoleOut](#schema-roleout)] | yes |  |  |
| `allowed` | list[string] | yes |  | Personal permissions in the `allow` state. |
| `denied` | list[string] | yes |  | Personal permissions in the `deny` state (win over every role). |
| `effective_permissions` | list[string] | yes |  |  |
| `restricted_until` | string (date-time) \| null | yes |  | End of a temporary restriction (`null`: until lifted). |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-affiliationin"></a>

### AffiliationIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `member` | [AccountIn](#schema-accountin) | yes |  |  |
| `org` | [AccountIn](#schema-accountin) | yes |  |  |
| `title` | string \| null | no | max. length 120 |  |
| `validate_now` | boolean | no | default `True` | Team: active at once (validated by the team); false → pending. |

<a id="schema-airequestout"></a>

### AiRequestOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `job_id` | string \| null | yes |  |  |
| `duplicate` | boolean | yes |  |  |

<a id="schema-auditout"></a>

### AuditOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `actor` | string | yes |  |  |
| `account_id` | string \| null | yes |  |  |
| `channel` | string \| null | yes |  |  |
| `action` | string | yes |  |  |
| `outcome` | string | yes |  |  |
| `target_type` | string \| null | yes |  |  |
| `target_id` | string \| null | yes |  |  |
| `data` | object | yes |  |  |
| `reason` | string \| null | yes |  |  |
| `request_id` | string \| null | yes |  |  |
| `critical` | boolean | yes |  |  |

<a id="schema-auditpage"></a>

### AuditPage

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `items` | list[[AuditOut](#schema-auditout)] | yes |  |  |
| `next_before` | string \| null | yes |  | Pass as `before` to read older entries. |

<a id="schema-badgecategory"></a>

### BadgeCategory

Badge category (API values in English; French names in docs/badges.md).

Values: `"institutional"` \| `"organization"` \| `"media"` \| `"expert"` \| `"verified"`

<a id="schema-badgein"></a>

### BadgeIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `category` | [BadgeCategory](#schema-badgecategory) | yes |  |  |
| `label` | string \| null | no | max. length 120 |  |
| `logo_url` | string \| null | no | max. length 2048 |  |
| `expertise` | string \| null | no | max. length 120 | Field of an expert badge (`TWR-BDG-027` on another category); "" clears it. |
| `note` | string \| null | no | max. length 2000 |  |
| `handle` | string \| null | no | max. length 100 |  |
| `version` | integer \| null | no |  |  |

<a id="schema-band"></a>

### Band

Position of a claimed interval relative to a reference value (Q9).

Values: `"contains"` \| `"within_1_tau"` \| `"within_3_tau"` \| `"beyond"`

<a id="schema-bandfromverdictin"></a>

### BandFromVerdictIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `verdict_id` | string (uuid) | yes |  |  |

<a id="schema-bandin"></a>

### BandIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `fact_id` | string (uuid) | yes |  |  |
| `band` | [Band](#schema-band) | yes |  |  |
| `side` | [BandSide](#schema-bandside) | yes |  |  |
| `veracity` | [Veracity](#schema-veracity) | yes |  |  |
| `context_need` | [ContextNeed](#schema-contextneed) | yes |  |  |
| `context_types` | list[string] | no | max. items 16 |  |
| `source_verdict_id` | string (uuid) \| null | no |  |  |

<a id="schema-bandout"></a>

### BandOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `fact_id` | string | yes |  |  |
| `band` | string | yes |  |  |
| `side` | string | yes |  |  |
| `label` | string | yes |  |  |
| `veracity` | string | yes |  |  |
| `context_need` | string | yes |  |  |
| `context_types` | list[string] | yes |  |  |
| `source_verdict_id` | string \| null | yes |  |  |
| `status` | string | yes |  |  |
| `validated_by` | string | yes |  |  |
| `validated_at` | string \| null | yes |  |  |
| `revoked_by` | string \| null | yes |  |  |
| `revoked_at` | string \| null | yes |  |  |

<a id="schema-bandside"></a>

### BandSide

Values: `"none"` \| `"above"` \| `"below"`

<a id="schema-caseclaimout"></a>

### CaseClaimOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `text` | string | yes |  | In the requested language when it is French, otherwise in the post language. |
| `lang` | string | yes |  |  |
| `text_fr` | string | yes |  |  |
| `claim_type` | string | yes |  |  |
| `subject` | string \| null | yes |  |  |
| `place` | string \| null | yes |  |  |
| `period_start` | string (date) \| null | yes |  |  |
| `period_end` | string (date) \| null | yes |  |  |
| `jurisdictions` | list[string] | yes |  |  |

<a id="schema-casecontentout"></a>

### CaseContentOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `external_id` | string | yes |  |  |
| `url` | string \| null | yes |  |  |
| `lang` | string | yes |  |  |

<a id="schema-casecreate"></a>

### CaseCreate

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `kind` | [CaseKind](#schema-casekind) | yes |  |  |
| `x_post_id` | string \| null | no | pattern `^\d{1,20}$` |  |
| `title` | string \| null | no | max. length 300 |  |
| `priority` | integer | no | ≥ -100.0, ≤ 100.0, default `0` |  |
| `reason` | string \| null | no | max. length 1000 |  |

<a id="schema-casedetailsout"></a>

### CaseDetailsOut

Everything about a case: post, claim, verdict, note in the best language, number of posts carrying the claim, status timeline (`internal`: team only).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `short_id` | string | yes |  |  |
| `public_id` | string (uuid) | yes |  |  |
| `kind` | [CaseKind](#schema-casekind) | yes |  |  |
| `title` | string \| null | yes |  |  |
| `platform` | string \| null | yes |  |  |
| `x_post_id` | string \| null | yes |  |  |
| `external_id` | string \| null | yes |  |  |
| `url` | string \| null | yes |  |  |
| `published_url` | string \| null | yes |  |  |
| `published_at` | string (date-time) \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `updated_at` | string (date-time) | yes |  |  |
| `claim_type` | string \| null | yes |  |  |
| `claim_lang` | string \| null | yes |  |  |
| `jurisdictions` | list[string] | yes |  |  |
| `veracity` | string \| null | yes |  |  |
| `context_need` | string \| null | yes |  |  |
| `verdict_state` | string \| null | yes |  | `current`, `expired` or `superseded` (team: also `draft`, `rejected`). |
| `under_investigation` | boolean | no | default `False` | Banner « En instruction, pas un verdict » (requested, investigating, reviewing). |
| `status` | [CaseStatus](#schema-casestatus) \| null | no |  |  |
| `priority` | integer \| null | no |  |  |
| `assigned_to` | string \| null | no |  |  |
| `content` | [CaseContentOut](#schema-casecontentout) \| null | yes |  |  |
| `claim` | [CaseClaimOut](#schema-caseclaimout) \| null | yes |  |  |
| `verdict` | [CaseVerdictOut](#schema-caseverdictout) \| null | yes |  |  |
| `note` | [PublicNoteOut](#schema-publicnoteout) \| null | yes |  |  |
| `posts_count` | integer | yes |  |  |
| `timeline` | list[[CaseTimelineOut](#schema-casetimelineout)] | yes |  |  |
| `internal` | [CaseInternalOut](#schema-caseinternalout) \| null | no |  |  |

<a id="schema-caseeventout"></a>

### CaseEventOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `from_status` | [CaseStatus](#schema-casestatus) \| null | yes |  |  |
| `to_status` | [CaseStatus](#schema-casestatus) | yes |  |  |
| `actor` | string | yes |  |  |
| `reason` | string \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-caseinternalout"></a>

### CaseInternalOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `discord_thread_id` | string \| null | yes |  |  |
| `draft_id` | string (uuid) \| null | yes |  |  |
| `verdict_status` | string \| null | yes |  |  |
| `confidence` | number \| null | yes |  |  |
| `level` | string \| null | yes |  |  |
| `version` | integer | yes |  |  |
| `opened_by` | string | yes |  |  |

<a id="schema-casekind"></a>

### CaseKind

Values: `"fact_check"`

<a id="schema-caseout"></a>

### CaseOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `short_id` | string | yes |  | Identifier to show and link everywhere (`/v1/cases/{short_id}`). |
| `public_id` | string (uuid) | yes |  | Full id, kept during the transition to short ids (contract: remove). |
| `kind` | [CaseKind](#schema-casekind) | yes |  |  |
| `status` | [CaseStatus](#schema-casestatus) | yes |  |  |
| `x_post_id` | string \| null | yes |  |  |
| `title` | string \| null | yes |  |  |
| `priority` | integer | yes |  |  |
| `assigned_to` | string \| null | yes |  |  |
| `published_url` | string \| null | yes |  |  |
| `discord_thread_id` | string \| null | no |  | Discord forum post showing the case (string, like every Discord id). |
| `request_count` | integer | no | default `0` | Distinct people who asked for this fact-check (queue criterion). |
| `risk` | string | no | default `"none"` |  |
| `investigator_id` | string \| null | no |  | Account instructing the case. |
| `draft_id` | string (uuid) \| null | no |  | Latest fact-check draft of the case: only on `GET /v1/cases/{id}`. |
| `version` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `updated_at` | string (date-time) | yes |  |  |

<a id="schema-casepageout"></a>

### CasePageOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `items` | list[[CaseSummaryOut](#schema-casesummaryout)] | yes |  |  |
| `page` | integer | yes |  |  |
| `per_page` | integer | yes |  |  |
| `total` | integer | yes |  |  |
| `pages` | integer | yes |  |  |

<a id="schema-casepublicout"></a>

### CasePublicOut

Public website view: published cases only, no internal data.

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `short_id` | string | yes |  |  |
| `public_id` | string (uuid) | yes |  |  |
| `kind` | [CaseKind](#schema-casekind) | yes |  |  |
| `x_post_id` | string \| null | yes |  |  |
| `title` | string \| null | yes |  |  |
| `published_url` | string \| null | yes |  |  |
| `updated_at` | string (date-time) | yes |  |  |

<a id="schema-casestatsout"></a>

### CaseStatsOut

Counts of the matching cases (public: published cases, validated verdicts).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `total` | integer | yes |  |  |
| `by_kind` | dict[string, integer] | yes |  |  |
| `by_veracity` | dict[string, integer] | yes |  |  |
| `by_claim_type` | dict[string, integer] | yes |  |  |
| `by_lang` | dict[string, integer] | yes |  |  |
| `by_jurisdiction` | dict[string, integer] | yes |  |  |
| `by_status` | dict[string, integer] \| null | yes |  |  |
| `interval` | string | yes |  |  |
| `timeline` | list[object] | yes |  | `[{period: "YYYY-MM-DD" (start of the period), count}]`, oldest first. |
| `generated_at` | string (date-time) | yes |  |  |

<a id="schema-casestatus"></a>

### CaseStatus

Case statuses (docs/cases.md). The first five are the refonte circuit; the last four are legacy values (expand step), read as their `LEGACY_STATUS` equivalent and never written by new code.

Values: `"requested"` \| `"investigating"` \| `"reviewing"` \| `"published"` \| `"closed"` \| `"received"` \| `"in_review"` \| `"validated"` \| `"rejected"`

<a id="schema-casesummaryout"></a>

### CaseSummaryOut

One case of a search result. Internal fields (`status`, `priority`, `assigned_to`) are `null` for the public, who only sees published cases.

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `short_id` | string | yes |  |  |
| `public_id` | string (uuid) | yes |  |  |
| `kind` | [CaseKind](#schema-casekind) | yes |  |  |
| `title` | string \| null | yes |  |  |
| `platform` | string \| null | yes |  |  |
| `x_post_id` | string \| null | yes |  |  |
| `external_id` | string \| null | yes |  |  |
| `url` | string \| null | yes |  |  |
| `published_url` | string \| null | yes |  |  |
| `published_at` | string (date-time) \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `updated_at` | string (date-time) | yes |  |  |
| `claim_type` | string \| null | yes |  |  |
| `claim_lang` | string \| null | yes |  |  |
| `jurisdictions` | list[string] | yes |  |  |
| `veracity` | string \| null | yes |  |  |
| `context_need` | string \| null | yes |  |  |
| `verdict_state` | string \| null | yes |  | `current`, `expired` or `superseded` (team: also `draft`, `rejected`). |
| `under_investigation` | boolean | no | default `False` | Banner « En instruction, pas un verdict » (requested, investigating, reviewing). |
| `status` | [CaseStatus](#schema-casestatus) \| null | no |  |  |
| `priority` | integer \| null | no |  |  |
| `assigned_to` | string \| null | no |  |  |

<a id="schema-casetimelineout"></a>

### CaseTimelineOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `status` | [CaseStatus](#schema-casestatus) | yes |  |  |
| `at` | string (date-time) | yes |  |  |
| `from_status` | [CaseStatus](#schema-casestatus) \| null | no |  |  |
| `actor` | string \| null | no |  |  |
| `reason` | string \| null | no |  |  |

<a id="schema-caseverdictout"></a>

### CaseVerdictOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string (uuid) | yes |  |  |
| `veracity` | string | yes |  |  |
| `context_need` | string | yes |  |  |
| `context_types` | list[string] | yes |  |  |
| `validated_at` | string (date-time) \| null | yes |  |  |
| `expires_at` | string (date-time) \| null | yes |  |  |
| `state` | string \| null | yes |  |  |

<a id="schema-categoryout"></a>

### CategoryOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `category` | [BadgeCategory](#schema-badgecategory) | yes |  |  |
| `color` | string | yes |  | Light theme. |
| `color_dark` | string | yes |  | Dark and dim themes. |
| `rank` | integer | yes |  | 1 = highest priority. |

<a id="schema-ceremonyin"></a>

### CeremonyIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `handle` | string | yes |  |  |
| `credential` | object | yes |  |  |

<a id="schema-ceremonyout"></a>

### CeremonyOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `handle` | string | yes |  |  |
| `options` | object | yes |  |  |

<a id="schema-claimtype"></a>

### ClaimType

Values: `"statistic"` \| `"historical_fact"` \| `"quote"` \| `"legal_text"` \| `"ongoing_situation"` \| `"procedure"` \| `"record"` \| `"conduct"` \| `"accusation"` \| `"prediction"` \| `"opinion"` \| `"causal"` \| `"other"`

<a id="schema-closurein"></a>

### ClosureIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `closed` | boolean | yes |  |  |
| `until` | string (date-time) \| null | no |  | End of the closure (at most a year); `null`: until reopened. |
| `reason` | string \| null | no | max. length 2000 |  |

<a id="schema-closureout"></a>

### ClosureOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `closed` | boolean | yes |  |  |
| `until` | string (date-time) \| null | yes |  |  |
| `reason` | string \| null | yes |  |  |

<a id="schema-codein"></a>

### CodeIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `code` | string | yes | min. length 6, max. length 20 |  |

<a id="schema-commandin"></a>

### CommandIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `kind` | `"sql"` \| `"python"` | yes |  |  |
| `mode` | `"read"` \| `"write"` | no | default `"read"` |  |
| `body` | string | yes | min. length 1, max. length 20000 |  |

<a id="schema-commandout"></a>

### CommandOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `account_id` | string | yes |  |  |
| `kind` | string | yes |  |  |
| `mode` | string | yes |  |  |
| `body` | string | yes |  |  |
| `status` | string | yes |  |  |
| `stage` | string | yes |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `signers` | list[string] | yes |  |  |
| `preview` | object \| null | yes |  |  |
| `result` | object \| null | yes |  |  |
| `error` | string \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-confirmation"></a>

### Confirmation

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `handle` | string | yes |  |  |
| `credential` | object | yes |  |  |

<a id="schema-confirmationin"></a>

### ConfirmationIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `action` | `"users:ban"` \| `"accounts:delete"` | yes |  |  |
| `target` | string | yes | min. length 1, max. length 64 |  |

<a id="schema-contextneed"></a>

### ContextNeed

Values: `"none"` \| `"useful"` \| `"necessary"`

<a id="schema-contexttype"></a>

### ContextType

The 15 context types of docs/factcheck/contexte.md.

Values: `"outdated"` \| `"recycled_media"` \| `"manipulated_media"` \| `"cherry_picking"` \| `"missing_baseline"` \| `"quote_integrity"` \| `"misrepresented_source"` \| `"causation"` \| `"definition"` \| `"scope"` \| `"procedure"` \| `"scientific_uncertainty"` \| `"satire"` \| `"missing_event_context"` \| `"developing"`

<a id="schema-correctionin"></a>

### CorrectionIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `veracity` | `"true"` \| `"misleading"` \| `"false"` \| `"unverifiable"` | yes |  | Exact (true), Misleading, False or Unverifiable. |
| `context_need` | `"none"` \| `"useful"` \| `"necessary"` | yes |  | Context level. Allowed by verdict: true → none or useful; misleading → necessary; false → any; unverifiable → useful or necessary. |
| `context_types` | list[`"outdated"` \| `"recycled_media"` \| `"manipulated_media"` \| `"cherry_picking"` \| `"missing_baseline"` \| `"quote_integrity"` \| `"misrepresented_source"` \| `"causation"` \| `"definition"` \| `"scope"` \| `"procedure"` \| `"scientific_uncertainty"` \| `"satire"` \| `"missing_event_context"` \| `"developing"`] | no | max. items 12 | Mechanisms, required unless context_need is none: outdated: Old figure or information presented as current; recycled_media: Authentic media reused for another, later event; manipulated_media: Edited, cut or generated media; cherry_picking: Period, sample or comparison point chosen to fit; missing_baseline: Absolute number without its denominator or rate; quote_integrity: Truncated, misattributed or invented quote; misrepresented_source: The cited source does not say that; causation: Correlation presented as causation; definition: Ambiguous or shifting definition (unemployment, immigrant...); scope: Figure of another territory or population applied here; procedure: Procedure under way presented as completed; scientific_uncertainty: Isolated study or preprint shown as consensus; satire: Satirical origin taken literally; missing_event_context: Exact fact without its circumstances; developing: Situation under way, facts not established. |
| `note` | string | yes | max. length 4000 | The public note, 280 characters at most. |
| `note_lang` | string | yes | min. length 2, max. length 2 |  |
| `links` | list[string] | no | max. items 10 |  |
| `fact_sheet` | string \| null | no | max. length 20000 |  |
| `would_change` | string | yes | max. length 4000 | What would change this verdict (10 characters at least). |
| `certainty` | `"established"` \| `"very_likely"` \| `"likely"` \| `"uncertain"` | yes |  | Fixed uncertainty vocabulary: established: Primary source or converging independent sources, no serious doubt; very_likely: Strong evidence, a minor gap remains (e.g. no primary source); likely: The evidence leans one way but is incomplete; uncertain: The evidence does not settle the question. |
| `orientation` | dict[string, boolean] | no |  | The six orientation tests, all true before submission: scope: Scope: does the note answer the claim, and only the claim? Remove what goes beyond it: a true but off-topic fact is an editorial choice. reverse_half_truth: Reverse half-truth: does OUR note omit a fact that would change the meaning of what it says? Apply to the note the test applied to the post. sensitivity: Sensitivity: would another reasonable choice (period, indicator, comparison point, source) change the conclusion? Say so in the note, or be more cautious. framing: Framing: does the note define the problem, assign a cause, pass a moral judgement or recommend something beyond what the evidence establishes? mirror: Mirror: with the same facts and the actors swapped (other party, country, camp), would we write the same verdict, with the same tone and detail? best_objection: Best objection: what is the strongest objection an informed person disagreeing with the note could make? Is it based on an exact, relevant fact missing from the note? Integrate it, or write in the case why it changes nothing. |
| `orientation_notes` | dict[string, string] | no |  | Short written answer to each orientation test (1000 characters at most each); check_verdict_readiness warns on a checked test without one. |
| `kind` | `"clarification"` \| `"substantive"` \| `"verdict_change"` | yes |  |  |
| `reason` | string | yes | max. length 4000 |  |

<a id="schema-correctionout"></a>

### CorrectionOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string (uuid) | yes |  |  |
| `case` | string | yes |  |  |
| `version` | integer | yes |  |  |
| `kind` | string | yes |  |  |
| `reason` | string | yes |  |  |
| `previous_veracity` | string | yes |  |  |
| `veracity` | string | yes |  |  |
| `date` | string (date-time) \| null | yes |  |  |

<a id="schema-credentialout"></a>

### CredentialOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `name` | string \| null | yes |  |  |
| `passkey` | boolean | yes |  |  |
| `ops_trusted` | boolean | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `last_used_at` | string (date-time) \| null | yes |  |  |

<a id="schema-currentsessionout"></a>

### CurrentSessionOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `account_id` | string | yes |  |  |
| `session_id` | string | yes |  |  |
| `channel` | string \| null | yes |  |  |
| `secure` | boolean | yes |  |  |
| `secure_factor` | string \| null | yes |  |  |
| `critical_dormant` | list[string] | yes |  | Critical permissions held but needing a secure session. |

<a id="schema-cursorin"></a>

### CursorIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `cursor` | string | yes | max. length 64 |  |

<a id="schema-cursorout"></a>

### CursorOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `cursor` | string \| null | yes |  |  |
| `updated_at` | string (date-time) \| null | yes |  |  |

<a id="schema-deactivatein"></a>

### DeactivateIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `version` | integer | yes | ≥ 1.0 |  |
| `reason` | string | yes | max. length 2000 |  |

<a id="schema-discordthreadin"></a>

### DiscordThreadIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `thread_id` | string | yes | pattern `^[0-9]{1,20}$` | Discord thread id |

<a id="schema-draftbandout"></a>

### DraftBandOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `band` | string | yes |  |  |
| `side` | string | yes |  |  |
| `label` | string | yes |  |  |

<a id="schema-draftcaseout"></a>

### DraftCaseOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `short_id` | string \| null | no |  |  |
| `status` | string | yes |  |  |
| `discord_thread_id` | string \| null | no |  |  |

<a id="schema-draftcitationout"></a>

### DraftCitationOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `label` | string \| null | yes |  |  |
| `quote` | string | yes |  |  |
| `valid` | boolean | yes |  |  |
| `lang` | string \| null | yes |  |  |
| `translation_fr` | string \| null | yes |  |  |
| `source` | [DraftSourceOut](#schema-draftsourceout) \| null | yes |  |  |

<a id="schema-draftclaimout"></a>

### DraftClaimOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `text_original` | string \| null | no |  |  |
| `lang` | string \| null | no |  |  |
| `text_fr` | string \| null | no |  |  |

<a id="schema-draftcontentout"></a>

### DraftContentOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `external_id` | string | yes |  |  |
| `url` | string \| null | yes |  |  |
| `lang` | string | yes |  |  |

<a id="schema-draftfactout"></a>

### DraftFactOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `indicator` | string | yes |  |  |
| `label` | string | yes |  |  |
| `value` | string \| null | yes |  |  |
| `unit` | string | yes |  |  |
| `period_start` | string | yes |  |  |
| `period_end` | string | yes |  |  |
| `territory` | string | yes |  |  |
| `status` | string | yes |  |  |

<a id="schema-draftgroupout"></a>

### DraftGroupOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `level` | string | yes |  |  |
| `members` | integer | yes |  |  |

<a id="schema-draftnoteout"></a>

### DraftNoteOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `text` | string | yes |  |  |
| `fact_sheet` | string \| null | yes |  |  |
| `origin` | string | yes |  |  |

<a id="schema-draftout"></a>

### DraftOut

A fact-check draft as shown to reviewers (`draft_id` = public verdict id).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `draft_id` | string | yes |  |  |
| `seq` | integer | yes |  |  |
| `version` | integer | yes |  |  |
| `status` | string | yes |  |  |
| `level` | string | yes |  |  |
| `depth` | string \| null | yes |  |  |
| `veracity` | string | yes |  |  |
| `context_need` | string | yes |  |  |
| `context_types` | list[string] | yes |  |  |
| `confidence` | number \| null | yes |  |  |
| `confidence_band` | string \| null | yes |  |  |
| `claim` | [DraftClaimOut](#schema-draftclaimout) | yes |  |  |
| `content` | [DraftContentOut](#schema-draftcontentout) \| null | yes |  |  |
| `case` | [DraftCaseOut](#schema-draftcaseout) \| null | yes |  |  |
| `notes` | dict[string, [DraftNoteOut](#schema-draftnoteout)] | yes |  |  |
| `links` | list[string] | yes |  |  |
| `rationale` | list[[DraftRationaleOut](#schema-draftrationaleout)] | yes |  |  |
| `not_in_sources` | list[string] | yes |  |  |
| `review_points` | list[string] | yes |  |  |
| `objection` | object \| null | yes |  |  |
| `critic` | object \| null | yes |  |  |
| `checks` | object | yes |  |  |
| `flags` | object | yes |  |  |
| `sources` | list[[DraftSourceOut](#schema-draftsourceout)] | yes |  |  |
| `drafted_at` | string (date-time) \| null | yes |  |  |
| `notified_at` | string (date-time) \| null | yes |  |  |
| `group` | [DraftGroupOut](#schema-draftgroupout) \| null | no |  |  |
| `other_posts` | list[[DraftPostOut](#schema-draftpostout)] | no |  |  |
| `platforms` | list[string] | no |  |  |
| `reusable_verdict` | [DraftReusableOut](#schema-draftreusableout) \| null | no |  |  |
| `reference_fact` | [DraftFactOut](#schema-draftfactout) \| null | no |  |  |
| `band` | [DraftBandOut](#schema-draftbandout) \| null | no |  |  |
| `outdated` | boolean | no | default `False` |  |
| `external_factchecks` | list[dict[string, string]] | no |  |  |

<a id="schema-draftpostout"></a>

### DraftPostOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `external_id` | string | yes |  |  |
| `url` | string \| null | yes |  |  |
| `posted_at` | string \| null | yes |  |  |

<a id="schema-draftrationaleout"></a>

### DraftRationaleOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `assertion` | string | yes |  |  |
| `citations` | list[[DraftCitationOut](#schema-draftcitationout)] | yes |  |  |

<a id="schema-draftreusableout"></a>

### DraftReusableOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `veracity` | string | yes |  |  |
| `group_id` | string | yes |  |  |

<a id="schema-draftsourceout"></a>

### DraftSourceOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `url` | string | yes |  |  |
| `publisher` | string \| null | yes |  |  |
| `title` | string \| null | yes |  |  |
| `tier` | string | yes |  |  |

<a id="schema-electionin"></a>

### ElectionIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `kind` | string | yes | max. length 16 |  |
| `name` | string | yes | max. length 500 |  |
| `first_round` | string (date) | yes |  |  |
| `second_round` | string (date) \| null | no |  |  |
| `source_url` | string \| null | no | max. length 2000 |  |
| `notes` | string \| null | no | max. length 500 |  |
| `version` | integer \| null | no | ≥ 1.0 |  |

<a id="schema-electionout"></a>

### ElectionOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `country` | string | yes |  |  |
| `kind` | string | yes |  |  |
| `name` | string | yes |  |  |
| `first_round` | string (date) | yes |  |  |
| `second_round` | string (date) \| null | yes |  |  |
| `source_url` | string \| null | yes |  |  |
| `notes` | string \| null | yes |  |  |
| `version` | integer | yes |  |  |
| `updated_by` | string \| null | yes |  |  |

<a id="schema-emailin"></a>

### EmailIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `email` | string | yes | min. length 3, max. length 254 |  |
| `return_to` | string \| null | no |  |  |

<a id="schema-entryin"></a>

### EntryIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `domain` | string | yes | max. length 300 |  |
| `publisher` | string | yes | max. length 500 |  |
| `tier` | string | yes | max. length 16 |  |
| `kind` | string | yes | max. length 32 |  |
| `country` | string \| null | no | max. length 8 |  |
| `reason` | string | yes | max. length 2000 |  |
| `aliases` | list[string] | no | max. items 50 |  |
| `qid` | string \| null | no | max. length 32 |  |
| `controlled_by` | string \| null | no | max. length 500 |  |
| `controlled_by_qid` | string \| null | no | max. length 32 |  |
| `controlled_by_aliases` | list[string] | no | max. items 50 |  |
| `statutory_independence` | boolean | no | default `False` |  |
| `independence_basis` | string \| null | no | max. length 32 |  |

<a id="schema-entryout"></a>

### EntryOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `domain` | string | yes |  |  |
| `publisher` | string | yes |  |  |
| `tier` | string | yes |  |  |
| `kind` | string | yes |  |  |
| `country` | string \| null | yes |  |  |
| `reason` | string \| null | yes |  |  |
| `origin` | string | yes |  |  |
| `version` | integer | yes |  |  |
| `aliases` | list[string] | yes |  |  |
| `qid` | string \| null | yes |  |  |
| `controlled_by` | string \| null | yes |  |  |
| `controlled_by_qid` | string \| null | yes |  |  |
| `controlled_by_aliases` | list[string] | yes |  |  |
| `control_origin` | string \| null | yes |  |  |
| `statutory_independence` | boolean | yes |  |  |
| `independence_basis` | string \| null | yes |  |  |
| `active` | boolean | yes |  |  |
| `updated_by` | string \| null | yes |  |  |
| `updated_at` | string \| null | yes |  |  |
| `reviewed_at` | string \| null | yes |  |  |

<a id="schema-entrypatch"></a>

### EntryPatch

Only the fields present in the body change (`null` clears where allowed).

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `version` | integer | yes | ≥ 1.0 |  |
| `reason` | string | yes | max. length 2000 |  |
| `publisher` | string \| null | no | max. length 500 |  |
| `tier` | string \| null | no | max. length 16 |  |
| `kind` | string \| null | no | max. length 32 |  |
| `country` | string \| null | no | max. length 8 |  |
| `aliases` | list[string] \| null | no | max. items 50 |  |
| `qid` | string \| null | no | max. length 32 |  |
| `controlled_by` | string \| null | no | max. length 500 |  |
| `controlled_by_qid` | string \| null | no | max. length 32 |  |
| `controlled_by_aliases` | list[string] \| null | no | max. items 50 |  |
| `statutory_independence` | boolean \| null | no |  |  |
| `independence_basis` | string \| null | no | max. length 32 |  |

<a id="schema-errorcodeout"></a>

### ErrorCodeOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `code` | string | yes |  |  |
| `title` | string | yes |  |  |
| `http_status` | integer | yes |  |  |
| `severity` | string | yes |  |  |
| `store` | boolean | yes |  |  |
| `retryable` | boolean | yes |  |  |
| `hint` | string | yes |  |  |

<a id="schema-errorreportdetail"></a>

### ErrorReportDetail

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `fingerprint` | string | yes |  |  |
| `code` | string | yes |  |  |
| `severity` | string | yes |  |  |
| `title` | string | yes |  |  |
| `process` | string | yes |  |  |
| `location` | string \| null | yes |  |  |
| `exception_type` | string \| null | yes |  |  |
| `last_message` | string \| null | yes |  |  |
| `last_context` | object | yes |  |  |
| `occurrences` | integer | yes |  |  |
| `first_seen` | string (date-time) | yes |  |  |
| `last_seen` | string (date-time) | yes |  |  |
| `resolved_at` | string (date-time) \| null | yes |  |  |
| `resolved_by` | string \| null | yes |  |  |
| `resolution_note` | string \| null | yes |  |  |
| `last_traceback` | string \| null | yes |  |  |
| `hint` | string | no | default `""` | Catalog hint of the code (empty when the code has none or is unknown). |
| `retryable` | boolean | no | default `False` |  |

<a id="schema-errorreportout"></a>

### ErrorReportOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `fingerprint` | string | yes |  |  |
| `code` | string | yes |  |  |
| `severity` | string | yes |  |  |
| `title` | string | yes |  |  |
| `process` | string | yes |  |  |
| `location` | string \| null | yes |  |  |
| `exception_type` | string \| null | yes |  |  |
| `last_message` | string \| null | yes |  |  |
| `last_context` | object | yes |  |  |
| `occurrences` | integer | yes |  |  |
| `first_seen` | string (date-time) | yes |  |  |
| `last_seen` | string (date-time) | yes |  |  |
| `resolved_at` | string (date-time) \| null | yes |  |  |
| `resolved_by` | string \| null | yes |  |  |
| `resolution_note` | string \| null | yes |  |  |

<a id="schema-evidenceeditin"></a>

### EvidenceEditIn

Fields to change; omitted fields are kept.

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `side` | string \| null | no | max. length 20 | refutes \| supports |
| `summary` | string \| null | no | max. length 4000 |  |
| `source_rank` | string \| null | no | max. length 20 | primary \| official \| press \| other |
| `url` | string \| null | no | max. length 2000 |  |
| `quote` | string \| null | no | max. length 4000 |  |
| `origin` | string \| null | no | max. length 200 |  |
| `competent` | boolean \| null | no |  |  |
| `stakeholder` | boolean \| null | no |  |  |
| `discriminating` | boolean \| null | no |  |  |
| `source_date` | string (date) \| null | no |  |  |
| `conflict_of_interest` | string \| null | no | max. length 4000 |  |

<a id="schema-evidencein"></a>

### EvidenceIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `side` | string | yes | max. length 20 | refutes \| supports |
| `summary` | string | yes | max. length 4000 |  |
| `source_rank` | string | yes | max. length 20 | primary \| official \| press \| other |
| `url` | string \| null | no | max. length 2000 |  |
| `quote` | string \| null | no | max. length 4000 |  |
| `origin` | string \| null | no | max. length 200 |  |
| `competent` | boolean | no | default `True` |  |
| `stakeholder` | boolean | no | default `False` |  |
| `discriminating` | boolean | no | default `True` |  |
| `source_date` | string (date) \| null | no |  |  |
| `ai_assisted` | boolean | no | default `False` |  |
| `conflict_of_interest` | string \| null | no | max. length 4000 |  |

<a id="schema-evidenceout"></a>

### EvidenceOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string (uuid) | yes |  |  |
| `side` | string | yes |  |  |
| `summary` | string | yes |  |  |
| `url` | string \| null | yes |  |  |
| `quote` | string \| null | yes |  |  |
| `source_rank` | string | yes |  |  |
| `origin` | string | yes |  |  |
| `competent` | boolean | yes |  |  |
| `stakeholder` | boolean | yes |  |  |
| `discriminating` | boolean | yes |  |  |
| `source_date` | string (date) \| null | yes |  |  |
| `ai_assisted` | boolean | yes |  |  |
| `conflict_of_interest` | string \| null | yes |  |  |
| `status` | string | yes |  |  |
| `mine` | boolean | yes |  |  |
| `contributed_by` | string \| null | yes |  | Only for `cases:review` holders. |
| `contributor_account_id` | string \| null | yes |  | Only for `cases:review` holders. |
| `decided_by` | string \| null | yes |  |  |
| `decision_reason` | string \| null | yes |  |  |
| `decided_at` | string (date-time) \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-exportout"></a>

### ExportOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `generated_at` | string | yes |  |  |
| `count` | integer | yes |  |  |
| `digest` | string | yes |  |  |
| `entries` | list[object] | yes |  |  |

<a id="schema-factfromverdictin"></a>

### FactFromVerdictIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `verdict_id` | string (uuid) | yes |  |  |
| `value` | number \| string | yes |  |  |
| `period_start` | string (date) | yes |  |  |
| `period_end` | string (date) | yes |  |  |
| `source_url` | string | yes | max. length 2000 |  |
| `source_name` | string | yes | max. length 300 |  |
| `published_at` | string (date) | yes |  |  |
| `next_publication` | string (date) \| null | no |  |  |
| `indicator` | string \| null | no | max. length 100 |  |
| `label` | string \| null | no | max. length 300 |  |

<a id="schema-factin"></a>

### FactIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `indicator` | string | yes | max. length 100 |  |
| `label` | string | yes | max. length 300 |  |
| `value` | number \| string | yes |  |  |
| `unit` | string | yes | max. length 32 |  |
| `unit_scale` | string \| null | no | max. length 16 |  |
| `period_start` | string (date) | yes |  |  |
| `period_end` | string (date) | yes |  |  |
| `territory` | string | yes | max. length 16 |  |
| `source_url` | string | yes | max. length 2000 |  |
| `source_name` | string | yes | max. length 300 |  |
| `published_at` | string (date) | yes |  |  |
| `next_publication` | string (date) \| null | no |  |  |
| `definition_variant` | string \| null | no | max. length 64 |  |
| `subject_qid` | string \| null | no | max. length 32 |  |
| `aliases` | list[string] | no | max. items 50 |  |
| `previous_fact_id` | string (uuid) \| null | no |  |  |

<a id="schema-factout"></a>

### FactOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `indicator` | string | yes |  |  |
| `label` | string | yes |  |  |
| `definition_variant` | string \| null | yes |  |  |
| `value` | string \| null | yes |  |  |
| `unit` | string | yes |  |  |
| `unit_scale` | string \| null | yes |  |  |
| `period_start` | string | yes |  |  |
| `period_end` | string | yes |  |  |
| `territory` | string | yes |  |  |
| `source_url` | string | yes |  |  |
| `source_name` | string | yes |  |  |
| `published_at` | string | yes |  |  |
| `next_publication` | string \| null | yes |  |  |
| `status` | string | yes |  |  |
| `origin` | string | yes |  |  |
| `created_by` | string | yes |  |  |
| `validated_by` | string \| null | yes |  |  |
| `validated_at` | string \| null | yes |  |  |

<a id="schema-factcheckinprogressout"></a>

### FactcheckInProgressOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `requests` | list[[PendingRequestOut](#schema-pendingrequestout)] | yes |  |  |
| `investigations` | list[[RunningInvestigationOut](#schema-runninginvestigationout)] | yes |  |  |

<a id="schema-factcheckrequestin"></a>

### FactcheckRequestIn

Give a content URL, or a platform and an external id.

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string \| null | no | max. length 32 |  |
| `external_id` | string \| null | no | max. length 256 |  |
| `url` | string \| null | no | max. length 2048 |  |

<a id="schema-factcheckrequestout"></a>

### FactcheckRequestOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `external_id` | string | yes |  |  |
| `accepted` | boolean | yes |  |  |
| `duplicate` | boolean | yes |  |  |

<a id="schema-factcheckstatusout"></a>

### FactcheckStatusOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `status` | `"unverified"` \| `"in_progress"` \| `"verified"` | yes |  |  |
| `case` | string \| null | yes |  |  |
| `veracity` | string \| null | yes |  |  |

<a id="schema-factorsout"></a>

### FactorsOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `credentials` | list[[CredentialOut](#schema-credentialout)] | yes |  |  |
| `totp` | boolean | yes |  |  |
| `recovery_codes_left` | integer | yes |  |  |

<a id="schema-filtersout"></a>

### FiltersOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `version` | string \| null | yes |  |  |
| `filters` | object | yes |  |  |

<a id="schema-framingin"></a>

### FramingIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `neutral_claim` | string | yes | max. length 4000 |  |
| `true_if` | string | yes | max. length 4000 |  |
| `false_if` | string | yes | max. length 4000 |  |
| `intuition` | string | yes | max. length 4000 |  |
| `hypotheses` | list[string] | no | max. items 12 |  |
| `reason` | string \| null | no | max. length 2000 | Mandatory once research started (the change is traced). |

<a id="schema-framingout"></a>

### FramingOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `neutral_claim` | string | yes |  |  |
| `true_if` | string | yes |  |  |
| `false_if` | string | yes |  |  |
| `intuition` | string | yes |  |  |
| `hypotheses` | list[string] | yes |  |  |
| `framed_by` | string | yes |  |  |
| `research_started_at` | string (date-time) \| null | yes |  |  |
| `revisions` | integer | yes |  |  |
| `updated_at` | string (date-time) | yes |  |  |

<a id="schema-freeusageout"></a>

### FreeUsageOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `provider` | string | yes |  |  |
| `free_group` | string | yes |  |  |
| `used_tokens` | integer | yes |  |  |
| `allowance_tokens` | integer | yes |  |  |

<a id="schema-groupout"></a>

### GroupOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `level` | string | yes |  |  |
| `state` | string | yes |  |  |
| `reach` | integer | yes |  |  |
| `merged_into` | string \| null | yes |  |  |
| `reference_fact` | object \| null | yes |  |  |
| `band` | string \| null | yes |  |  |
| `band_side` | string \| null | yes |  |  |
| `active_verdict` | object \| null | yes |  | id, status, veracity, expires_at, reuse_rule, reused_from (verdict ids). |
| `members` | list[[MemberOut](#schema-memberout)] | yes |  |  |
| `journal` | list[object] | yes |  | Newest first, at most 50 rows. |

<a id="schema-hintsin"></a>

### HintsIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `ids` | list[string] | yes | min. items 1, max. items 50 |  |

<a id="schema-hintsout"></a>

### HintsOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `queued` | integer | yes |  |  |

<a id="schema-importin"></a>

### ImportIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `scopes` | list[string] \| null | no | max. items 50 | Country QIDs or `intl`; default: `TOWER_BADGES_WIKIDATA_SCOPES`. |

<a id="schema-ingestout"></a>

### IngestOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `accepted` | integer | yes |  |  |
| `new` | integer | yes |  |  |
| `duplicates` | integer | yes |  |  |
| `rejected` | integer | yes |  |  |
| `errors` | list[[ItemErrorOut](#schema-itemerrorout)] | yes |  |  |

<a id="schema-instructionout"></a>

### InstructionOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `framing` | [FramingOut](#schema-framingout) \| null | yes |  |  |
| `evidence` | list[[EvidenceOut](#schema-evidenceout)] | yes |  |  |
| `notes` | list[[NoteProposalOut](#schema-noteproposalout)] | yes |  |  |

<a id="schema-itemerrorout"></a>

### ItemErrorOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `index` | integer | yes |  |  |
| `code` | string | yes |  |  |

<a id="schema-lookupaffiliation"></a>

### LookupAffiliation

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `org` | [LookupOrg](#schema-lookuporg) | yes |  |  |
| `title` | string \| null | yes |  |  |

<a id="schema-lookupbadge"></a>

### LookupBadge

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `category` | [BadgeCategory](#schema-badgecategory) | yes |  |  |
| `color` | string | yes |  |  |
| `color_dark` | string | yes |  |  |
| `label` | string \| null | yes |  |  |
| `expertise` | string \| null | yes |  | Field of an expert badge (French free text), else None. |

<a id="schema-lookupentry"></a>

### LookupEntry

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `category` | [BadgeCategory](#schema-badgecategory) \| null | yes |  | Check mark to display: the account's own badge only (None: no check mark). |
| `color` | string \| null | yes |  | Light theme colour of the check mark (None: no check mark). |
| `color_dark` | string \| null | yes |  | Dark and dim themes colour of the check mark. |
| `badge` | [LookupBadge](#schema-lookupbadge) \| null | yes |  |  |
| `affiliation` | [LookupAffiliation](#schema-lookupaffiliation) \| null | yes |  | Primary affiliation: its organisation logo goes next to the handle. |
| `affiliations` | list[[LookupAffiliation](#schema-lookupaffiliation)] | yes |  | Active affiliations, primary first (at most 5). |

<a id="schema-lookuporg"></a>

### LookupOrg

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `external_id` | string | yes |  |  |
| `category` | [BadgeCategory](#schema-badgecategory) | yes |  |  |
| `color` | string | yes |  |  |
| `color_dark` | string | yes |  |  |
| `label` | string \| null | yes |  |  |
| `logo_url` | string \| null | yes |  |  |

<a id="schema-lookupout"></a>

### LookupOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `accounts` | dict[string, [LookupEntry](#schema-lookupentry)] | yes |  | Native id → badge. An id absent from the map has no Seat 12A badge. |

<a id="schema-manualnotein"></a>

### ManualNoteIn

A claim, a verdict and a context note written by the team (no model). Give a content URL, or a platform and an external id.

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `url` | string \| null | no | max. length 2048 |  |
| `platform` | string \| null | no | max. length 32 |  |
| `external_id` | string \| null | no | max. length 256 |  |
| `claim_text` | string | yes | max. length 1000 | In French, 300 characters at most. |
| `claim_type` | string | yes | max. length 40 |  |
| `veracity` | string | yes | max. length 40 |  |
| `context_need` | string \| null | no | max. length 40 |  |
| `context_types` | list[string] | no | max. items 15 |  |
| `note_text` | string \| null | no | max. length 4000 |  |
| `note_lang` | string | no | max. length 8, default `"fr"` |  |
| `links` | list[string] | no | max. items 20 |  |
| `fact_sheet` | string \| null | no | max. length 8000 |  |

<a id="schema-manualnoteout"></a>

### ManualNoteOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `external_id` | string | yes |  |  |
| `status` | `"drafted"` \| `"queued"` | yes |  | `drafted`: the draft is open (`draft_id`); `queued`: the post is read first. |
| `draft_id` | string \| null | yes |  |  |
| `duplicate` | boolean | yes |  |  |

<a id="schema-meout"></a>

### MeOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `display_name` | string \| null | yes |  |  |
| `status` | string | yes |  |  |
| `discord_id` | string \| null | yes |  |  |
| `is_owner` | boolean | yes |  |  |
| `rank` | integer | yes |  |  |
| `roles` | list[[RoleOut](#schema-roleout)] | yes |  |  |
| `allowed` | list[string] | yes |  | Personal permissions in the `allow` state. |
| `denied` | list[string] | yes |  | Personal permissions in the `deny` state (win over every role). |
| `effective_permissions` | list[string] | yes |  |  |
| `restricted_until` | string (date-time) \| null | yes |  | End of a temporary restriction (`null`: until lifted). |
| `created_at` | string (date-time) | yes |  |  |
| `actor_permissions` | list[string] | yes |  | Permissions through this client (already ∩ the service token's scopes). |

<a id="schema-memberout"></a>

### MemberOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `claim_id` | string | yes |  |  |
| `text_original` | string | yes |  |  |
| `lang` | string | yes |  |  |
| `text_fr` | string | yes |  |  |
| `representative` | boolean | yes |  |  |
| `signature` | object | yes |  |  |
| `contents` | list[object] | yes |  |  |
| `added_at` | string \| null | yes |  |  |
| `removed_at` | string \| null | yes |  |  |
| `removed_reason` | string \| null | yes |  |  |

<a id="schema-mergein"></a>

### MergeIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `source_group_id` | string (uuid) | yes |  |  |
| `reason` | string | yes | max. length 1000 |  |

<a id="schema-messageout"></a>

### MessageOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `parent_id` | string \| null | yes |  |  |
| `body` | string \| null | yes |  | Markdown; `null` when hidden (moderators still read it). |
| `lang` | string | yes |  |  |
| `ai_assisted` | boolean | yes |  |  |
| `author_id` | string \| null | yes |  |  |
| `author_name` | string \| null | yes |  |  |
| `mentions` | list[string] | yes |  | Account ids mentioned with `<@id>`. |
| `case_mentions` | list[string] | yes |  | Case short ids mentioned with `<#short_id>`. |
| `status` | string | yes |  |  |
| `moderation_reason` | string \| null | yes |  |  |
| `reactions` | list[[ReactionOut](#schema-reactionout)] | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-messagestateout"></a>

### MessageStateOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `status` | string | yes |  |  |
| `moderation_reason` | string \| null | yes |  |  |

<a id="schema-methodout"></a>

### MethodOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `kind` | string | yes |  |  |
| `id` | string | yes |  |  |
| `label` | string \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-myquotas"></a>

### MyQuotas

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `items` | list[[QuotaUsageOut](#schema-quotausageout)] | yes |  |  |

<a id="schema-noteeditin"></a>

### NoteEditIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `text` | string \| null | no | max. length 4000 |  |
| `links` | list[string] \| null | no | max. items 10 |  |

<a id="schema-notein"></a>

### NoteIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `text` | string | yes | max. length 4000 |  |
| `lang` | string | yes | max. length 8 |  |
| `links` | list[string] | no | max. items 10 |  |
| `ai_assisted` | boolean | no | default `False` |  |
| `conflict_of_interest` | string \| null | no | max. length 4000 |  |

<a id="schema-noteproposalout"></a>

### NoteProposalOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string (uuid) | yes |  |  |
| `text` | string | yes |  |  |
| `lang` | string | yes |  |  |
| `links` | list[string] | yes |  |  |
| `ai_assisted` | boolean | yes |  |  |
| `conflict_of_interest` | string \| null | yes |  |  |
| `status` | string | yes |  |  |
| `mine` | boolean | yes |  |  |
| `contributed_by` | string \| null | yes |  | Only for `cases:review` holders. |
| `contributor_account_id` | string \| null | yes |  | Only for `cases:review` holders. |
| `decided_by` | string \| null | yes |  |  |
| `decision_reason` | string \| null | yes |  |  |
| `decided_at` | string (date-time) \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-orgaffiliationin"></a>

### OrgAffiliationIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `member` | [AccountIn](#schema-accountin) | yes |  |  |
| `title` | string \| null | no | max. length 120 |  |

<a id="schema-orgkeyin"></a>

### OrgKeyIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `label` | string \| null | no | max. length 120 |  |

<a id="schema-pendingrequestout"></a>

### PendingRequestOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `step` | `"reading"` \| `"extracting"` | yes |  |  |
| `status` | `"queued"` \| `"running"` \| `"failed"` | yes |  |  |
| `run_at` | string (date-time) | yes |  |  |
| `level` | string \| null | yes |  |  |
| `platform` | string \| null | yes |  |  |
| `external_id` | string \| null | yes |  |  |
| `url` | string \| null | yes |  |  |
| `requested_by` | string | yes |  |  |
| `attempts` | integer | yes |  |  |
| `last_error` | string \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-permissionschange"></a>

### PermissionsChange

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `changes` | dict[string, `"allow"` \| `"deny"` \| null] | yes |  | Permission -> `allow`, `deny` or `null` (back to inherited). |

<a id="schema-platform"></a>

### Platform

Values: `"x"` \| `"bluesky"` \| `"threads"` \| `"mastodon"` \| `"youtube"` \| `"tiktok"` \| `"telegram"` \| `"web"`

<a id="schema-portalin"></a>

### PortalIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `name` | string | yes | max. length 500 |  |
| `url` | string | yes | max. length 2000 |  |
| `access` | string | yes | max. length 16 |  |
| `eli` | boolean | no | default `False` |  |
| `adapter` | string \| null | no | max. length 64 |  |
| `notes` | string \| null | no | max. length 500 |  |
| `active` | boolean | no | default `True` |  |
| `version` | integer \| null | no | ≥ 1.0 |  |

<a id="schema-portalout"></a>

### PortalOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `country` | string | yes |  |  |
| `name` | string | yes |  |  |
| `url` | string | yes |  |  |
| `domain` | string | yes |  |  |
| `eli` | boolean | yes |  |  |
| `access` | string | yes |  |  |
| `adapter` | string \| null | yes |  |  |
| `notes` | string \| null | yes |  |  |
| `active` | boolean | yes |  |  |
| `version` | integer | yes |  |  |
| `updated_by` | string \| null | yes |  |  |

<a id="schema-postin"></a>

### PostIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `body` | string | yes | max. length 8000 |  |
| `lang` | string | yes | max. length 8 |  |
| `parent_id` | string \| null | no | max. length 36 |  |
| `ai_assisted` | boolean | no | default `False` |  |

<a id="schema-postedout"></a>

### PostedOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `parent_id` | string \| null | yes |  |  |
| `mentions` | list[string] | yes |  |  |
| `case_mentions` | list[string] | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |

<a id="schema-presenceout"></a>

### PresenceOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `deadline` | string (date-time) | yes |  |  |

<a id="schema-proposaldecisionin"></a>

### ProposalDecisionIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `accept` | boolean | yes |  |  |
| `reason` | string | yes | max. length 2000 |  |

<a id="schema-proposalin"></a>

### ProposalIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `domain` | string | yes | max. length 300 |  |
| `publisher` | string | yes | max. length 500 |  |
| `tier` | string | yes | max. length 16 |  |
| `kind` | string | yes | max. length 32 |  |
| `country` | string \| null | no | max. length 8 |  |
| `reason` | string | yes | max. length 2000 | Editorial process, corrections policy, ownership: never the political orientation. |
| `evidence_url` | string \| null | no | max. length 2000 | Page that supports the rating (about page, charter, corrections policy). |

<a id="schema-proposalout"></a>

### ProposalOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `domain` | string | yes |  |  |
| `publisher` | string | yes |  |  |
| `tier` | string | yes |  |  |
| `kind` | string | yes |  |  |
| `country` | string \| null | yes |  |  |
| `reason` | string | yes |  |  |
| `evidence_url` | string \| null | yes |  |  |
| `status` | string | yes |  |  |
| `ai_assisted` | boolean | yes |  | Prepared with an AI assistant (MCP). |
| `proposed_by` | string | yes |  |  |
| `decided_by` | string \| null | yes |  |  |
| `decision_reason` | string \| null | yes |  |  |
| `decided_at` | string \| null | yes |  |  |
| `created_at` | string \| null | yes |  |  |

<a id="schema-providersout"></a>

### ProvidersOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `methods` | list[string] | yes |  |  |

<a id="schema-publicclaimout"></a>

### PublicClaimOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `text` | string | yes |  |  |
| `lang` | string | yes |  |  |
| `veracity` | string | yes |  |  |
| `context_need` | string | yes |  |  |
| `context_types` | list[string] | yes |  |  |
| `validated_at` | string (date-time) \| null | yes |  |  |
| `note` | [PublicNoteOut](#schema-publicnoteout) \| null | yes |  |  |
| `inherited` | [PublicInheritedOut](#schema-publicinheritedout) \| null | no |  |  |

<a id="schema-publicinheritedout"></a>

### PublicInheritedOut

The verdict covers this post through another one (identical signature or band).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `rule` | string | yes |  |  |
| `origin_verdict_id` | string | yes |  |  |
| `origin_url` | string \| null | yes |  |  |

<a id="schema-publicnoteout"></a>

### PublicNoteOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `lang` | string | yes |  |  |
| `text` | string | yes |  |  |
| `fact_sheet` | string \| null | yes |  |  |
| `machine_translated` | boolean | yes |  |  |
| `links` | list[string] | yes |  |  |

<a id="schema-publicrole"></a>

### PublicRole

Closed category of public role (never a political side).

Values: `"head_of_state_or_government"` \| `"minister"` \| `"member_of_parliament"` \| `"elected_official"` \| `"candidate"` \| `"political_party"` \| `"public_institution"` \| `"media_outlet"` \| `"journalist"` \| `"public_figure"` \| `"other"`

<a id="schema-publicverdictout"></a>

### PublicVerdictOut

Validated verdicts of a content, for the website and the extension.

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `external_id` | string | yes |  |  |
| `url` | string \| null | yes |  |  |
| `lang` | string | yes |  |  |
| `claims` | list[[PublicClaimOut](#schema-publicclaimout)] | yes |  |  |

<a id="schema-publishin"></a>

### PublishIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `url` | string | yes | max. length 300 |  |
| `expected_version` | integer \| null | no |  |  |

<a id="schema-queuechangein"></a>

### QueueChangeIn

`queue:manage`: at least one of `adjustment`, `risk`, `reach`.

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `reason` | string | yes | min. length 1, max. length 1000 |  |
| `adjustment` | integer \| null | no | ≥ -100.0, ≤ 100.0 |  |
| `risk` | string \| null | no | max. length 32 |  |
| `reach` | integer \| null | no | ≥ 0.0 |  |

<a id="schema-queueentryout"></a>

### QueueEntryOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `case` | [CaseOut](#schema-caseout) | yes |  |  |
| `score` | [QueueScoreOut](#schema-queuescoreout) | yes |  |  |

<a id="schema-queuescoreout"></a>

### QueueScoreOut

Readable score, blind to the author: every part and the total.

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `requests` | number | yes |  |  |
| `reach` | number | yes |  |  |
| `risk` | number | yes |  |  |
| `age` | number | yes |  |  |
| `adjustment` | number | yes |  |  |
| `total` | number | yes |  |  |

<a id="schema-quotacatalog"></a>

### QuotaCatalog

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `items` | list[[QuotaCatalogItem](#schema-quotacatalogitem)] | yes |  |  |

<a id="schema-quotacatalogitem"></a>

### QuotaCatalogItem

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `quota` | string | yes |  |  |
| `default_limit` | integer | yes |  |  |

<a id="schema-quotausageout"></a>

### QuotaUsageOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `quota` | string | yes |  |  |
| `limit` | integer | yes |  | Effective daily limit of the account (role limit scaled by its trust tier). |
| `used` | integer | yes |  |  |
| `remaining` | integer | yes |  |  |
| `resets_at` | string (date-time) | yes |  | Next UTC midnight. |

<a id="schema-reactionout"></a>

### ReactionOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `emoji` | string | yes |  |  |
| `count` | integer | yes |  |  |
| `mine` | boolean | yes |  | The caller reacted with this emoji. |

<a id="schema-readinesschecklistout"></a>

### ReadinessChecklistOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `framing` | boolean | yes |  | The framing (truth conditions) is written. |
| `evidence_accepted` | integer | yes |  |  |
| `evidence_proposed` | integer | yes |  |  |
| `evidence_sufficient` | boolean \| null | yes |  | For Exact and False: one primary source or two independent sources; `None` for the other verdicts. |
| `verdict_draft` | string \| null | yes |  | `draft`, `submitted` or `None` when no verdict is written. |
| `orientation` | string | yes |  | Orientation tests checked, e.g. `4/6`. |

<a id="schema-readinessout"></a>

### ReadinessOut

Dry run of the submission: nothing is written.

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `case` | string | yes |  |  |
| `status` | string | yes |  |  |
| `role` | string | yes |  | investigator, validator, reviewer, contributor or reader. |
| `ready` | boolean | yes |  | True when nothing blocks the submission. |
| `blocking` | list[object] | yes |  | Every blocking problem at once: `field`, `message` and, for a closed value, `allowed`. |
| `warnings` | list[string] | yes |  | Advice: framing that repeats the claim, chronology gap before the post, accepted evidence pointing the other way. |
| `checklist` | [ReadinessChecklistOut](#schema-readinesschecklistout) | yes |  |  |

<a id="schema-recoveryout"></a>

### RecoveryOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `recovery_codes` | list[string] | yes |  | Shown once: store them offline. |

<a id="schema-registerin"></a>

### RegisterIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `handle` | string | yes |  |  |
| `credential` | object | yes |  |  |
| `name` | string \| null | no | max. length 60 |  |

<a id="schema-registeroptionsin"></a>

### RegisterOptionsIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `passkey` | boolean | no | default `False` | Discoverable credential usable to sign in without a username. |

<a id="schema-reportin"></a>

### ReportIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `account` | [AccountIn](#schema-accountin) | yes |  |  |
| `reason` | [ReportReason](#schema-reportreason) | yes |  |  |
| `comment` | string \| null | no | max. length 2000 |  |

<a id="schema-reportreason"></a>

### ReportReason

Values: `"wrong_category"` \| `"not_eligible"` \| `"impersonation"` \| `"wrong_affiliation"` \| `"other"`

<a id="schema-requestin"></a>

### RequestIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `kind` | `"badge"` \| `"affiliation"` | yes |  |  |
| `account` | [AccountIn](#schema-accountin) | yes |  |  |
| `category` | [BadgeCategory](#schema-badgecategory) \| null | no |  | Required for a badge request. |
| `org` | [AccountIn](#schema-accountin) \| null | no |  | Required for an affiliation request: the badged organisation. |
| `title` | string \| null | no | max. length 120 |  |
| `justification` | string \| null | no | max. length 4000 |  |
| `contact` | string \| null | no | max. length 320 |  |
| `evidence_urls` | list[string] | no | max. items 10 |  |

<a id="schema-resolvedid"></a>

### ResolvedId

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `kind` | `"case"` \| `"group"` \| `"claim"` \| `"draft"` \| `"affiliation"` \| `"badge_request"` \| `"badge_report"` \| `"org_key"` | yes |  |  |
| `id` | string | yes |  |  |

<a id="schema-reviewdecision"></a>

### ReviewDecision

Values: `"accept"` \| `"edit"` \| `"reject"`

<a id="schema-reviewoutcome"></a>

### ReviewOutcome

Effect of a review on the draft.

Values: `"endorsed"` \| `"validated"` \| `"rejected"`

<a id="schema-rolecreate"></a>

### RoleCreate

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `name` | string | yes | min. length 1, max. length 100 |  |
| `permissions` | list[string] | no | max. items 64 |  |
| `public` | boolean | no | default `False` |  |
| `position` | integer \| null | no | ≥ 1.0 |  |

<a id="schema-rolelist"></a>

### RoleList

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `items` | list[[RoleOut](#schema-roleout)] | yes |  |  |

<a id="schema-roleout"></a>

### RoleOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `kind` | string | yes |  | `base` (every signed-in account), `visitors` (not signed in) or `custom`. |
| `position` | integer | yes |  | Higher ranks higher; the base and Visitors roles sit at 0. |
| `public` | boolean | yes |  |  |
| `permissions` | list[string] | yes |  |  |
| `members` | integer | yes |  |  |

<a id="schema-rolequotasin"></a>

### RoleQuotasIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `limits` | dict[string, integer] | no |  | Daily limit per quota name; 0 disables the quota; absent means the default. |

<a id="schema-rolequotasout"></a>

### RoleQuotasOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `role_id` | string | yes |  |  |
| `limits` | dict[string, integer] | yes |  |  |

<a id="schema-roleupdate"></a>

### RoleUpdate

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `name` | string \| null | no | min. length 1, max. length 100 |  |
| `permissions` | list[string] \| null | no | max. items 64 |  |
| `public` | boolean \| null | no |  |  |
| `position` | integer \| null | no | ≥ 1.0 |  |

<a id="schema-roleschange"></a>

### RolesChange

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `add` | list[string] | no | max. items 32 |  |
| `remove` | list[string] | no | max. items 32 |  |

<a id="schema-runninginvestigationout"></a>

### RunningInvestigationOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `group_id` | string | yes |  |  |
| `level` | string | yes |  |  |
| `depth` | string | yes |  |  |
| `stage` | string | yes |  |  |
| `round` | integer | yes |  |  |
| `cost_usd` | number | yes |  |  |
| `claim` | string \| null | yes |  |  |
| `platform` | string \| null | yes |  |  |
| `external_id` | string \| null | yes |  |  |
| `url` | string \| null | yes |  |  |
| `requested_by` | string | yes |  |  |
| `error` | string \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `updated_at` | string (date-time) | yes |  |  |
| `job_status` | string \| null | yes |  |  |
| `job_run_at` | string (date-time) \| null | yes |  |  |
| `job_attempts` | integer | yes |  |  |
| `job_error` | string \| null | yes |  |  |

<a id="schema-scopeout"></a>

### ScopeOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `scope` | string | yes |  |  |
| `spent_usd_micros` | integer | yes |  |  |
| `reserved_usd_micros` | integer | yes |  |  |
| `cap_usd_micros` | integer | yes |  |  |

<a id="schema-searchsort"></a>

### SearchSort

Values: `"newest"` \| `"oldest"` \| `"relevance"`

<a id="schema-secureopenin"></a>

### SecureOpenIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `handle` | string \| null | no |  |  |
| `credential` | object \| null | no |  |  |
| `totp_code` | string \| null | no | max. length 10 |  |
| `recovery_code` | string \| null | no | max. length 40 |  |

<a id="schema-secureoptionsout"></a>

### SecureOptionsOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `handle` | string \| null | yes |  |  |
| `webauthn` | object \| null | yes |  |  |
| `totp` | boolean | yes |  |  |

<a id="schema-secureout"></a>

### SecureOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `session_id` | string | yes |  |  |
| `factor` | string | yes |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `presence_seconds` | integer | yes |  |  |
| `idle_seconds` | integer | yes |  |  |

<a id="schema-seedcontrolout"></a>

### SeedControlOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `enqueued` | boolean | yes |  |  |

<a id="schema-sessionout"></a>

### SessionOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `kind` | string | yes |  |  |
| `method` | string \| null | yes |  |  |
| `factor` | string \| null | yes |  |  |
| `client_id` | string \| null | yes |  |  |
| `user_agent` | string \| null | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `last_seen_at` | string (date-time) | yes |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `current` | boolean | no | default `False` |  |

<a id="schema-signaturein"></a>

### SignatureIn

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `credential` | object | yes |  |  |

<a id="schema-sourcein"></a>

### SourceIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `source_type` | string | yes | max. length 32 |  |
| `key` | string | yes | max. length 100 |  |
| `name` | string | yes | max. length 500 |  |
| `tier` | string | no | max. length 16, default `"primary"` |  |
| `adapter` | string \| null | no | max. length 64 |  |
| `domain` | string \| null | no | max. length 300 |  |
| `notes` | string \| null | no | max. length 500 |  |
| `active` | boolean | no | default `True` |  |
| `version` | integer \| null | no | ≥ 1.0 |  |

<a id="schema-sourceout"></a>

### SourceOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `country` | string | yes |  |  |
| `source_type` | string | yes |  |  |
| `key` | string | yes |  |  |
| `adapter` | string \| null | yes |  |  |
| `domain` | string \| null | yes |  |  |
| `name` | string | yes |  |  |
| `tier` | string | yes |  |  |
| `notes` | string \| null | yes |  |  |
| `active` | boolean | yes |  |  |
| `version` | integer | yes |  |  |
| `updated_by` | string \| null | yes |  |  |

<a id="schema-splitin"></a>

### SplitIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `claim_ids` | list[string (uuid)] | yes | max. items 200 |  |
| `reason` | string | yes | max. length 1000 |  |

<a id="schema-statsinterval"></a>

### StatsInterval

Values: `"day"` \| `"week"` \| `"month"`

<a id="schema-statuschange"></a>

### StatusChange

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `status` | `"active"` \| `"restricted"` \| `"banned"` | yes |  |  |
| `reason` | string | yes | min. length 1, max. length 500 |  |
| `until` | string (date-time) \| null | no |  | End of a restriction (timezone-aware, at most one year); only with `restricted`. |
| `confirmation` | [Confirmation](#schema-confirmation) \| null | no |  | Security-key confirmation (`POST /v1/auth/confirmations`), required to ban. |

<a id="schema-submitin"></a>

### SubmitIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `reason` | string \| null | no | max. length 2000 |  |

<a id="schema-submittedout"></a>

### SubmittedOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `public_id` | string | yes |  |  |
| `status` | string | yes |  |  |

<a id="schema-threadout"></a>

### ThreadOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `case` | string | yes |  |  |
| `closed` | boolean | yes |  |  |
| `closed_until` | string (date-time) \| null | yes |  |  |
| `reason` | string \| null | yes |  |  |
| `messages` | list[[MessageOut](#schema-messageout)] | yes |  |  |

<a id="schema-totpenrollout"></a>

### TotpEnrollOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `otpauth_uri` | string | yes |  |  |
| `secret` | string | yes |  |  |

<a id="schema-transitionin"></a>

### TransitionIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `to` | [CaseStatus](#schema-casestatus) | yes |  |  |
| `reason` | string \| null | no | max. length 1000 |  |
| `expected_version` | integer \| null | no |  |  |
| `published_url` | string \| null | no | max. length 300 |  |

<a id="schema-usageout"></a>

### UsageOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `day` | string (date) | yes |  |  |
| `usage_tier` | integer | yes |  |  |
| `free` | list[[FreeUsageOut](#schema-freeusageout)] | yes |  |  |
| `period_start` | string (date) | yes |  |  |
| `period_end` | string (date) | yes |  |  |
| `scopes` | list[[ScopeOut](#schema-scopeout)] | yes |  |  |

<a id="schema-validatein"></a>

### ValidateIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `reason` | string \| null | no | max. length 2000 |  |

<a id="schema-veracity"></a>

### Veracity

Values: `"true"` \| `"mostly_true"` \| `"misleading"` \| `"false"` \| `"unverifiable"`

<a id="schema-verdictbucketout"></a>

### VerdictBucketOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes |  |  |
| `bucket` | string | yes |  |  |
| `hashes` | list[string] | yes |  | Full sha256 (hex) of the native ids of the bucket's posts with a visible verdict. |

<a id="schema-verdictcheckin"></a>

### VerdictCheckIn

Verdict fields to check without saving; empty: the stored draft is checked.

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `veracity` | string \| null | no |  |  |
| `context_need` | string \| null | no |  |  |
| `context_types` | list[`"outdated"` \| `"recycled_media"` \| `"manipulated_media"` \| `"cherry_picking"` \| `"missing_baseline"` \| `"quote_integrity"` \| `"misrepresented_source"` \| `"causation"` \| `"definition"` \| `"scope"` \| `"procedure"` \| `"scientific_uncertainty"` \| `"satire"` \| `"missing_event_context"` \| `"developing"`] | no | max. items 12 |  |
| `note` | string \| null | no | max. length 4000 |  |
| `would_change` | string \| null | no | max. length 4000 |  |
| `certainty` | string \| null | no |  |  |
| `orientation` | dict[string, boolean] | no |  |  |
| `orientation_notes` | dict[string, string] | no |  |  |

<a id="schema-verdictin"></a>

### VerdictIn

A case verdict. Closed values are listed as `enum`; the methodology rules (coherence of verdict and context level, mechanism of a misleading verdict) are checked together and every problem is returned in `details.problems`.

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `veracity` | `"true"` \| `"misleading"` \| `"false"` \| `"unverifiable"` | yes |  | Exact (true), Misleading, False or Unverifiable. |
| `context_need` | `"none"` \| `"useful"` \| `"necessary"` | yes |  | Context level. Allowed by verdict: true → none or useful; misleading → necessary; false → any; unverifiable → useful or necessary. |
| `context_types` | list[`"outdated"` \| `"recycled_media"` \| `"manipulated_media"` \| `"cherry_picking"` \| `"missing_baseline"` \| `"quote_integrity"` \| `"misrepresented_source"` \| `"causation"` \| `"definition"` \| `"scope"` \| `"procedure"` \| `"scientific_uncertainty"` \| `"satire"` \| `"missing_event_context"` \| `"developing"`] | no | max. items 12 | Mechanisms, required unless context_need is none: outdated: Old figure or information presented as current; recycled_media: Authentic media reused for another, later event; manipulated_media: Edited, cut or generated media; cherry_picking: Period, sample or comparison point chosen to fit; missing_baseline: Absolute number without its denominator or rate; quote_integrity: Truncated, misattributed or invented quote; misrepresented_source: The cited source does not say that; causation: Correlation presented as causation; definition: Ambiguous or shifting definition (unemployment, immigrant...); scope: Figure of another territory or population applied here; procedure: Procedure under way presented as completed; scientific_uncertainty: Isolated study or preprint shown as consensus; satire: Satirical origin taken literally; missing_event_context: Exact fact without its circumstances; developing: Situation under way, facts not established. |
| `note` | string | yes | max. length 4000 | The public note, 280 characters at most. |
| `note_lang` | string | yes | min. length 2, max. length 2 |  |
| `links` | list[string] | no | max. items 10 |  |
| `fact_sheet` | string \| null | no | max. length 20000 |  |
| `would_change` | string | yes | max. length 4000 | What would change this verdict (10 characters at least). |
| `certainty` | `"established"` \| `"very_likely"` \| `"likely"` \| `"uncertain"` | yes |  | Fixed uncertainty vocabulary: established: Primary source or converging independent sources, no serious doubt; very_likely: Strong evidence, a minor gap remains (e.g. no primary source); likely: The evidence leans one way but is incomplete; uncertain: The evidence does not settle the question. |
| `orientation` | dict[string, boolean] | no |  | The six orientation tests, all true before submission: scope: Scope: does the note answer the claim, and only the claim? Remove what goes beyond it: a true but off-topic fact is an editorial choice. reverse_half_truth: Reverse half-truth: does OUR note omit a fact that would change the meaning of what it says? Apply to the note the test applied to the post. sensitivity: Sensitivity: would another reasonable choice (period, indicator, comparison point, source) change the conclusion? Say so in the note, or be more cautious. framing: Framing: does the note define the problem, assign a cause, pass a moral judgement or recommend something beyond what the evidence establishes? mirror: Mirror: with the same facts and the actors swapped (other party, country, camp), would we write the same verdict, with the same tone and detail? best_objection: Best objection: what is the strongest objection an informed person disagreeing with the note could make? Is it based on an exact, relevant fact missing from the note? Integrate it, or write in the case why it changes nothing. |
| `orientation_notes` | dict[string, string] | no |  | Short written answer to each orientation test (1000 characters at most each); check_verdict_readiness warns on a checked test without one. |

<a id="schema-verdictout"></a>

### VerdictOut

A version of the case verdict. Writer and validator identities are only given to `cases:review` holders.

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `public_id` | string (uuid) | yes |  |  |
| `version` | integer | yes |  |  |
| `status` | string | yes |  |  |
| `veracity` | string | yes |  |  |
| `context_need` | string | yes |  |  |
| `context_types` | list[string] | yes |  |  |
| `note` | string | yes |  |  |
| `note_lang` | string | yes |  |  |
| `links` | list[string] | yes |  |  |
| `fact_sheet` | string \| null | yes |  |  |
| `would_change` | string | yes |  |  |
| `certainty` | string | yes |  |  |
| `published_at` | string (date-time) \| null | yes |  |  |
| `correction_kind` | string \| null | yes |  |  |
| `correction_reason` | string \| null | yes |  |  |
| `orientation` | dict[string, boolean] \| null | no |  |  |
| `orientation_notes` | dict[string, string] \| null | no |  | Written answers to the orientation tests (`cases:review` holders only). |
| `drafted_by` | string \| null | no |  |  |
| `validated_by` | string \| null | no |  |  |
| `submitted_at` | string (date-time) \| null | no |  |  |

<a id="schema-verdictviewout"></a>

### VerdictViewOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `case` | string | yes |  | Short id of the case. |
| `published` | [VerdictOut](#schema-verdictout) \| null | yes |  |  |
| `open` | [VerdictOut](#schema-verdictout) \| null | no |  | Draft or submitted verdict, `cases:review` holders only. |
| `reviews` | list[[tower__gate__schemas_verdicts__ReviewOut](#schema-tower-gate-schemas-verdicts-reviewout)] | no |  |  |
| `premortem_suggested` | boolean | yes |  |  |
| `under_investigation` | boolean | yes |  | Banner « En instruction, pas un verdict »: nothing is validated yet. |

<a id="schema-versionout"></a>

### VersionOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `version` | integer | yes |  |  |
| `change` | string | yes |  |  |
| `reason` | string \| null | yes |  |  |
| `changed_by` | string | yes |  |  |
| `created_at` | string | yes |  |  |
| `snapshot` | object | yes |  |  |

<a id="schema-watchedcreate"></a>

### WatchedCreate

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `platform` | string | yes | max. length 32 |  |
| `external_id` | string \| null | no | max. length 512 |  |
| `handle` | string \| null | no | max. length 512 |  |
| `category` | [PublicRole](#schema-publicrole) | yes |  |  |
| `priority` | integer | no | ≥ -100.0, ≤ 100.0, default `0` |  |
| `note` | string \| null | no | max. length 2000 |  |

<a id="schema-watchedout"></a>

### WatchedOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `public_id` | string (uuid) | yes |  |  |
| `platform` | string | yes |  |  |
| `external_id` | string \| null | yes |  |  |
| `handle` | string \| null | yes |  |  |
| `category` | string | yes |  |  |
| `priority` | integer | yes |  |  |
| `active` | boolean | yes |  |  |
| `note` | string \| null | yes |  |  |
| `version` | integer | yes |  |  |

<a id="schema-watchedupdate"></a>

### WatchedUpdate

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `version` | integer | yes |  |  |
| `category` | [PublicRole](#schema-publicrole) \| null | no |  |  |
| `priority` | integer \| null | no | ≥ -100.0, ≤ 100.0 |  |
| `active` | boolean \| null | no |  |  |
| `note` | string \| null | no | max. length 2000 |  |
| `handle` | string \| null | no | max. length 512 |  |

<a id="schema-withdrawin"></a>

### WithdrawIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `reason` | string \| null | no | max. length 1900 |  |

<a id="schema-tower-gate-routes-badges-decisionin"></a>

### tower__gate__routes__badges__DecisionIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `category` | [BadgeCategory](#schema-badgecategory) \| null | no |  | Approval of a badge request: overrides the requested category. |
| `label` | string \| null | no | max. length 120 |  |
| `expertise` | string \| null | no | max. length 120 | Approval as an expert badge: field of expertise. |
| `note` | string \| null | no | max. length 2000 |  |

<a id="schema-tower-gate-routes-badges-reasonin"></a>

### tower__gate__routes__badges__ReasonIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `reason` | string \| null | no | max. length 2000 |  |

<a id="schema-tower-gate-routes-badges-resolvein"></a>

### tower__gate__routes__badges__ResolveIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `status` | `"resolved"` \| `"dismissed"` | yes |  |  |
| `note` | string \| null | no | max. length 2000 |  |

<a id="schema-tower-gate-routes-discussions-reasonin"></a>

### tower__gate__routes__discussions__ReasonIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `reason` | string | yes | max. length 2000 |  |

<a id="schema-tower-gate-routes-errors-resolvein"></a>

### tower__gate__routes__errors__ResolveIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `note` | string \| null | no | max. length 1000 |  |

<a id="schema-tower-gate-routes-references-reasonin"></a>

### tower__gate__routes__references__ReasonIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `reason` | string | yes | max. length 1000 |  |

<a id="schema-tower-gate-schemas-reviewin"></a>

### tower__gate__schemas__ReviewIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `decision` | [ReviewDecision](#schema-reviewdecision) | yes |  |  |
| `veracity` | string \| null | no | max. length 32 |  |
| `note_text` | string \| null | no | max. length 2000 |  |
| `note_lang` | string \| null | no | max. length 16 |  |
| `labels` | list[string] | no | max. items 16 |  |
| `reason` | string \| null | no | max. length 1000 |  |
| `expected_version` | integer \| null | no |  |  |
| `validate_band` | boolean | no | default `False` | With a validation: also validate the value band of the group (editors). |

<a id="schema-tower-gate-schemas-reviewout"></a>

### tower__gate__schemas__ReviewOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `outcome` | [ReviewOutcome](#schema-reviewoutcome) | yes |  |  |
| `draft` | [DraftOut](#schema-draftout) | yes |  |  |

<a id="schema-tower-gate-schemas-instruction-decisionin"></a>

### tower__gate__schemas_instruction__DecisionIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `accept` | boolean | yes |  |  |
| `reason` | string \| null | no | max. length 2000 |  |

<a id="schema-tower-gate-schemas-verdicts-reviewin"></a>

### tower__gate__schemas_verdicts__ReviewIn

Unknown fields are refused (`extra="forbid"`).

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `decision` | `"approve"` \| `"request_changes"` | yes |  |  |
| `best_objection` | string | yes | max. length 4000 |  |
| `objection_answer` | string \| null | no | max. length 4000 |  |
| `orientation` | dict[string, boolean] | no |  |  |
| `confirm_orientation` | boolean | no | default `False` | Check the six orientation tests at once: you confirm the writer's checks and written answers (`orientation` is then ignored). |
| `premortem` | string \| null | no | max. length 4000 |  |
| `comment` | string \| null | no | max. length 4000 |  |
| `publish` | boolean | no | default `False` | Approve and publish in one action (`approve` only, `cases:decide`): no separate validation. The reviewer is still never the writer of the verdict. |
| `reason` | string \| null | no | max. length 2000 | Validation reason recorded with the publication (`publish` only). |

<a id="schema-tower-gate-schemas-verdicts-reviewout"></a>

### tower__gate__schemas_verdicts__ReviewOut

| Field | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `decision` | string | yes |  |  |
| `reviewer` | string | yes |  |  |
| `best_objection` | string | yes |  |  |
| `objection_answer` | string \| null | yes |  |  |
| `orientation` | dict[string, boolean] | yes |  |  |
| `premortem` | string \| null | yes |  |  |
| `comment` | string \| null | yes |  |  |
| `premortem_suggested` | boolean | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `case_status` | string \| null | no |  | Status of the case right after this review (`published` when it also published); only in the answer to the review itself. |
