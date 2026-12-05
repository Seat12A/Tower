# 2026-12-05 — Désactivation des enquêtes par grand modèle

## Objectif

Jules voyait encore des fact-checks IA arriver dans Discord (cases `750c57fb`, `36c64b55`,
`bc18794a`, créés à 15:55 UTC) et environ 6 € de crédit OpenAI avaient disparu. Trouver la
cause, puis couper les enquêtes automatiques.

## Diagnostic (par le MCP de production, lecture seule)

- Historique des cases : créés par `system:factcheck`, aucune demande ce jour-là ; post de
  `750c57fb` daté du 2026-11-25.
- `GET /v1/llm/usage` : OpenAI 1,13 M tokens « small » et 130 k tokens « large »
  (`gpt-5.6-sol`, rôles second avis, objection, critique) le 2026-12-05 ; 3,64 $ dépensés
  en N3 depuis le 1er décembre.
- `GET /v1/errors` : `429 RateLimitError` d'OpenAI depuis le 2026-11-25 (156 fois,
  dernière à 15:48 UTC), traité comme temporaire ; jobs d'extraction N3 (vers le
  2026-12-03) réessayés sans fin.
- Explication retenue (non prouvée : le journal d'audit demande une session sécurisée) :
  les demandes de test de Jules attendaient en file faute de crédit ; à la recharge, elles
  ont produit des enquêtes N3 renforcées, puis `drain_quota` a ouvert les brouillons en
  cases.

## Réalisé

- `TOWER_FC_AI_INVESTIGATIONS` (`false` par défaut) :
  - `_promote_groups` (service factcheck) : une demande lit et extrait seulement ;
  - `investigate._run` : un job d'enquête en file termine l'enquête en `failed` sans appel de
    modèle ;
  - `drain_quota` : n'ouvre plus de case ;
  - `request_ai` (case) : `TWR-FCK-051` (nouveau code, 409).
- Description de l'outil MCP `request_factcheck` corrigée (plus de « investigates it »).
- Docs : `configuration.md`, `.env.example`, `fact-check.md`, `api.md`, `cases.md`,
  `mcp.md`, `errors.md` régénéré, `decisions.md`.
- Tests : `conftest.py` active l'interrupteur pour les tests existants du pipeline ; un test
  court du refus (`test_ai_request_refused_when_disabled`).

## Vérifications

- `ruff format`, `ruff check`, `mypy` strict : verts.
- **Tests PostgreSQL non lancés** : la base locale n'a que pgvector 0.6 (0.8 requis) et la
  compilation de pgvector a été refusée dans cette session. Le nouveau test et les tests
  touchés restent à lancer.
- Aucune migration ; aucun appel de modèle réel.

## Points ouverts

- Lancer `pytest -q tests/test_case_instruction.py tests/test_factcheck_service.py
  tests/test_investigate*.py` sur une base avec pgvector ≥ 0.8.
- Sur Railway, rien à faire : l'interrupteur est coupé par défaut. Ne pas définir
  `TOWER_FC_AI_INVESTIGATIONS=true`.
- `429 insufficient_quota` d'OpenAI encore traité comme temporaire : à rendre définitif.
- Petits modèles « gratuits » (programme de partage de données d'OpenAI) : vérifier sur
  platform.openai.com qu'ils ne sont pas facturés.
- Supprimer pour de bon escalade, second avis, objection et `drain_quota` (refonte).
