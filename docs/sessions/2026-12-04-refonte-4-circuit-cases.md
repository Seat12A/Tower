# 2026-12-04 — Refonte, session 4 : nouveau circuit des cases

## Objectif

Session 4 de [plan-refonte.md](../plan-refonte.md) : la méthode devient le
fonctionnement du produit (statuts, file unique, instruction à charge et à décharge,
contributions, quatre verdicts plus le contexte, relecture, corrections, grand modèle sur
demande, visibilité). Jules absent : décisions prises seul.

## Réalisé

- **Domaine** : `core/domain/cases.py` (statuts du circuit, anciens statuts normalisés,
  permission et raison par transition) ; `core/domain/methodology.py` (cadrage, preuves
  et suffisance, quatre verdicts et cohérence du contexte, vocabulaire d'incertitude,
  six tests d'orientation, objection écrite, corrections, score de file).
- **Migration 0023** (expand) : statuts élargis et lignes converties, `cases.request_count`,
  `reach`, `risk`, `investigator_id`, `case_events.kind`, tables `case_requests`,
  `case_instructions`, `case_evidence`, `case_note_proposals`, `case_verdicts`,
  `case_reviews` ; `cases:read` ajouté au rôle de base.
- **Cas d'usage** : `cases.py` (demandes dédoublonnées et quota `cases.create`,
  `apply_transition`, lien X seulement après publication), `case_queue.py` (file),
  `case_instruction.py` (cadrage, preuves, notes proposées, décisions, demande IA ; sous-agent
  Sonnet), `case_verdicts.py` (brouillon, soumission, relecture, validation avec
  passerelle vers le verdict actif du groupe, corrections, journal public, état
  « non vérifié » ; sous-agent Sonnet), `assembly.py` (un brouillon du modèle sur un case
  ouvert devient une note proposée `ai_assisted`), `drafts.py` (brouillons du pipeline sur
  le nouveau circuit, helper `activate_group_verdict`), `case_views.py` (lecteurs
  `cases:read` : tous statuts, bandeau `under_investigation`, verdict proposé masqué),
  `quotas.py` (palier des contributions acceptées).
- **Gate** : `/v1/cases/queue`, `/queue`, `/requests`, `/instruction`, `/framing`,
  `/evidence`, `/notes`, décisions, `/ai-request`, `/verdict`, `/verdict/submit`,
  `/reviews`, `/validate`, `/corrections`, `/v1/corrections`, `/v1/factcheck/status`.
- **Bot** : boutons de la carte de case sur les nouveaux statuts, « Valider » appelle
  `/validate`, libellés FR/EN.
- **Docs** : `cases.md` réécrit, `api.md`, `events.md`, `database.md`, `intercom.md`,
  `decisions.md`, `errors.md` régénéré (codes `TWR-DOS-010` à `027`).

## Décisions

Voir [decisions.md](../decisions.md#session-4-de-la-refonte--nouveau-circuit-des-cases-2026-12-04).
Principales : anciens statuts lus comme les nouveaux ; `reviewing`/`published` seulement
par soumission et validation ; verdict du case versionné avec passerelle vers le pipeline ;
le résultat du modèle entre comme contribution ; `cases:read` au rôle de base mais pas
encore aux visiteurs anonymes.

## Vérifications

- **Aucun test sur base réelle n'a pu tourner** : le conteneur n'a ni Docker ni
  pgvector ≥ 0.7 (Ubuntu fournit 0.6.0, la migration 0006 exige `halfvec`) ; la
  construction de pgvector et l'ajout du dépôt PGDG ont été refusés par le garde-fou de
  la session. Les tests écrits (`test_case_instruction.py`, `test_case_verdicts.py`,
  `test_gate.py` réécrit pour le cycle de vie et la file) ne sont donc **pas exécutés**.
- Tests sans base : **388 réussis** (domaine, méthode, bot, erreurs, catalogue), dont
  `test_case_methodology.py` (19) ; isolation des imports : 22 réussis.
- `ruff format`, `ruff check`, `mypy` strict (435 fichiers) : OK.
- Migration : SQL hors ligne généré pour `upgrade 0022:0023` et `downgrade 0023:0022`
  (6 tables) ; `alembic check` et aller-retour réel **non faits** (pas de base).
- Application gate construite : 142 chemins OpenAPI, aucune route en double.
- Smoke test des processus et mesures de RAM : **non faits** (exigent PostgreSQL).
- Rien n'a été appelé pour de vrai (aucun modèle, aucun service externe).

## Points ouverts / suite

- **Avant déploiement** : lancer la suite complète, `alembic check`, l'aller-retour
  0022 ↔ 0023 et le smoke test sur une base pgvector 0.8 (image
  `pgvector/pgvector:0.8.1-pg16`) ; corriger ce qui casse dans les tests non exécutés.
  Pour les prochaines sessions cloud, ajouter l'installation de pgvector 0.8 au script de
  configuration de l'environnement.
- Contract (session 5) : resserrer `ck_cases_status` sur les cinq statuts.
- Ouvrir `cases:read` aux visiteurs anonymes : à décider avec le site (cache public).
- Bilan périodique publié et audit par échantillon de la file (méthodologie, section 7) :
  non implémentés.
- Mesure « verdict final = intuition de départ » à l'échelle de l'équipe : données
  présentes (`case_instructions.intuition`, `case_verdicts`), calcul non implémenté.
- Écrans du site (instruction, relecture, file) : hors de ce dépôt.
