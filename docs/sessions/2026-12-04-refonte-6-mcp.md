# 2026-12-04 — Refonte, session 6 : serveur MCP

## Objectif

Session 6 de [plan-refonte.md](../plan-refonte.md) : serveur MCP dans gate (`/mcp`),
connexion OAuth obligatoire, outils selon les permissions, quotas, contrôle des
citations, garde-fous, banc d'essai avec et sans MCP. Jules absent : décisions prises seul.

## Réalisé

- **Spécification vérifiée** (site officiel, 2026-12-04) : révision moderne `2026-07-28`
  (sans état, métadonnées par requête, `server/discover`, en-têtes miroirs) ; serveur
  « double ère » qui sert aussi `initialize` (2025-11-25 et avant).
- **Transport** `gate/mcp/server.py` (écrit sans SDK) : authentification par jeton
  d'audience `…/mcp` et 401 `WWW-Authenticate`, contrôle d'`Origin`, vérification des
  en-têtes, erreurs `-32020`/`-32022`/`-32601`, 405 sur `GET`/`DELETE`, quota `mcp.calls`
  par appel d'outil. Monté seulement si `TOWER_MCP_ENABLED`.
- **Registre d'outils** `gate/mcp/tools.py` (visibilité par permission, contrôle des
  arguments, balisage `untrusted`).
- **Outils de lecture et d'écriture** (sous-agent Sonnet, relus) : `read_post`,
  `search_factchecks`, `get_case`, `get_method`, `atlas_lookup` (Atlas local),
  `registry_lookup`, `read_discussion`, `post_discussion_message`, `request_factcheck`,
  `submit_contribution` (toujours `ai_assisted`).
- **`check_citation`** (`gate/mcp/citations.py`) : `HttpFetcher`, cache `source_cache`,
  quota `citations.check` sur lecture réelle, correspondance normalisée.
- **Banc d'essai** `tower mcp bench` (`gate/mcp/bench.py`) : boucle d'outils neutre,
  notation justesse / citations / sources primaires, rapport JSON et tableau Markdown,
  modèle factice avec `TOWER_LLM_FAKE=1`, jeu d'exemple `bench_sample.jsonl`.
- Codes `TWR-MCP-001` à `007` ; variables `TOWER_MCP_ENABLED`,
  `TOWER_MCP_ALLOWED_ORIGINS`, `TOWER_MCP_CITATION_CACHE_S`.
- Docs : nouvelle page `mcp.md` ; `configuration.md`, `.env.example`, `api.md`,
  `auth.md`, `quotas.md`, `decisions.md`, `README.md`, `plan-refonte.md`, `errors.md`
  régénéré. Aucune migration (aucune table nouvelle).

## Décisions

Voir [decisions.md](../decisions.md#session-6-de-la-refonte--serveur-mcp-2026-12-04).
Principales : pas de SDK, double ère sans état ; `read_post` sur la base seulement ;
aucun auteur renvoyé ; Atlas local seulement (aucun appel payant) ; banc d'essai par
boucle JSON neutre vis-à-vis du fournisseur.

## Vérifications

- Suite complète sur PostgreSQL réel (pgvector 0.8.1, image via `mirror.gcr.io`, Docker
  Hub ayant répondu 429) : **2037 réussis, 0 échec**.
- Nouveaux tests : `test_mcp_server.py` (6), `test_mcp_tools.py` (13, sous-agent),
  `test_mcp_citations.py` (3), `test_mcp_bench.py` (3), isolation des imports (+1).
- `ruff format --check`, `ruff check`, `mypy` strict (454 fichiers) : OK ;
  `alembic check` OK (pas de migration, pas d'aller-retour nécessaire).
- Smoke test `tower gate` (`TOWER_MCP_ENABLED=true`) : santé 200, `POST /mcp` sans jeton
  401 avec `WWW-Authenticate`, `GET /mcp` 405, avec jeton `tools/list` → 10 outils
  (compte de base), `get_method` OK, aucun log d'erreur. `tower mcp bench` avec
  `TOWER_LLM_FAKE=1` : 4 cas, 0 erreur.
- RAM de gate à 8 s : base 112,2 Mo, après (MCP désactivé) 106,9 Mo, MCP activé 107,0 Mo
  (écart dans le bruit, cible ≤ +5 Mo) ; **après traitement** (premier appel d'outil,
  outils et cas d'usage chargés) 117,9 Mo. Hangar et intercom non concernés.
- **Rien n'a été appelé pour de vrai** : aucun modèle (banc factice), aucune page web
  (citations testées avec un faux récupérateur), aucun client MCP réel (Claude, ChatGPT).

## Points ouverts / suite

- **Sécurité (toujours)** : `TOWER_DATABASE_URL` de l'environnement cloud pointe vers la
  base de production ; un `alembic check` lancé sans surcharge l'a tentée cette session
  (échec de résolution DNS, rien d'écrit). À retirer de l'environnement cloud et changer
  le mot de passe.
- Mesure réelle du gain : jeu d'affirmations réelles relues + clés de modèle, puis
  `tower mcp bench` (le jeu livré ne sert que d'exemple de format).
- Tester la connexion depuis Claude et ChatGPT en production (`TOWER_PUBLIC_URL`,
  `TOWER_MCP_ENABLED=true`) ; ajouter leurs origines si un client navigateur en envoie.
- `check_citation` ne lit pas les PDF ; `search_factchecks` renvoie le titre du case
  (pas de texte d'affirmation dans le résumé des cases).
- Tests non couverts : `atlas_lookup` et `registry_lookup` avec données, verdict publié
  dans `read_post`.
