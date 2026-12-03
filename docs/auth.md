# Authentification et autorisations

Sources : `core/domain/security.py`, `core/auth/`, `gate/deps.py`.

## Acteurs

| Type | Comment | Droits |
|---|---|---|
| `anonymous` | aucune en-tête | permissions du rôle **Visiteurs** (modifiable, limité aux lectures et aux demandes et signalements de badges) |
| `service` | `Authorization: Bearer <token>` | scopes du client de service + lectures publiques (`cases:read_public`, `badges:read_public`, `badges:submit`) |
| `account` | token de service + `X-Acting-Discord-Id: <id>` | **permissions effectives du compte ∩ scopes du service** |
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

## Tokens de service

```bash
railway run tower create-service-token intercom --scopes cases:read cases:create cases:review cases:decide cases:publish events:read
```

```bash
railway run tower account 123456789012345678 --roles Editors --name "Prénom"
railway run tower audit verify
```

Le jeton du bot doit porter les nouvelles permissions pour que les personnes puissent
s'en servir par le bot (droits = permissions du compte ∩ scopes du jeton) : recréer le
jeton d'intercom avec les scopes voulus (`roles:manage`, `users:read`,
`permissions:manage_others`, `permissions:manage_self`, `audit:read`, etc.).

- Format `t12a_<43 caractères>` ; seule l'empreinte SHA-256 est stockée ; le token
  n'est affiché qu'une fois.
- Révocation : `UPDATE service_clients SET revoked_at = now() WHERE name = '…'`.
  Effective au plus tard après `TOWER_AUTH_CACHE_TTL` (15 s).

## Erreurs

`TWR-AUTH-001` token invalide ou révoqué (401), `TWR-AUTH-002` ID Discord sans token
(401), `TWR-AUTH-003` ID Discord invalide (401), `TWR-AUTH-004` (déprécié : un ID Discord
inconnu reçoit un compte), `TWR-AUTH-005` permission manquante (403). Comptes et rôles :
`TWR-ACC-001` compte introuvable (404), `002` propriétaire protégé (403), `003`
hiérarchie (403), `004` rôle introuvable (404), `005` nom de rôle déjà pris (409), `006`
rôle de base ou Visiteurs protégé (409), `007` compte exclu (403), `008` filtre du
journal invalide (422), `009` maintenance des partitions du journal en échec ;
`TWR-STF-006` escalade (403), `TWR-STF-007` permission inconnue ou non attribuable (422) ;
`TWR-STF-001` à `005` sont dépréciés. Clés d'organisation :
`TWR-BDG-016` clé invalide ou révoquée (401), `TWR-BDG-017` combinée à un autre
identifiant (401).
