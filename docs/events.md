# Bus d'événements

Source : `src/tower/core/events/`.

## Principe : outbox transactionnelle

Un événement est une ligne de la table `events`, écrite **dans la même transaction**
que le changement d'état qu'il décrit, suivie d'un `pg_notify('tower_events', topic)`.

- Rollback : ni l'événement ni la notification n'existent.
- Commit : PostgreSQL délivre la notification à tous les processus en `LISTEN`.
- La notification n'est qu'un **réveil** : la vérité est dans la table. Un
  polling de secours (`TOWER_JOB_POLL_INTERVAL`) couvre les notifications perdues.

```python
from tower.core.events import publish

async with db.transaction() as session:
    ...  # changement d'état
    await publish(session, "case.transitioned", payload,
                  aggregate_type="case", aggregate_id=public_id, actor=actor.label)
```

## Lecture sans trou : `(xid, id)`

Lire « `id` > dernier vu » est faux : une transaction ouverte peut détenir un `id`
plus petit qu'un événement déjà validé, qui serait alors sauté pour toujours.

Chaque événement stocke `xid = pg_current_xact_id()`. Le lecteur :

1. ne garde que `xid < pg_snapshot_xmin(pg_current_snapshot())`, c'est-à-dire des
   transactions toutes terminées ;
2. trie par `(xid, id)` et avance un curseur `(xid, id)`.

Tout événement qui deviendra visible plus tard aura un `xid` supérieur au seuil
courant, donc au curseur. Couvert par `test_open_transaction_hides_later_commits`.

Le curseur public est la chaîne `"<xid>-<id>"` (opaque pour les clients).

## Consommateurs nommés (dans hangar)

`consume_batch` traite un lot dans **une transaction** : verrou de la ligne
`event_cursors` (`FOR UPDATE SKIP LOCKED`), lecture, gestionnaire, avance du curseur.

- Les effets en base du gestionnaire et l'avance du curseur sont atomiques.
- Si le gestionnaire échoue, le lot est rejoué (`TWR-EVT-002`, stocké).
- Un seul réplica traite un consommateur à la fois ; les autres sautent sans erreur.
- **Règle** : un gestionnaire doit être court. Il met des jobs en file, il ne fait
  pas d'appels réseau.

## Flux SSE pour les clients (gate)

`GET /v1/events` (permission `events:read`), voir [api.md](api.md).

- Reprise par l'en-tête `Last-Event-ID` (EventSource l'envoie automatiquement) ou
  par `?after=<curseur>`. `after=0` : depuis le début ; défaut : depuis maintenant.
- Filtre `?topics=case.opened&topics=incident.opened`. Les anciens noms `dossier.opened` et `dossier.transitioned` sont encore acceptés dans le filtre (complétés par les nouveaux) et compris par le bot (transition du renommage).
- Keepalive toutes les `TOWER_SSE_HEARTBEAT_SECONDS`.
- Aucune connexion SQL n'est tenue par client : une session courte par lot, réveil
  par la connexion LISTEN partagée du réplica.

### Curseurs stockés des clients de service

Un client de service (le bot) peut stocker sa position côté gate pour reprendre sans
perte après un redémarrage : `GET` et `PUT /v1/events/cursors/{nom}` (permission
`events:read`, voir [api.md](api.md)). Le curseur est rangé dans `event_cursors` sous
la clé `sse:<client de service>:<nom>` ; un membre de l'équipe qui agit via le bot
utilise les curseurs du bot. Nom : 1 à 64 caractères `a-z 0-9 . _ -` (`TWR-EVT-003`).
Aucun audit ni événement : c'est un état de lecture du client, et un événement serait
lui-même renvoyé dans le flux. Livraison au moins une fois : le client dédoublonne par
identifiant d'événement.

## Topics existants

