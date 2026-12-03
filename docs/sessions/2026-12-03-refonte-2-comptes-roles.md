# 2026-12-03 — Refonte, session 2 : comptes, rôles, permissions, journal

## Objectif

Deuxième session de [plan-refonte.md](../plan-refonte.md) : le modèle d'accès de la
refonte (comptes, rôles façon Discord, permissions personnelles à trois états, journal
de toutes les actions), utilisé par gate et le bot, et le contract de la session 1.

## Réalisé

- **Contract de la session 1** (migration `0020`, sous-agent Sonnet) :
  - tables supprimées : `processing_profiles`, `level_overrides`, `router_models`, `confidence_models`, `scheduler_runs`, `narratives`, `narrative_groups`, `narrative_events`, `narrative_stats`, `narrative_novelty` ;
  - colonnes supprimées : `claim_groups.priority`, `level_changed_at`, `below_threshold_since` et `content_extractions.narrative_id` ;
  - cases `moderation` : convertis en `fact_check`, puis la valeur est retirée du `CHECK` ; `CaseKind.MODERATION` est supprimé et `TWR-DOS-009` est déprécié.
- **Comptes et rôles** (migration `0021`) :
  - nouvelles tables : `accounts`, `account_links`, `roles`, `account_roles`, `account_permissions` ;
  - rôles de départ : Contributors (base, implicite), Visitors, Reviewers et Editors.
- **Domaine** (`security.py`) :
  - nouveau catalogue des permissions, avec les renommages (anciens noms acceptés) et les nouvelles permissions ;
  - listes des permissions non attribuables, critiques et autorisées aux Visiteurs ;
  - calcul `(rôles ∪ allow) − deny` ;
  - hiérarchie stricte et `hierarchy:bypass` (jamais envers un propriétaire) ;
  - anti-escalade sans exception, sauf pour les propriétaires.
  - Acteur `account` à la place de `staff`. `Actor.system` est propriétaire.
- **Cas d'usage** (`usecases/accounts.py`, qui remplace `staff.py`) :
  - rôles : créer, modifier, déplacer (décalage des positions), supprimer ;
  - attribuer et retirer des rôles, permissions personnelles à trois états, création du compte au premier usage d'un ID Discord.
- **Résolveur** : un ID Discord inconnu reçoit un compte ; un compte `banned` est refusé ; les anonymes ont les permissions du rôle Visiteurs (cache).
- **Journal des actions** (`audit_log`) :
  - écrit par `events.publish` dans la même transaction, c'est le mécanisme commun ;
  - gate journalise les refus d'un acteur non anonyme ;
  - partitions mensuelles créées par la maintenance de hangar, rétention de 24 mois (`TOWER_AUDIT_RETENTION_MONTHS`) ;
  - trigger d'insertion seule, chaînage par empreinte des actions critiques, `tower audit verify`.
- **API** : `/v1/me`, `/v1/accounts…`, `/v1/roles…`, `/v1/audit`. Les routes `/v1/staff` sont supprimées.
- **CLI** : `tower account <discord_id> --roles Editors` remplace `tower staff`. Nouvelle commande `tower audit verify`.
- **Bot** (sous-agent Sonnet) : `/roles`, `/member <user>` (trois états) et `/audit [user]` remplacent `/team`, `/rank`, `/unrank` et `/permissions`. Les anciens labels `staff:` s'affichent encore en `<@id>`, les nouveaux en « compte n° ».
- **Docs** : `auth.md` (réécrit), `api.md`, `database.md`, `events.md`, `configuration.md`, `.env.example`, `intercom.md`, `cases.md`, `errors.md` (régénéré), `decisions.md`.
- **Délégation** : deux sous-agents Sonnet, l'un pour le contract, l'autre pour le bot. Leurs premiers rapports confirment Sonnet. L'agent principal a fait le domaine, la sécurité, le journal, l'API, l'intégration et la relecture.

## Décisions

Reportées dans [decisions.md](../decisions.md), section « Session 2 de la refonte ». Les principales :

