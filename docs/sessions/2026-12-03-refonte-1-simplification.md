# 2026-12-03 — Refonte, session 1 : simplification

## Objectif

Première session de [plan-refonte.md](../plan-refonte.md) : retirer les vagues, les
niveaux, le juge systématique et la modération, sans casser ce qui reste.

## Réalisé

Environ 16 500 lignes supprimées (de 76 700 à 67 500 lignes de Python dans `src/`).

- **Retiré du code** :
  - récits, vagues et signaux de coordination (service, cas d'usage, domaine, routes, commandes `/narratives`, alertes de vague, rôle d'alerte) ;
  - ordonnanceur, promotion N2, vérification légère E5 ;
  - profils de traitement et forçages de niveau (routes `levels` et `profiles`, commande `/profiles`) ;
  - routeur E1 distillé (`train-router`, `activate-router`) et recalibrage de la confiance (`calibrate`, `activate-calibration`).
- **Enquête sur demande seulement** : `record_extraction` ne lance plus d'enquête (les nouveaux groupes sont `dormant`). La scission d'un groupe et la péremption d'un verdict n'en lancent plus non plus. Seule une demande de l'équipe lance une enquête (job `factcheck.request`, `/factcheck`, `POST /v1/factcheck/requests`). Dans ce cas, les indications de l'appariement E3 (`outdated`, `external_factchecks`) sont gardées dans l'enquête.
- **Gardé** :
  - extraction des comptes suivis et du flux de masse en micro-lots, appariement, groupes et réutilisation des verdicts, bandes ;
  - traduction, Atlas, registre, notes manuelles, badges, cases, péremption ;
  - embeddings : chaque contenu est marqué N1, sans score.
- **Profil fixe** : `default_profile(settings)`, sans lecture en base.
- **Cases `moderation`** : leur création est refusée (`TWR-DOS-009`, nouveau code).
- **Permissions et codes d'erreur** :
  - `profiles:read`, `profiles:manage` et `levels:override` sont dépréciées : ni accordables, ni dans les rôles ;
  - 12 codes `TWR-FCK-*` sont marqués `deprecated`, et `docs/errors.md` est régénéré.
- **Configuration** : les variables `fc_narrative_*`, `fc_wave_*`, `fc_surge_*`, `fc_sampling_*`, `fc_novelty_*`, `fc_scheduler_*`, `fc_promotion_*`, `fc_demotion_hours`, `fc_light_check_share`, `fc_deep_queue_capacity`, `fc_watched_themes`, `TOWER_DISCORD_CHANNEL_NARRATIVES` et `TOWER_DISCORD_ALERT_ROLE_ID` sont retirées. Les réglages ignorent les variables inconnues, donc celles encore présentes sur Railway sont sans effet.
- **Docs** :
  - pages mises à jour : `fact-check.md`, `factcheck/README.md`, `factcheck/pipeline.md`, `api.md`, `intercom.md`, `events.md`, `cases.md`, `services.md`, `radar.md`, `database.md` (tables « plus écrites »), `configuration.md`, `.env.example` ;
  - `niveaux.md` et `vagues.md` portent un bandeau « historique ».
- **Délégation** : deux sous-agents Sonnet en parallèle, l'un pour le pipeline et le cœur, l'autre pour gate, le bot et les docs. Leurs premiers rapports confirment Sonnet. L'agent principal a fait l'intégration, les drapeaux E3, les permissions accordables, la configuration Discord et les ancres.

## Décisions

Reportées dans [decisions.md](../decisions.md), section « Session 1 de la refonte » :

- le code est supprimé, et le schéma est laissé intact jusqu'au contract ;
- `level` reste comme voie de traitement interne ;
- le profil est fixe ;
- les cases `moderation` sont refusés ;
- les trois permissions sont dépréciées.

## Vérifications

- `ruff format`, `ruff check` et `mypy` strict (392 fichiers) : verts. `alembic check` : aucune différence, aucune nouvelle migration.
- Smoke test avec doublures (`TOWER_LLM_FAKE=1`) :
  - `tower migrate` : OK ;
  - gate : `/health` répond 200, `/v1/levels/overrides` répond 404 ;
  - hangar avec ping, ingest, radar, factcheck, investigate, atlas et badges : démarre, sans erreur en 10 s.
  - Aucun appel réel de modèle ni de l'API X.
- Suite complète : 1896 tests verts, 3 échecs préexistants (`test_source_standing::test_unrated_source_without_first_party_cannot_be_primary`, `test_source_standing_db::test_identity_refresh_errors`, `test_source_standing_db::test_subject_sites_failure_does_not_stop_the_investigation`). Ces trois tests échouent aussi sur la base de départ (2248 verts et 15 échecs, lancée en même temps qu'une autre suite : les 12 autres échecs, outbox, radar, hangar et erreurs, venaient de ce lancement simultané et passent quand la suite tourne seule).
- RAM au départ, au repos à 8 s : gate 99 Mo, hangar 68 Mo, intercom 71 Mo. Pour intercom, c'est l'import des modules, faute de jeton Discord. Pas de mesure après : Jules l'a jugée inutile pour cette session.
- **Incident git** : le premier commit de la session (« Mark level and wave pages as historical ») contient aussi les suppressions de fichiers que les sous-agents avaient déjà mises en attente avec `git rm`. Le commit suivant complète le lot, mais ce premier commit seul ne tourne pas.

## Points ouverts / suite

- **Déploiement par Jules avant la session 2.** La session 2 pourra alors supprimer :
  - les tables `processing_profiles`, `level_overrides`, `narratives*`, `scheduler_runs`, `router_models` ;
  - les colonnes `claim_groups.priority`, `level_changed_at`, `below_threshold_since` et `narrative_id` ;
  - la valeur `moderation` de la contrainte `CHECK` des cases.
- La colonne `level` (voie interne) est à remplacer ou à renommer au moment du contract.
- Le forum Discord affiche encore l'étiquette de voie (N1 à N4) ; à retirer avec le nouveau circuit des cases (session 4).
- `names.job_priority`, `Profile`/`LevelSettings` et l'enum `LightSignal` restent dans le code ; à nettoyer avec le contract.