| Topic | Émis par | Payload |
|---|---|---|
| `case.opened` | cas d'usage `open_case` | état du case (`public_id`, `short_id`, `kind`, `status`…) |
| `case.transitioned` | `apply_transition` (prendre, rendre, soumettre, renvoyer, valider, classer, rouvrir) | état + `from`, `to`, `reason` |
| `case.requested` | `open_case` (contenu déjà en case), `request_case` | état (`request_count` à jour) |
| `case.queue_changed` | `manage_queue` | état + `reason`, `before` (`priority`, `risk`, `reach`) |
| `case.x_published` | `mark_published` | état + `publication_post_id` |
| `case.framed` | `set_framing` | état + `revision` |
| `case.evidence_added` | `add_evidence` | état + `evidence_id`, `side`, `status` |
| `case.evidence_decided` | `decide_evidence` | état + `evidence_id`, `status` |
| `case.note_proposed` | `propose_note` | état + `note_id` |
| `case.note_decided` | `decide_note` | état + `note_id`, `status` |
| `case.evidence_edited` | `edit_evidence` | état + `evidence_id`, `status` (revenu à `proposed` si un autre que l'enquêteur modifie un élément accepté) |
| `case.note_edited` | `edit_note` | état + `note_id` |
| `case.evidence_withdrawn` / `case.note_withdrawn` | `withdraw_evidence`, `withdraw_note` | état + `evidence_id` ou `note_id` |
| `case.ai_requested` | `request_ai` | état + `duplicate` |
| `case.verdict_drafted` | `save_verdict` | état + `version` (jamais la véracité : verdict masqué avant validation) |
| `case.reviewed` | `review_verdict` | état + `decision`, `version` |
| `case.corrected` | `correct` | état + `version`, `kind`, `previous_veracity`, `veracity` |
| `discussion.message_posted` | `post_message` | `message_id`, `case_id`, `short_id`, `parent_id`, `lang`, `mentions` (ids de comptes), `case_mentions` |
| `discussion.reaction_added` / `discussion.reaction_removed` | `react`, `unreact` | message + `emoji` |
| `discussion.message_hidden` | `hide_message` | message + `reason` |
| `discussion.message_restored` | `restore_message` | message |
| `discussion.closed` / `discussion.reopened` | `set_closed` | `case_id`, `short_id`, `until`, `reason` |
| `incident.opened` | reporter d'erreurs (sévérité ≥ error, nouvelle empreinte) | code, titre, sévérité, processus, lieu, message |
| `incident.reopened` | reporter (erreur résolue qui réapparaît) | idem |
| `incident.resolved` | `errors.service.resolve` | empreinte, code, note |
| `ping.requested` / `ping.done` | service ping | démonstration |
| `content.ingested` | cas d'usage `ingest_items`, **nouveau contenu seulement** (jamais par observation) | `id` (clé interne en chaîne), `public_id`, `platform`, `external_id`, `lang`, `source` |
| `content.verified` | un contenu déclaré par l'extension devient de confiance : intégration publique conforme (`record_verification`, `source` = `oembed`) ou correction par une lecture de la plateforme (`ingest_items`, `source` = `radar`, `manual` ou `feed`). Voir [ingestion.md](ingestion.md#vérification-des-contenus) | idem `content.ingested` |
| `watchlist.changed` | cas d'usage de la liste de suivi | `action` (`added`, `updated`, `resolved`), compte suivi (`external_id` nul tant qu'un compte ajouté par pseudo n'est pas résolu par le radar), (`public_id`, `platform`, `external_id`, `handle`, `category`, `priority`, `active`, `version`) |
| `account.created` | premier usage d'un ID Discord par le bot, `PUT /v1/accounts/discord/{id}`, CLI `tower account`, première connexion sur le site | `account_id`, `provider`, `external_id` (Discord seulement ; chaînes) ; agrégat `account` |
| `account.roles_changed` | `set_account_roles` (seulement s'il y a un changement) | `account_id`, `added`, `removed` (ids de rôles) ; agrégat `account` |
| `account.permissions_changed` | `set_account_permissions` (seulement s'il y a un changement) | `account_id`, `changes` {permission: {`before`, `after`}} (`allow`, `deny` ou `null` = héritée) ; agrégat `account` |
| `account.status_changed` | `set_account_status` | `account_id`, `from`, `to`, `reason` ; un bannissement révoque toutes les sessions |
| `auth.signed_in` | connexion sur le site (fournisseur, e-mail, clé d'accès) | `account_id`, `session_id`, `method` |
| `auth.session_revoked` | déconnexion, révocation d'une session | `account_id`, `session_id`, `kind` |
| `auth.identity_linked` / `auth.identity_unlinked` | liaison ou retrait d'une méthode de connexion | `account_id`, `provider` |
| `auth.factor_added` / `auth.factor_removed` | clé ou application ajoutée ou retirée | `account_id`, `factor`, `credential` (clé) |
| `auth.recovery_codes_regenerated` | nouveaux codes de secours | `account_id` |
| `auth.factor_failed` | second facteur refusé (publié dans sa propre transaction) | `account_id` |
| `auth.secure_session_opened` / `auth.secure_session_closed` | ouverture, fermeture d'une session sécurisée | `account_id`, `session_id`, `factor`, `user_agent`, `ip` |
| `oauth.client_registered` | `POST /oauth/register` | `client_id`, `name` |
| `oauth.authorized` | consentement accordé à un client OAuth | `account_id`, `client_id` |
| `ops.command_created` / `ops.command_signed` / `ops.command_finished` | exécution à distance ([ops.md](ops.md)) | `command_id`, `account_id`, `kind`, `mode`, `stage`, `status`, `signers`… (jamais le corps : son empreinte) |
| `ops.key_trusted` / `ops.key_untrusted` | `tower ops trust-key` / `untrust-key` | `credential_id`, `account_id` |
| `role.created` | `create_role` | `role_id`, `name`, `position`, `public`, `permissions` ; agrégat `role` |
| `role.quotas_updated` | `set_role_quotas` | `role_id`, `name`, `before`, `after` (limites par quota) |
| `role.updated` | `update_role` (seulement s'il y a un changement) | `role_id`, `name`, `changes` (`name`, `permissions` {`added`, `removed`}, `public`, `position` : avant et après) |
| `role.deleted` | `delete_role` | `role_id`, `name`, `permissions`, `members` (comptes qui l'avaient) |
| `staff.*` | **plus publiés** (session 2 de la refonte) | anciens événements des rangs de l'équipe |
| `badge.changed` | cas d'usage des badges (attribution, modification, retrait, blocage, déblocage ; manuel ou source automatique) | `action` (`granted`, `updated`, `revoked`, `blocked`, `unblocked`), `badge` (`public_id`, `account` {`platform`, `external_id`}, `status`, `category` (`verified` jamais `personality`), `color`, `color_dark`, `label`, `logo_url`, `expertise`, `source`, `wikidata_qid`, `note`, `granted_by`, `ended_by`, `end_reason`, `version`…) ; agrégat `badge` |
| `badge.affiliation_changed` | cas d'usage des affiliations | `action` (`affiliation_created`, `affiliation_validated`, `affiliation_reconfirmed`, `affiliation_rejected`, `affiliation_revoked`, `affiliation_expired`, `affiliation_primary`) et `affiliation` (membre, organisation, statut, principale, titre, source, validation, expiration) ; ou résumé `org_ended` (`org_badge`, `count`, `reason`) quand une organisation perd son badge ; ou `wikidata_proposed` (`count`) après un lot Wikidata |
| `badge.request_submitted` | `submit_request` | `request`, `kind`, `account`, `requested_category` (jamais le contact) |
| `badge.request_decided` | `approve_request`, `reject_request` | `request`, `kind`, `status` |
| `badge.report_submitted` | `submit_report` | `report`, `account`, `reason` |
| `badge.report_resolved` | `resolve_report` | `report`, `status` |
| `badge.import_requested` | `request_wikidata_import` | `scopes` |
| `extension_filters.published` | `publish_filters` | `version` |
| `budget.threshold_reached` | registre des budgets (`core/budget.py` : routeur de modèles et radar), au premier franchissement de 50, 80 ou 100 % d'une portée sur la période | `scope`, `period_start`, `threshold_pct`, `spent_usd_micros`, `cap_usd_micros` |
| `claim.extracted` | cas d'usage `record_extraction` (service `factcheck`, E2), un par contenu | `content_id` (clé interne en chaîne), `content_public_id`, `platform`, `external_id`, `level`, `claim_ids`, `group_ids` |
| `investigation.requested` | `promote_for_request` (demande explicite de l'équipe) | `investigation_id`, `group_id`, `level`, `depth`, `content_id` |
| `investigation.completed` | `complete_investigation` / `fail_investigation` (service `investigate`) | `investigation_id`, `group_id`, `level`, `depth`, `verdict_id`, `veracity`, `context_need`, `outcome` (`drafted`, `unverifiable_at_framing`, `failed`) |
| `draft.ready` | cas d'usage `open_draft` (service `factcheck`, E10) | `draft_id` (= identifiant public du verdict), `case_id`, `case_short_id`, `group_id`, `level`, `veracity`, `context_need`, `confidence`, `platform`, `external_id`, `url` |
| `draft.reviewed` | cas d'usage `review_draft` | `draft_id`, `case_id`, `case_short_id`, `decision`, `outcome` (`endorsed`, `validated`, `rejected`), `final_veracity`, `labels`, `reviewer` |
| `verdict.published` | `review_draft` à la validation d'un brouillon, et validation ou correction d'un verdict de case lié à un groupe (`case_verdicts`) ; la publication sur X reste manuelle | `verdict_id`, `group_id`, `case_id`, `case_short_id`, `veracity`, `context_need`, `platform`, `external_id`, `retranslate_from` |
| `claim_group.created` | `record_extraction` (E3), nouveau groupe | `group_id`, `claim_id`, `level`, `content_id`, `rule` (règle d'E3), `related_group_id` (groupe proche suggéré pour une fusion manuelle, ou nul), `reference_fact_id`, `band`, `band_side` |
| `claim_group.merged` | cas d'usage `merge_groups` (gate, bot) | `target_group_id`, `source_group_id`, `claim_ids` (affirmations déplacées : une scission de ces affirmations annule la fusion), `actor`, `reason` |
| `claim_group.split` | cas d'usage `split_group` | `group_id`, `new_group_id`, `claim_ids`, `actor`, `reason` |
| `claim_group.level_changed` | `record_extraction` (contenu de voie supérieure), `promote_for_request` | `group_id`, `from_level`, `to_level`, `reason` (`content`, `request`) |
| `verdict.reused` | `record_extraction` (affirmation rattachée à un groupe couvert, ou héritage par bande), job `factcheck.revalidate` | `verdict_id` (verdict qui couvre), `group_id`, `claim_id`, `content_id`, `rule` (`identical_signature`, `band`), `origin_verdict_id` (verdict d'origine pour une bande) |
| `verdict.expired` | tâche périodique `factcheck:expire` | `verdict_id`, `group_id`, `claim_type`, `expires_at` |
| `reference_fact.validated` | cas d'usage `validate_reference_fact` | `fact_id`, `indicator`, `territory`, `period_start`, `period_end`, `validated_by` |
| `verdict_band.validated` | cas d'usage `validate_band` (brouillon, bot, API) | `band_id`, `fact_id`, `band`, `side`, `veracity`, `validated_by` |
| `source_registry.changed` | cas d'usage du registre (`create_entry`, `update_entry`, `deactivate_entry`, `apply_control_seed`) : API et bot | `registry_id`, `domain`, `change` (`created`, `updated`, `deactivated`), `version`, `tier`, `controlled_by`, `changed_by` |
| `country_registry.changed` | cas d'usage `upsert_jurisdiction_source`, `upsert_legal_portal`, `upsert_election` | `table`, `id`, `country`, `change` |

Convention de nommage : `<agrégat>.<verbe au participe passé>`.

## Rétention

Purge des événements de plus de `TOWER_EVENT_RETENTION_DAYS` (30 jours) par la
maintenance. Un consommateur en retard de plus de 30 jours perdrait des événements :
surveiller `event_cursors.updated_at`.

Les topics de `ALERT_TOPICS` (`core/events/audit.py`) sont notifiés aux propriétaires par
intercom ; ceux de `CRITICAL_ACTIONS` sont chaînés dans le journal, comme `secure.read`
(lecture en session sécurisée, écrite directement dans le journal sans événement).