- **Compte au premier usage** par le bot.
- **Journal branché sur `publish`** ; les événements de volume du pipeline sont exclus s'ils ne viennent pas d'une personne.
- **Insertion seule par trigger** : un rôle PostgreSQL serait sans effet sur Railway.
- **`cases:read`** reste chez les relecteurs jusqu'à la session 4, car le verdict proposé n'est pas encore masqué.
- **Filtres de l'extension** : ils passent sous `watchlist:write`.
- **`events:read`** : il n'est plus accessible au nom d'une personne.

## Vérifications

- `ruff format --check`, `ruff check` et `mypy` strict (397 fichiers) : verts.
- `alembic check` : aucune différence. Les partitions du journal sont exclues de la comparaison, comme `observations`.
- Migrations aller-retour (`downgrade 0019` puis `upgrade head`) : OK.
- Tests :
  - `test_accounts.py` et `test_gate_accounts.py` (nouveaux) couvrent le domaine, les trois états, la hiérarchie, les propriétaires, les positions, le journal, le chaînage, l'altération détectée, le trigger, les partitions et la rétention ;
  - les tests existants sont adaptés : labels `account:`, registre public, ID Discord inconnu accepté ;
  - les 205 tests du bot plus `test_accounts.py` : 218 verts.
  - Suite complète hors bot : 1683 verts et 4 échecs. Trois échecs sont préexistants (`test_source_standing::test_unrated_source_without_first_party_cannot_be_primary` et deux `test_source_standing_db`, déjà notés en session 1). Le quatrième, `test_errors::test_resolve_then_reopen`, est passé seul (6/6) : il est tombé pendant que le smoke test tournait en parallèle.
  - Suite du bot : 205 verts. Elle a été lancée à part, sur la base `tower_test_g2`.
- Smoke test avec doublures (`TOWER_LLM_FAKE=1`), sur une base séparée :
  - `tower migrate` : OK ;
  - gate : `/health` répond 200, `/v1/roles` est servi, `/v1/staff/me` répond 404, `/v1/audit` est servi, `tower audit verify` dit « chaîne intacte » ;
  - hangar avec ping, ingest, radar, factcheck, investigate, atlas et badges : aucune erreur en 12 s, partitions `audit_log_y2026m12` et `y2027m01` présentes.
  - Aucun appel réel de modèle, de l'API X ni de Discord.
- RAM au repos à 8 s, base de départ (worktree de `main`) puis après :
  - gate : 99,1 Mo puis 99,2 Mo ;
  - hangar : 70,2 Mo puis 70,2 Mo ;
  - intercom n'a pas été mesuré (pas de jeton Discord).
- **Environnement** : pgvector 0.8.1 a été compilé dans le conteneur, avec l'accord de Jules, pour faire tourner les tests.

## Points ouverts / suite

- **À faire par Jules au déploiement** : recréer le jeton de service d'intercom avec les nouvelles permissions dans ses scopes (`users:read`, `roles:manage`, `permissions:manage_others`, `permissions:manage_self`, `audit:read`, `cases:contribute`…). Sinon, les personnes ne peuvent pas s'en servir par le bot, car leurs droits sont limités par les scopes du jeton. Puis lancer `tower account <id> --roles …` pour l'équipe ; Jules est propriétaire via `TOWER_ADMIN_DISCORD_IDS`.
- **Session 3** :
  - supprimer `staff_members` (plus lue) ;
  - restreindre les permissions critiques à la session sécurisée ;
  - IP et rétention plus longue pour les actions critiques et les refus.
- Les écritures qui ne publient pas d'événement ne sont pas journalisées : aucune n'a été repérée, mais il n'existe pas de test qui le garantisse.
- `names.job_priority`, `Profile`/`LevelSettings` et `LightSignal` restent : le sous-agent ne les a pas jugés mécaniques à retirer. `entity_rarity` est encore marqué « plus écrite ».
- Le bot affiche « compte n° X » au lieu de la mention Discord pour les nouvelles actions. Un affichage par nom demanderait `users:read`.
- Le bot n'a été testé qu'avec le faux gate et les tests de handlers, ni contre Discord ni contre le vrai gate.
