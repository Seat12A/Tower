# 2026-12-04 — Refonte, session 3 : connexion, session sécurisée, OAuth, exécution à distance, quotas

## Objectif

Session 3 de [plan-refonte.md](../plan-refonte.md) : connexion multi-méthodes et
sessions révocables, serveur d'autorisation OAuth pour le MCP, session sécurisée
(WebAuthn, TOTP, codes de secours) qui seule porte les permissions critiques,
`ops:execute` (exécuteur dédié, commandes signées par clé), quotas par compte, tests de
sécurité, contract `staff_members`. Jules absent : décisions prises seul.

## Réalisé

- **Migration 0022** : `account_identities`, `webauthn_credentials`, `totp_factors`,
  `recovery_codes`, `auth_sessions`, `auth_challenges`, `oauth_clients`,
  `ops_commands`, `quota_counters`, `roles.quotas` ; suppression de `staff_members`.
- **Connexion** (`/v1/auth/*`) : X, Discord, Google, GitHub (OAuth + PKCE), Apple (secret
  ES256), lien par e-mail (SMTP, page à bouton POST), clé d'accès ; liaison et retrait de
  méthodes (connexion récente, jamais la dernière) ; sessions révocables en cookie
  `t12a_session` ; limite de créations de compte par empreinte d'IP ; contrôle `Origin`.
- **Session sécurisée** : clés WebAuthn, TOTP (bibliothèque standard, secret chiffré),
  dix codes de secours ; session enfant, cookie `t12a_secure` strict, signal de
  présence, expiration d'inactivité et maximale, révocation à la vue ; blocage après
  trop d'échecs ; reconfirmation par clé pour bannir (`POST /v1/accounts/{id}/status`).
  Permissions critiques **dormantes** hors site en session sécurisée (`TWR-AUTH-006`),
  y compris pour les propriétaires via le bot ou OAuth ; lectures en session sécurisée
  journalisées (`secure.read`) ; alertes aux propriétaires par intercom (salon
  `TOWER_DISCORD_SECURITY_CHANNEL_ID`).
- **Serveur OAuth** conforme à la spécification MCP 2026-07-28 : métadonnées RFC 8414
  et RFC 9728, CIMD et DCR, PKCE S256 obligatoire, `resource` (RFC 8707) et audience
  vérifiée, consentement servi par gate, rotation des jetons de rafraîchissement avec
  révocation de famille, révocation.
- **Exécution à distance** : `/v1/ops/*` côté gate, service hangar `ops` (exécuteur),
  clés de confiance par HMAC (`tower ops trust-key`), défi lié à la commande exacte,
  nonce à usage unique, écriture en deux temps, quatre yeux ; voir [ops.md](../ops.md).
- **Quotas par compte** (sous-agent Sonnet) : `quota_counters`, limites par rôle,
  facteurs par niveau de confiance, `GET /v1/me/quotas`, `GET /v1/quotas`,
  `PUT /v1/roles/{id}/quotas` ; voir [quotas.md](../quotas.md).
- Intercom (sous-agent Sonnet) : alertes de sécurité, message de `TWR-AUTH-006`.
- Docs : `auth.md` réécrit, `ops.md` et `quotas.md` créés ; `api.md`, `database.md`,
  `events.md`, `configuration.md`, `.env.example`, `intercom.md`, `errors.md` à jour.
- Correctif en fin de lot : la maintenance de hangar importait les cas d'usage (donc tout
  l'ORM, +13 Mo) ; purges réécrites en SQL brut, test d'isolation ajouté.

## Décisions

Voir [decisions.md](../decisions.md#session-3-de-la-refonte--connexion-session-sécurisée-oauth-exécution-à-distance-quotas-2026-12-04).
Principales : permissions critiques jamais par le bot ni OAuth ; session sécurisée
enfant de la session normale ; CIMD + DCR, portée unique, audiences séparées REST/MCP ;
clés de confiance `ops` par HMAC de l'exécuteur ; pas de `python-multipart` ;
suppression de compte non implémentée.

## Vérifications

- Suite complète (hors intercom) : **1724 réussis, 3 échecs** déjà présents avant la
  session (`test_source_standing*` : Wikidata) ; intercom et erreurs : 215 réussis ;
  sécurité, quotas, comptes après le dernier correctif : 54 réussis ; isolation des
  imports : 22 réussis.
- `ruff format --check`, `ruff check`, `mypy` strict (422 fichiers) : OK.
- `alembic check` OK ; aller-retour `downgrade 0021` / `upgrade head` OK.
- Smoke test (`TOWER_LLM_FAKE=1`, base `tower_smoke`) : gate `/health`,
  `/.well-known/oauth-authorization-server`, `/.well-known/oauth-protected-resource`,
  `/v1/auth/providers` → 200 ; hangar `ping` et `ping,ops` démarrent sans erreur.
- RSS à 8 s (avant = worktree de 4a263d1) : gate 104,7 → 102,7 Mo (écart nul, bruit),
  après requêtes 107,8 → 106,9 Mo ; hangar `ping` 69,5 → 69,8 Mo (+0,3) ; hangar
  `ping,ops` 79,7 Mo (réplica `ops` dédié seulement).
- Tests de sécurité réels avec un authentificateur WebAuthn logiciel (ES256) : 25 tests
  (dormance, CSRF, expiration, rejeu, PKCE, audiences, quatre yeux, signature liée…).
- **Rien n'a été appelé pour de vrai** : aucun fournisseur d'identité, SMTP, Discord ni
  modèle. PostgreSQL : image Docker `pgvector/pgvector:0.8.1-pg16`.

## Points ouverts / suite

- À configurer par Jules au déploiement : applications OAuth des fournisseurs,
  `TOWER_PUBLIC_URL`, `TOWER_WEB_URL`, `TOWER_WEBAUTHN_RP_ID`,
  `TOWER_AUTH_ENCRYPTION_KEY`, SMTP ; un réplica `ops` unique
  (`TOWER_SERVICES=ops`, `TOWER_QUEUES=ops`, `TOWER_OPS_SIGNING_KEY`), puis
  `tower ops trust-key` ; idéalement un utilisateur PostgreSQL privilégié distinct
  (`TOWER_OPS_DATABASE_URL`) et restreint pour les autres services.
- La gestion des rôles par le bot n'est plus possible (permissions critiques) : site ou
  CLI. À refléter dans le site (session 5).
- En-tête `WWW-Authenticate` avec `resource_metadata` sur les 401 : avec le MCP
  (session 6).
- Palier de quota lié aux contributions acceptées : non branché (session 4).
- Suppression de compte : non implémentée.
- Avertissement httpx (cookies par requête) dans deux fichiers de tests : mineur.
