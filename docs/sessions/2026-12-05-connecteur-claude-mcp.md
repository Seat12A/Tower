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

## Décisions
- Ignorer les `grant_types` inconnus plutôt que les refuser (voir `docs/decisions.md`).

## Vérifications
- `ruff format`, `ruff check`, `mypy` strict : verts.
- `_validate_metadata` vérifiée directement avec le document réel de Claude (accepté),
  et avec des listes sans `authorization_code` (refusées).
- **Non vérifié** : les tests pytest ne tournent pas dans ce conteneur (PostgreSQL local
  sans pgvector >= 0.8, compilation de pgvector refusée par le contrôle de permissions).
  Le test modifié reste à lancer en CI ou en local.

## Points ouverts / suite
- Redéployer gate puis refaire la connexion depuis Claude.
- Si l'erreur d'origine persiste : vérifier que `TOWER_PUBLIC_URL` a exactement l'origine
  (schéma + domaine) sous laquelle la page de consentement est servie.
