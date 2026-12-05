# 2026-12-05 — Relecture allégée et dossier en un appel

## Objectif

Jules trouve le circuit d'un case trop long. La plupart des dossiers sont préparés par le
MCP, puis vérifiés par des humains. Il faut alléger le circuit sans baisser l'exigence.

Constat de départ, pour un case courant avec 3 preuves :
- 4 formulaires, environ 73 champs ;
- 3 passages : enquêteur, relecteur, éditeur ;
- le relecteur recoche un par un les 6 tests que l'agent a déjà cochés et justifiés ;
- la validation reste une action séparée, même quand le relecteur est déjà éditeur.

Deux schémas ont été remis à Jules pendant la session : processus complet et version
simple. Ils ne sont pas commités.

## Réalisé

**Approuver et publier en une action.**
- Nouveau paramètre `publish` de `review_verdict`, réservé à `approve` et à
  `cases:decide`, vérifié avant toute écriture.
- La publication se fait dans la même transaction, par le même chemin que
  `POST /validate`. Ce chemin est extrait dans `_validate_row`.
- `fresh_approvals` est extrait de `validate`, pour être réutilisé.
- Fichier : `core/usecases/case_verdicts.py`.

**Six tests confirmés d'un coup.** Nouveau paramètre `confirm_orientation` : le
relecteur confirme les cases cochées et les réponses écrites de l'auteur.

**API.**
- `ReviewIn` reçoit `confirm_orientation`, `publish` et `reason`.
- `ReviewOut` reçoit `case_status`.
- Route `POST /v1/cases/{id}/reviews`.

**Prochaine étape (`you.next_step`) en relecture.** Elle distingue :
- l'éditeur : relire, puis `publish=true` ;
- le vérificateur : relire ;
- le case déjà approuvé : valider, ou attendre un éditeur.

**MCP.**
- `submit_dossier` (`tools_verdict.py`) :
  - prend le case, écrit le cadrage, ajoute jusqu'à 10 éléments, écrit le verdict, puis
    le soumet si rien ne bloque ;
  - chaque étape passe par son cas d'usage, dans sa propre transaction ;
  - la première étape en échec arrête la suite.
- `add_evidence_items` est extrait de `add_evidence_batch` (`tools_write.py`).
- `get_review_dossier` : le verdict soumis, les réponses écrites de l'auteur aux 6 tests,
  les éléments, les avertissements, les relectures de la version, et `you`
  (`can_review`, `can_publish`, etc.).
- `review_verdict` : la relecture, avec `publish`. L'agent doit avoir l'accord de la
  personne avant de l'envoyer.
- Étape `review` de `get_method` : lecture à l'aveugle avec `get_case`, qui ne montre
  jamais le verdict proposé, puis le dossier ; un verdict différent devient la meilleure
  objection.
- La description de `get_case` le dit explicitement.

**Correctif hors sujet.** `test_build_atlas_from_settings` échouait déjà sur `main` :
`boe` manquait dans les sources attendues depuis la session précédente. Le test est
corrigé.

**Docs.**
- cases.md, api.md, mcp.md, methodologie.md (étape 7, test 6, section 8) ;
- decisions.md ;
- api-reference.md régénéré.

## Décisions

Voir `docs/decisions.md`, section « Relecture allégée et dossier en un appel ».
- Relecture et validation sont fusionnées pour les éditeurs seulement. L'approbation
  d'un vérificateur attend toujours un éditeur.
- L'objection peut être préparée par l'IA du relecteur, jamais par celle de l'auteur.
- La voie de relecture « express » (selon le risque, avec contrôle par échantillon)
  n'est pas retenue pour l'instant.

## Vérifications

- `ruff format --check`, `ruff check` et `mypy` (strict, 467 fichiers) : verts.
- `pytest`, suite complète sur PostgreSQL 16 avec pgvector 0.8.1 compilé dans le
  conteneur :
  - 2 057 tests verts et 1 échec ;
  - l'échec (`test_build_atlas_from_settings`) existait déjà sur la base de départ ;
  - il est corrigé, et son fichier repasse vert.
  - Après cette correction : fichiers verdicts, MCP, référence API et domaine verts
    (66 tests).
- Nouveaux tests :
  - `test_editor_review_approves_and_publishes_in_one_action` : publication, refus pour
    un non-éditeur, refus de `publish` avec `request_changes`, tests confirmés d'un coup ;
  - `test_dossier_then_review_and_publish_in_one_action` : parcours MCP complet du
    dossier jusqu'à la publication, lecture à l'aveugle, auteur exclu, étape en échec.
- `alembic check` : aucune différence. Aucune migration dans ce lot.
- Smoke test du vrai processus `tower gate` (MCP activé, `TOWER_LLM_FAKE=1`) :
  - `openapi.json` sert les nouveaux champs ;
  - `/mcp` répond 401 sans jeton ;
  - aucun log d'erreur.
- Aucun appel externe réel.
- Pas de mesure de RAM : aucun import nouveau, seulement des outils dans le module MCP
  existant, chargé seulement s'il est activé.

## Points ouverts / suite

- **Site et extension** (autres dépôts) : remplacer les six cases de la relecture par une
  seule confirmation, et ajouter le bouton « Approuver et publier » pour les éditeurs.
- **Bot Discord** : le bouton « Valider » de la fiche du case reste utile pour les
  relectures de vérificateurs ; rien n'est changé.
- **Voie express** : à rouvrir si la relecture reste le goulot après ces changements.
  Il faudrait alors mesurer le temps par case et le taux de renvois.
