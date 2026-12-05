# 2026-12-05 — Retour d'expérience du MCP : outils de verdict et méthode

## Objectif

Intégrer les suggestions issues d'une enquête réelle menée par une IA via le MCP
(22 points), en priorité 1, 2, 3, 5 et 8.

## Réalisé

| Point | Fait |
|---|---|
| 1. Valeurs autorisées | `enum` dans le schéma de `PUT /verdict` et des outils MCP ; `allowed_values()` dans `get_method` (`values`) : verdicts, contexte permis par verdict, 15 types de contexte avec une ligne d'aide, mots d'incertitude, six tests |
| 2. Toutes les erreurs d'un coup | `verdict_problems` (domaine) : `details.problems` avec `field`, `message`, `allowed` ; arguments des outils MCP : toutes les erreurs, avec les valeurs acceptées |
| 3. Outils de verdict | `save_verdict_draft`, `check_verdict_readiness`, `submit_verdict` (`gate/mcp/tools_verdict.py`) |
| 4. Vérification à blanc | `core/usecases/case_readiness.py` ; MCP et `POST /v1/cases/{id}/verdict/check` |
| 5 et 22. Rôle et prochaine étape | `get_case` → `you` : rôle, prochaine étape, liste de contrôle, blocages, avertissements |
| 6. Étiquette affichée | `you.ai_suggestion` : étiquette de l'enquête automatique liée, signalée comme non-verdict |
| 7. Tests d'orientation | Étape `get_method("orientation")`, texte de chaque test (méthodologie, section 6) |
| 8. Chronologie | Étape `chronology` ; avertissement si aucun élément daté dans les 3 jours avant le post (fenêtre J-15 à J+3) |
| 9. Cadrage | Avertissement si « vrai si » ou « faux si » répète l'affirmation (≥ 70 % de mots communs) |
| 10 (partiel). Cohérence | Avertissement si des éléments acceptés vont dans l'autre sens que le verdict |
| 11. Historique des brouillons | Ligne d'historique `verdict` avec `revision` et `changed` (noms de champs, jamais les valeurs) |
| 12 (partiel). `check_citation` | Citations courtes (2 caractères minimum, exactes seulement) ; `published_at` / `modified_at` de la page |
| 16. `search_factchecks` | Filtres `verdict`, `context_need`, `country` ; la requête devient facultative |
| 17. `list_actions` | Recherche dans les descriptions, noms de paramètres et de champs, valeurs ; classement par pertinence |
| 18. Catalogue d'erreurs | `GET /v1/errors/catalog?prefix=TWR-DOS` |

Docs : `mcp.md`, `api.md`, `cases.md`, `decisions.md`, `api-reference.md` régénéré.

## Décisions

Dans `decisions.md`, section « Retour d'expérience du MCP sur une enquête » : avertissements
non bloquants, historique sans valeurs, aucune validation par le MCP, citation courte
exacte seulement.

## Vérifications

- `ruff format`, `ruff check`, `mypy` strict : verts.
- Tests purs lancés et verts : `test_case_methodology.py` (21, dont 2 nouveaux), tests
  sans base de `test_mcp_citations.py` (3, dont 2 nouveaux).
- **Tests PostgreSQL non lancés** : pgvector 0.6 seulement dans ce conteneur (0.8 requis),
  compilation refusée. Restent à lancer : `test_case_verdicts.py` (nouveau test de la
  vérification à blanc et des révisions), `test_mcp_tools.py` (étapes de méthode),
  `test_mcp_actions.py`, `test_mcp_citations.py`, `test_gate.py` (catalogue).
- Aucune migration, aucun appel de modèle.

## Points ouverts

- 7 (suite) : une justification écrite par test d'orientation demande une colonne
  (migration expand) ; aujourd'hui seule la meilleure objection est écrite.
- 10 (suite) : notes acceptées en contradiction, et modification ou retrait de ses propres
  contributions.
- 12 (suite) : lecture des PDF (bibliothèque à choisir, contrainte de RAM).
- 13 : liens t.co dépliés dans `read_post` : stocker les liens à l'ingestion (nouvelle
  colonne, données de l'API X).
- 14, 15, 19 : couverture d'Atlas hors France, notes du registre pour des médias étrangers,
  sources judiciaires étrangères (CENDOJ, BOE).
- 20, 21 : `add_evidence_batch`, `lint_note`.
- Filtre par type de contexte dans `search_factchecks` (absent de `CaseSearch`).
