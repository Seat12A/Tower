# 2026-12-05 — Connexion de Claude au serveur MCP

## Objectif
Ajouter le serveur MCP de Tower comme connecteur dans Claude ; la connexion échouait sur
la page d'autorisation avec « Authorization error — Unsupported grant_types ».

## Réalisé
- Cause : le Client ID Metadata Document de Claude déclare
  `["authorization_code", "refresh_token", "urn:ietf:params:oauth:grant-type:jwt-bearer"]`
  (document lu le 2026-12-05) ; `_validate_metadata` refusait tout type hors des deux gérés.
- `src/tower/core/usecases/oauth.py` : les types en trop sont ignorés, `authorization_code`
  reste obligatoire (même règle pour l'enregistrement dynamique).
- Test : cas ajouté à `test_oauth_flow_audience_rotation_and_no_critical`.
- Deuxième échec, au clic sur « Allow » : « Untrusted request origin ». Les pages OAuth
  envoyaient `Referrer-Policy: no-referrer` ; le navigateur poste alors le formulaire de
  consentement avec `Origin: null` et sans `Referer`, que `check_origin` refuse. Politique
  passée à `same-origin` (`src/tower/gate/routes/oauth.py`), en-tête vérifié dans le test.
- Correctif voisin, qui aurait bloqué l'étape suivante : `form-action 'self'` s'applique
  aussi à la redirection qui suit le formulaire ; la CSP de la page de consentement admet
  maintenant l'origine (ou le schéma) de l'URI de retour du client.
- Diagnostic : la page d'erreur affiche l'origine reçue quand elle est refusée
  (`TWR-AUTH` mauvaise origine, détail `origin` sur l'exception).
- Doc : `docs/auth.md` (règles des métadonnées client), `docs/decisions.md`.

- **MCP générique** (demande de Jules : « le MCP doit tout pouvoir faire ») : outils
  `list_actions` et `call_action` (`src/tower/gate/mcp/actions.py`), acteur relayé
  `BRIDGED_ACTOR` (`gate/deps.py`), code `TWR-MCP-008`, indication `destructiveHint`
  (`gate/mcp/tools.py`), tests `tests/test_mcp_actions.py`, doc `docs/mcp.md`.
- Enquête réelle sur le case `a8cd442f` par le MCP : 3 éléments et 1 proposition de note
  déposés ; verdict rédigé pour l'équipe, non publié.

## Décisions
- Ignorer les `grant_types` inconnus plutôt que les refuser (voir `docs/decisions.md`).
- MCP générique par deux outils plutôt qu'un outil par endpoint ; verdict publié par le
  MCP marqué dans l'audit seulement (choix de Jules) ; voir `docs/decisions.md`.

## Vérifications
- `ruff format`, `ruff check`, `mypy` strict : verts.
- `_validate_metadata` vérifiée directement avec le document réel de Claude (accepté),
  et avec des listes sans `authorization_code` (refusées).
- **Non vérifié** : les tests pytest ne tournent pas dans ce conteneur (PostgreSQL local
  sans pgvector >= 0.8, compilation de pgvector refusée par le contrôle de permissions).
  Le test modifié reste à lancer en CI ou en local.

- **Production, après déploiement de `4645eb7`** : connexion OAuth de Claude réussie ;
  outils en lecture appelés pour de vrai depuis Claude Code : `get_method` (aperçu et
  étape), `search_factchecks`, `registry_lookup`, `atlas_lookup` (réponses vides),
  `read_post` (`TWR-MCP-005` attendu pour un post inconnu), `check_citation`
  (`example.com` : `close_match`, correct ; Légifrance : `unreachable`, `TWR-WEB-005`).
  Aucun outil d'écriture appelé.

- MCP générique : ruff, mypy strict verts ; catalogue (134 actions) et appel réel en
  processus vérifiés sans base (`GET /v1/errors/catalog`, erreurs `TWR-MCP-008`, aucune
  fuite de l'acteur relayé après l'appel). **`tests/test_mcp_actions.py` non lancé ici**
  (pgvector) : à faire passer en CI.

## Points ouverts / suite
- Le catalogue liste toutes les actions, y compris celles que la personne ne peut pas
  utiliser (refus à l'exécution) : les descriptions d'endpoint ne nomment pas leurs
  permissions ; les ajouter permettrait de filtrer.
- Élément Confilegal du case `a8cd442f` : faute « acordées » à corriger.
- Doublons `investigating` dans l'historique d'un case à chaque contribution ; cadrage
  automatique qui recopie l'affirmation dans « exact si ».
- Base de production apparemment vide (fact-checks, registre, statistiques de l'Atlas) :
  à alimenter pour que les outils de lecture soient utiles.
- Légifrance injoignable par `check_citation` (blocage du site ou robots.txt ?) : à
  regarder, c'est une source primaire importante.
- Si l'erreur d'origine persiste : vérifier que `TOWER_PUBLIC_URL` a exactement l'origine
  (schéma + domaine) sous laquelle la page de consentement est servie.
