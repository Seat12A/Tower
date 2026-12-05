# Authentification et autorisations

Sources : `core/domain/security.py`, `core/domain/auth.py`, `core/auth/`,
`core/usecases/{signin,factors,oauth}.py`, `gate/deps.py`, `gate/cookies.py`,
`gate/routes/{auth,oauth}.py`. Exécution à distance : [ops.md](ops.md). Quotas :
[quotas.md](quotas.md).

## Acteurs

| Type | Comment | Droits |
|---|---|---|
| `anonymous` | aucune en-tête | permissions du rôle **Visiteurs** (modifiable, limité aux lectures et aux demandes et signalements de badges) |
| `service` | `Authorization: Bearer <token>` | scopes du client de service + lectures publiques (`cases:read_public`, `badges:read_public`, `badges:submit`) |
| `account` (bot) | token de service + `X-Acting-Discord-Id: <id>` | **permissions effectives du compte ∩ scopes du service**, sans aucune permission critique |
| `account` (site) | cookie de session `t12a_session` (et `t12a_secure` en session sécurisée) | permissions effectives ; les critiques seulement en **session sécurisée** |
| `account` (OAuth) | `Authorization: Bearer t12u_…` (jeton d'accès émis à un client OAuth, MCP) | permissions effectives, sans aucune permission critique ; jeton lié à sa ressource (`aud`) |
| `system` | processus internes (hangar, CLI) | tout, au-dessus de tous les rôles |
| `installation` | extension Chromium : en-tête `X-Installation-Token` (aléatoire, jamais stocké) | `content:ingest`, `badges:read_public`, `badges:submit` ; quota quotidien et limite par IP (voir [ingestion.md](ingestion.md)) |
| `organization` | organisation badgée : en-tête `X-Organization-Token: t12o_…` (empreinte stockée dans `badge_org_keys`), jamais combiné à un autre identifiant | `cases:read_public`, `badges:read_public`, `badges:submit` + `badges:org_manage` (ses affiliations), tant que la clé n'est pas révoquée et que son badge est actif (voir [badges.md](badges.md)) |

Le bot (intercom) s'authentifie avec son token et transmet l'ID Discord de la personne
qui agit. Gate retrouve le **compte lié** à cet ID (`account_links`) et le **crée au
premier usage** (`account.created`) : tout le monde a un compte. L'intersection garantit
qu'un bot compromis ne peut pas dépasser ses scopes, et qu'une personne ne peut pas
dépasser ses permissions. Un compte `banned` est refusé (`TWR-ACC-007`).

## Comptes, rôles et permissions personnelles

Sources : `core/domain/security.py`, `core/usecases/accounts.py`,
`gate/routes/accounts.py`. Décisions : [strategie.md](strategie.md#5-comptes-rôles-et-permissions-décidé--détails-proposés).

- **Un seul type de compte** (`accounts`) pour l'équipe et le public.
- **Rôles ordonnés**, comme sur Discord (`roles.position`, plus haut = plus élevé).
  Deux rôles spéciaux, un de chaque : le **rôle de base** (`kind = base`, « Contributors »),
  que tout compte connecté détient d'office sans attribution, et le rôle **Visiteurs**
  (`kind = visitors`) pour les personnes non connectées. Ils sont à la position 0 ; on ne
  peut ni les supprimer, ni les déplacer, ni les attribuer (`TWR-ACC-006`), seulement
  modifier leurs permissions. Un rôle peut être **affiché publiquement** (`public`).
- **Permissions personnelles à trois états** (`account_permissions`) : `allow`
  (accordée), `deny` (refusée), absence de ligne (héritée).
- **Calcul** : permissions effectives = (permissions de tous ses rôles, rôle de base
  compris ∪ `allow`) − `deny`. Le refus personnel l'emporte toujours.
- **Propriétaires** : comptes liés à un ID Discord de `TOWER_ADMIN_DISCORD_IDS`. Toutes
  les permissions attribuables, aucun refus possible, au-dessus de tout rôle ; personne
  d'autre ne peut les modifier (`TWR-ACC-002`). Aucune ligne n'est nécessaire.
- **Hiérarchie** : on ne gère que les rôles, et les personnes dont le rôle le plus élevé
  est, **strictement en dessous** de son propre rôle le plus élevé (`TWR-ACC-003`).
  `hierarchy:bypass` lève cette limite, jamais envers un propriétaire.
- **Anti-escalade** : on ne donne, ne refuse ou ne retire que des permissions qu'on
  détient soi-même, sur un rôle (création, modification, suppression) comme sur une
  personne (attribution ou retrait d'un rôle, permission personnelle) : `TWR-STF-006`.
  Seuls les propriétaires y échappent ; aucune permission ne la contourne.
- **Qui peut quoi** : `roles:manage` (créer, modifier, ordonner, supprimer des rôles ;
  attribuer ou retirer un rôle), `permissions:manage_others` (permissions personnelles
  des autres), `permissions:manage_self` (ses propres rôles et permissions), `users:read`
  (voir les comptes ; soi-même sans permission).
- **Rôles de départ** (créés par la migration `0021`, tous modifiables) :

| Rôle | Position | Permissions |
|---|---|---|
| Contributors (base) | 0 | `cases:read_public`, `cases:create`, `cases:contribute`, `discussions:read`, `discussions:post`, `registry:read`, `badges:read_public`, `badges:submit` |
| Visitors | 0 | `cases:read_public`, `discussions:read`, `registry:read`, `badges:read_public`, `badges:submit` |
| Reviewers | 1 | `cases:read`, `cases:review`, `cases:respond`, `reference_facts:write`, `watchlist:read`, `badges:read` |
| Editors | 2 | Reviewers + `cases:decide`, `cases:publish`, `queue:manage`, `factcheck:ai_request`, `claim_groups:manage`, `reference_facts:validate`, `discussions:moderate`, `users:read`, `users:restrict`, `registry:write`, `watchlist:write`, `badges:manage`, `usage:read` |

  `cases:read` (cases en instruction) n'est pas encore dans le rôle de base ni dans
  Visiteurs : il les rejoindra quand le verdict proposé sera masqué avant validation
  (session 4 de la refonte). Voir [decisions.md](decisions.md).
- Le cache du résolveur est vidé sur le réplica après chaque écriture de rôle ou de
  permission (`resolver.forget_all`), sinon au plus tard après `TOWER_AUTH_CACHE_TTL`.

## Permissions

Catalogue complet et effets : [strategie.md](strategie.md#catalogue-des-permissions-proposé).
Elles sont vérifiées **dans les cas d'usage**, pas seulement dans l'API.

- Cases et fact-check : `cases:read_public`, `cases:read`, `cases:create`,
  `cases:contribute`, `cases:review`, `cases:respond`, `cases:decide`, `cases:publish`,
  `queue:manage`, `factcheck:ai_request` (`POST /v1/factcheck/requests`, `/factcheck`),
  `claim_groups:manage`, `reference_facts:write`, `reference_facts:validate`.
- Discussions : `discussions:read`, `discussions:post`, `discussions:moderate`.
- Comptes : `users:read`, `users:restrict`, `users:manage`, `users:ban`, `roles:manage`,
  `permissions:manage_others`, `permissions:manage_self`, `hierarchy:bypass`.
- Sources, suivi, badges : `registry:read`, `registry:write`, `watchlist:read`,
  `watchlist:write` (dont la publication des filtres de l'extension), `badges:read_public`,
  `badges:submit`, `badges:read`, `badges:manage`, `badges:org_manage`.
- Exploitation : `usage:read`, `quotas:manage`, `errors:read`, `errors:manage`,
  `audit:read`, `ops:execute`, `content:ingest`, `events:read`.

**Non attribuables** (acteurs qui ne sont pas des personnes) : `content:ingest`,
`events:read`, `badges:org_manage`.

**Critiques** : `users:manage`, `users:ban`, `roles:manage`, `permissions:manage_others`,
`permissions:manage_self`, `hierarchy:bypass`, `quotas:manage`, `audit:read`,
`ops:execute`. Leur usage (création, modification, suppression de rôle, attribution,
permission personnelle, création de compte) est **chaîné** dans le journal des actions.
Leur restriction à la session sécurisée arrive en session 3 de la refonte.

**Anciens noms** encore acceptés (jetons de service stockés, saisie) : `dossiers:*` →
`cases:*`, `staff:read` → `users:read`, `staff:manage` → `roles:manage`,
`factcheck:request` → `factcheck:ai_request`. `profiles:read`, `profiles:manage` et
`levels:override` sont retirées : un nom retiré est ignoré.

Brouillons de fact-check (voir [fact-check.md](fact-check.md#revue-e11-et-publication)) :
lecture avec `cases:read` ; `accept` et `edit` avec `cases:review` enregistrent un
avis favorable (`endorsed`), avec `cases:decide` ils valident le verdict ; `reject`
exige `cases:decide`. La lecture publique d'un verdict validé
(`GET /v1/content/{platform}/{external_id}/verdict`) relève de `cases:read_public`.

## Journal des actions

Sources : `core/events/audit.py`, `core/usecases/audit_log.py`. Table `audit_log`
([database.md](database.md#journal-des-actions)).

- **Mécanisme commun** : `events.publish` écrit aussi une entrée du journal, dans la
  **même transaction**. Tout cas d'usage qui publie son événement (règle d'architecture
  n° 2) est donc journalisé, sans code par cas d'usage : action = topic, cible = agrégat,
  données = payload, acteur et canal tirés du label (`account:12@intercom`).
- **Exception de volume** : `content.ingested`, `content.verified` et `claim.extracted`
  ne sont journalisés que s'ils sont déclenchés par une personne (le flux de masse
  doublerait chaque écriture d'ingestion ; ils restent dans `events`).
- **Tentatives refusées** : gate journalise chaque `PermissionDenied` d'un acteur non
  anonyme (`outcome = denied`, action = `MÉTHODE /chemin`, code et permission), dans une
  transaction à part. Les refus anonymes ne sont pas journalisés (pas d'historique de
  navigation).
- **Insertion seule** : un trigger refuse `UPDATE` et `DELETE` sur `audit_log`. La base de
  Railway n'a qu'un utilisateur (propriétaire des tables), donc un rôle « insertion
  seule » serait sans effet : le trigger, plus le chaînage, rend toute altération visible.
- **Chaînage** des actions critiques : `hash = sha256(prev_hash || entrée canonique)`,
  sérialisé par un verrou consultatif. Vérification : `tower audit verify` (code de
  sortie 1 et id de la première entrée altérée).
- **Partitions mensuelles** : `audit_log_y2026m12`… créées d'avance par la maintenance
  de hangar (`tower:audit:partitions`, toutes les 6 h, fonction SQL
  `audit_log_create_partition`) ; `audit_log_default` reçoit les lignes si une partition
  manque. Rétention : `TOWER_AUDIT_RETENTION_MONTHS` (24), partitions supprimées en entier.
- **Consultation** : `GET /v1/audit` avec `audit:read` ; sans elle, chacun lit ses
  propres actions (`account_id` = soi-même).

## Connexion

Chacun choisit sa méthode, puis peut en lier d'autres au même compte
(décision de Jules, [strategie.md](strategie.md#connexion-et-méthodes-de-connexion-décidé-par-jules--détails-proposés)).

| Méthode | Activation | Identité stockée |
|---|---|---|
| X, Discord | `TOWER_AUTH_X_CLIENT_ID`/`_SECRET`, `TOWER_AUTH_DISCORD_CLIENT_ID`/`_SECRET` | ID numérique dans `account_links` (`BIGINT`) |
| Google, GitHub | `TOWER_AUTH_GOOGLE_…`, `TOWER_AUTH_GITHUB_…` | `sub` / ID dans `account_identities` |
| Apple | `TOWER_AUTH_APPLE_CLIENT_ID`, `_TEAM_ID`, `_KEY_ID`, `_PRIVATE_KEY` (secret client = JWT ES256 de 5 min) | `sub` du jeton d'identité, reçu directement du point de jeton en TLS |
| E-mail | `TOWER_SMTP_URL` et `TOWER_SMTP_FROM` | adresse normalisée (`account_identities`, fournisseur `email`) |
| Clé d'accès (passkey) | `TOWER_WEBAUTHN_RP_ID` | clé WebAuthn « découvrable » (`webauthn_credentials.discoverable`) |

- **Portées minimales** : X `users.read tweet.read` (lecture de l'ID seulement), Discord
  `identify`, Google `openid`, GitHub aucune, Apple `openid`. Jamais d'accès aux posts ni
  aux messages. Une identité est stockée par son **ID**, jamais par pseudo.
- **Flux** : `GET /v1/auth/login/{provider}?return_to=…` redirige vers le fournisseur
  avec un `state` à usage unique, un vérificateur PKCE et un nonce gardés côté serveur
  (`auth_challenges`, 10 min) ; le retour `GET|POST /v1/auth/callback/{provider}`
  échange le code, crée le compte au premier usage puis pose le cookie et redirige vers
  `return_to`. `return_to` n'est accepté que sur une origine de confiance
  (`TOWER_CORS_ORIGINS`, `TOWER_WEB_URL`), sinon `TOWER_WEB_URL` : pas de redirection
  ouverte. Un échec revient sur `return_to?error=TWR-…`.
- **E-mail** : `POST /v1/auth/email` répond toujours 202 (pas de révélation des
  adresses connues) et envoie un lien valable 15 min ; le lien ouvre une page avec un
  bouton (`POST /v1/auth/email/verify`) pour que les antivirus de messagerie qui
  ouvrent les liens ne le consomment pas. Adresses jetables refusées (`TWR-AUTH-017`,
  liste bornée dans `core/domain/auth.py`) ; 20 liens par réseau et par jour.
- **Clé d'accès** : `POST /v1/auth/passkey/options`, puis `POST /v1/auth/passkey`.
- **Comptes multiples** : au plus `TOWER_AUTH_SIGNUPS_PER_IP_PER_DAY` (5) créations par
  réseau et par jour (`TWR-AUTH-018`), compteur sous une empreinte de l'IP à clé
  tournant chaque jour (aucune IP brute stockée) ; puis les quotas progressifs de
  [quotas.md](quotas.md) (ancienneté, compte X ou Discord lié).
- **Liaison** : `GET /v1/auth/login/{provider}?link=true` depuis une session ouverte il
  y a moins de `TOWER_AUTH_RECENT_LOGIN_SECONDS` (600 s, sinon `TWR-AUTH-015`). Une
  identité n'appartient qu'à un compte (`TWR-AUTH-013`) : une identité Discord déjà
  utilisée par le bot a déjà son compte, il faut se connecter avec elle. Retrait :
  `DELETE /v1/auth/methods/{kind}/{id}` (connexion récente, jamais la dernière méthode :
  `TWR-AUTH-014`). Liste : `GET /v1/auth/methods`.
- **Propriétaires** : un propriétaire est reconnu par son ID Discord lié
  (`TOWER_ADMIN_DISCORD_IDS`) ; il se connecte donc avec Discord (ou lie Discord).

## Sessions

- **Session normale** : jeton aléatoire `t12s_…` dans le cookie `t12a_session`
  (`HttpOnly`, `Secure`, `SameSite=Lax` pour revenir d'un fournisseur, `Path=/`,
  domaine `TOWER_AUTH_COOKIE_DOMAIN` ou hôte seul), durée `TOWER_AUTH_SESSION_DAYS`
  (30 j). Seule l'empreinte SHA-256 est stockée (`auth_sessions`, `kind = web`) ; la
  session est vérifiée à chaque requête (révocation immédiate), `last_seen_at` est mis à
  jour au plus une fois par minute.
- **Protection CSRF** : en plus de `SameSite`, toute écriture authentifiée par cookie
  doit venir d'une origine de confiance (en-tête `Origin`, sinon `Referer`) :
  `TWR-AUTH-016`. Le CORS autorise les cookies (`allow_credentials`) pour ces origines.
- **Routes** : `GET /v1/auth/session` (session courante, permissions critiques
  « dormantes »), `POST /v1/auth/logout`, `GET /v1/auth/sessions`,
  `DELETE /v1/auth/sessions/{id}` (révoque aussi la session sécurisée fille).
- Un compte banni perd toutes ses sessions au moment du bannissement.

## Session sécurisée et permissions critiques

Une connexion normale ne donne **jamais** accès aux permissions critiques
(`CRITICAL_PERMISSIONS` : `roles:manage`, `permissions:manage_others`,
`permissions:manage_self`, `hierarchy:bypass`, `users:manage`, `users:ban`,
`quotas:manage`, `audit:read`, `ops:execute`), même pour un propriétaire. Elles restent
« dormantes » (`Actor.dormant`) et un appel répond `TWR-AUTH-006` tant que la personne
n'agit pas **directement sur le site** dans une **session sécurisée**. Par le bot ou par
un client OAuth (MCP), elles ne sont jamais utilisables.

- **Seconds facteurs** : clé de sécurité ou clé d'accès (WebAuthn, liée au domaine
  `TOWER_WEBAUTHN_RP_ID`, origines `TOWER_WEBAUTHN_ORIGINS`), ou application
  d'authentification (TOTP RFC 6238, 6 chiffres, 30 s, ±1 pas, secret chiffré AES-GCM
  avec `TOWER_AUTH_ENCRYPTION_KEY`, un code jamais accepté deux fois). Ni SMS ni e-mail.
  Dix codes de secours à usage unique, donnés une fois à l'activation du TOTP
  (`POST /v1/auth/recovery-codes` pour en régénérer, session sécurisée).
- **Ajout d'un facteur** : le premier demande une connexion récente ; les suivants une
  session sécurisée (une session volée ne peut pas ajouter la clé de l'attaquant).
  Retrait : session sécurisée. Routes : `GET /v1/auth/factors`,
  `POST /v1/auth/webauthn/options` puis `POST /v1/auth/webauthn`,
  `DELETE /v1/auth/webauthn/{id}`, `POST /v1/auth/totp` puis `POST /v1/auth/totp/confirm`,
  `DELETE /v1/auth/totp`.
- **Ouverture** : `POST /v1/auth/secure/options` puis `POST /v1/auth/secure` avec une
  signature de clé, un code TOTP ou un code de secours, même juste après la connexion.
  Résultat : un **second jeton** `t12k_…` dans le cookie `t12a_secure` (`HttpOnly`,
  `Secure`, `SameSite=Strict`, sans durée), lié à la session normale qui l'a ouvert
  (`auth_sessions.parent_id`) : seul, ou avec une autre session normale, il ne vaut rien.
  Une seule session sécurisée par session normale.
- **Fin** : sans signal de présence (`POST /v1/auth/secure/presence`, envoyé par la
  fenêtre ouverte) pendant `TOWER_AUTH_SECURE_PRESENCE_SECONDS` (120 s) — car les
  navigateurs restaurent les cookies de session à la réouverture —, après
  `TOWER_AUTH_SECURE_IDLE_SECONDS` (900 s) sans requête, ou après
  `TOWER_AUTH_SECURE_MAX_SECONDS` (3 600 s). Une session expirée est révoquée dès
  qu'elle est présentée. Fermeture : `DELETE /v1/auth/secure`.
- **Essais** : au plus `TOWER_AUTH_FACTOR_FAILURES_PER_DAY` (10) échecs de second facteur
  par compte et par jour (`TWR-AUTH-012`), comptés dans une transaction à part ; chaque
  échec publie `auth.factor_failed`.
- **Reconfirmation par clé** à chaque action pour `users:ban` (et `ops:execute`, voir
  [ops.md](ops.md)) : `POST /v1/auth/confirmations` `{action, target}` renvoie un défi
  lié à l'action et à la cible (2 min, usage unique, même session) ; la signature est
  jointe à l'action (`confirmation: {handle, credential}`), sinon `TWR-AUTH-021`. Le TOTP
  n'est pas accepté ici. La suppression de compte utilisera le même mécanisme
  (`accounts:delete`) quand elle existera.
- **Statut d'un compte** : `POST /v1/accounts/{id}/status` `{status, reason,
  confirmation?, until?}` : `restricted` avec `users:restrict`, `banned` ou levée d'un
  bannissement avec `users:ban` (critique, reconfirmation par clé pour bannir) ; jamais sur
  soi. Une restriction retire `discussions:post`, `cases:contribute` et `cases:create`
  (`RESTRICTED_WRITE`) des permissions effectives jusqu'à `until` (au plus un an ; sans
  date, jusqu'à la levée) ; la lecture reste possible.
- **Alertes** : chaque ouverture de session sécurisée, ajout ou retrait de facteur, échec
  de facteur et action critique est notifié aux propriétaires par intercom
  (`ALERT_TOPICS`, voir [intercom.md](intercom.md)).
- **Journal** : toute action en session sécurisée est journalisée, **lectures
  comprises** (`secure.read`, chemin consulté) ; les entrées des actions critiques sont
  chaînées.

Limite honnête : aucun système n'est inviolable. Une attaque doit réunir le compte, le
facteur physique et une fenêtre ouverte ; si l'ordinateur de la personne est lui-même
compromis pendant la session, l'attaquant agit avec elle.

## Serveur d'autorisation OAuth (MCP et autres clients)

Conforme à la spécification MCP d'autorisation du 2026-07-28 (vérifiée le 2026-12-04) :
OAuth 2.1, clients publics seulement, PKCE `S256` obligatoire, paramètre `resource`
(RFC 8707), jetons liés à leur ressource, rotation des jetons de rafraîchissement.

- **Découverte** : `GET /.well-known/oauth-authorization-server` (RFC 8414, avec
  `client_id_metadata_document_supported`), `GET /.well-known/oauth-protected-resource`
  et `…/mcp` (RFC 9728). Émetteur : `TOWER_PUBLIC_URL`.
- **Clients** : soit un **Client ID Metadata Document** (le `client_id` est une URL
  HTTPS, lue par le récupérateur protégé contre la SSRF — adresses publiques seulement,
  5 Ko au plus, sans redirection —, mise en cache une heure, 256 au plus), soit
  l'**enregistrement dynamique** `POST /oauth/register` (RFC 7591, déprécié par la
  spécification mais encore utilisé ; 10 puis 1 par minute et par IP). URI de retour :
  HTTPS, `http` sur l'adresse de bouclage (port libre) ou schéma privé, jamais de
  fragment.
- **Métadonnées client** (document ou enregistrement) : client public
  (`token_endpoint_auth_method=none`), `response_types=[code]`, `grant_types` contenant
  `authorization_code` ; les autres types déclarés (par exemple le `jwt-bearer` du
  document de Claude) sont ignorés, seuls `authorization_code` et `refresh_token` étant
  acceptés par `/oauth/token`.
- **Autorisation** : `GET /oauth/authorize`. Un client ou une URI de retour inconnus
  affichent une page d'erreur (jamais de redirection vers une URI non vérifiée). Sans
  session, la page propose de se connecter ; avec une session, page de consentement
  (protégée contre l'intégration en cadre, `Referrer-Policy: same-origin` pour que le
  navigateur garde l'en-tête `Origin` vérifié au POST ; `form-action` admet l'origine de
  l'URI de retour, car il s'applique aussi à la redirection qui suit le formulaire ; en cas
  de refus, la page d'erreur affiche l'origine reçue) qui poste vers `/oauth/authorize/decision`.
  Le retour porte `code`, `state` et `iss` (RFC 9207). Code valable 60 s, usage unique,
  consommé même par un essai raté.
- **Jetons** : `POST /oauth/token` (`authorization_code`, `refresh_token`). Jeton
  d'accès opaque `t12u_…` (`TOWER_OAUTH_ACCESS_TTL`, 1 h), jeton de rafraîchissement
  `t12r_…` (`TOWER_OAUTH_REFRESH_DAYS`, 30 j) changé à chaque usage ; réutiliser un jeton
  déjà changé révoque toute la famille. `POST /oauth/revoke` (RFC 7009).
- **Audience** : un jeton émis pour `…/mcp` est refusé par l'API REST, qui n'accepte que
  l'audience `TOWER_PUBLIC_URL` ; le serveur MCP ([mcp.md](mcp.md)) n'accepte que
  l'audience `…/mcp`. Portée unique `tower` : les permissions effectives de la
  personne, **sans les critiques**.
- Les réponses de ces points d'accès suivent le format OAuth (`error`,
  `error_description`) ; codes internes `TWR-OAU-001` à `005`.

## Tokens de service

```bash
railway run tower create-service-token intercom --scopes cases:read cases:create cases:review cases:decide cases:publish events:read
```

```bash
railway run tower account 123456789012345678 --roles Editors --name "Prénom"
railway run tower audit verify
```

Le jeton du bot doit porter les permissions dont les personnes se servent par le bot
(droits = permissions du compte ∩ scopes du jeton). Depuis la session 3, les
permissions critiques n'y servent plus : le bot ne les utilise jamais.

- Format `t12a_<43 caractères>` ; seule l'empreinte SHA-256 est stockée ; le token
  n'est affiché qu'une fois.
- Révocation : `UPDATE service_clients SET revoked_at = now() WHERE name = '…'`.
  Effective au plus tard après `TOWER_AUTH_CACHE_TTL` (15 s).

## Erreurs

`TWR-AUTH-001` token invalide ou révoqué (401), `TWR-AUTH-002` ID Discord sans token
(401), `TWR-AUTH-003` ID Discord invalide (401), `TWR-AUTH-004` (déprécié : un ID Discord
inconnu reçoit un compte), `TWR-AUTH-005` permission manquante (403), `TWR-AUTH-006`
permission critique hors session sécurisée (403), `007` session invalide (401), `008`
méthode non configurée (404), `009` échec chez le fournisseur, `010` défi ou lien
invalide, expiré ou déjà utilisé, `011` second facteur refusé (401), `012` trop
d'essais (429), `013` identité déjà liée (409), `014` dernière méthode (409), `015`
connexion récente requise (401), `016` origine refusée (403), `017` e-mail jetable
(422), `018` trop d'inscriptions depuis ce réseau (429), `019` aucun second facteur
(409), `020` réglage manquant (503), `021` reconfirmation par clé requise (403). OAuth :
`TWR-OAU-001` à `005`. Comptes et rôles :
`TWR-ACC-001` compte introuvable (404), `002` propriétaire protégé (403), `003`
hiérarchie (403), `004` rôle introuvable (404), `005` nom de rôle déjà pris (409), `006`
rôle de base ou Visiteurs protégé (409), `007` compte exclu (403), `008` filtre du
journal invalide (422), `009` maintenance des partitions du journal en échec ;
`TWR-STF-006` escalade (403), `TWR-STF-007` permission inconnue ou non attribuable (422) ;
`TWR-STF-001` à `005` sont dépréciés. Clés d'organisation :
`TWR-BDG-016` clé invalide ou révoquée (401), `TWR-BDG-017` combinée à un autre
identifiant (401).
