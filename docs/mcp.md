# Serveur MCP (`/mcp`)

Serveur [Model Context Protocol](https://modelcontextprotocol.io) monté dans gate : une
personne connectée vérifie une information avec **son** modèle (Claude, ChatGPT…), en lui
donnant les outils et la méthode de Seat 12A. Le raisonnement est payé par la personne ;
Tower ne fait aucun appel de modèle. Code : `src/tower/gate/mcp/`.

## Activation

- `TOWER_MCP_ENABLED=true` et `TOWER_PUBLIC_URL` renseignée (audience `…/mcp`).
  Désactivé, le code du MCP n'est pas chargé (test d'isolation des imports).
- Adresse à donner au client : `{TOWER_PUBLIC_URL}/mcp`.
- `TOWER_MCP_ALLOWED_ORIGINS` : origines de navigateur admises en plus du site ; une
  requête sans `Origin` (client côté serveur) est admise, une autre origine reçoit 403
  (`TWR-MCP-002`).

## Protocole

Streamable HTTP, `POST /mcp` seulement (`GET`/`DELETE` : 405), une requête JSON-RPC par
POST, réponse JSON unique (pas de flux SSE), aucune session.

| Ère | Révisions | Fonctionnement |
|---|---|---|
| Moderne | `2026-07-28` | Version dans `params._meta["io.modelcontextprotocol/protocolVersion"]` ; en-têtes `MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name` (`tools/call`, encodage `=?base64?…?=` accepté) comparés au corps : écart → 400, `-32020` ; version inconnue → 400, `-32022` avec `supported` ; méthode inconnue → 404, `-32601`. Résultats avec `resultType` et `_meta` `serverInfo` |
| Ancienne | `2025-11-25`, `2025-06-18`, `2025-03-26` | `initialize` (version demandée si connue, sinon `2025-11-25`), sans `Mcp-Session-Id` ; en-tête absent = `2025-03-26` |

Méthodes : `server/discover`, `initialize`, `ping`, `tools/list` (`cacheScope: private`,
la liste dépend des permissions), `tools/call`. Les notifications reçoivent 202.

## Connexion

Jeton OAuth obligatoire pour toute requête (voir [auth.md](auth.md#serveur-dautorisation-oauth-mcp-et-autres-clients)),
émis pour l'audience `{TOWER_PUBLIC_URL}/mcp` ; un jeton de l'API REST est refusé. Sans
jeton valide : 401 avec
`WWW-Authenticate: Bearer resource_metadata="…/.well-known/oauth-protected-resource/mcp"`,
par lequel le client découvre le serveur d'autorisation. Les permissions critiques ne
sont jamais utilisables par ce canal.

## Outils

Un outil n'est listé et appelable que si la personne a sa permission. Chaque appel
consomme le quota `mcp.calls` ([quotas.md](quotas.md)) ; arguments vérifiés contre le
schéma (`TWR-MCP-003`) ; une erreur métier revient comme résultat d'outil `isError`
avec son code, une panne est capturée (`TWR-MCP-004`).

| Outil | Permission | Rôle |
|---|---|---|
| `read_post` | `cases:read_public` | Post connu de Tower (base seulement, ni API X ni scraping) : texte exact, `links` (liens t.co tels que X les a développés : adresse réelle, `unwound_url` de préférence, titre et description ; 10 au plus, http(s) seulement, colonne `content_items.links`), post cité, fil (5 messages au plus), `seat12a_verdict` ; inconnu → `TWR-MCP-005` |
| `search_factchecks` | `cases:read_public` | Fact-checks publiés : mots-clés et/ou filtres `verdict` (liste), `context_need`, `context_type` (liste, un des types suffit ; ex. `recycled_media` pour retrouver des images recyclées déjà traitées), `country` (code ISO à deux lettres) ; au moins un des deux |
| `get_case` | `cases:read_public` | Case, verdict publié ; si `cases:read` : instruction (éléments avec `id`, `mine`, `source_date` ; propositions de note `note_proposals`) et `you` (rôle sur le case, prochaine étape, liste de contrôle cadrage / éléments / brouillon / orientation n/6, blocages, avertissements, `ai_suggestion` = étiquette de l'enquête automatique liée, jamais un verdict de Seat 12A). Ne montre jamais le verdict proposé d'un case en instruction ou en relecture : c'est la lecture à l'aveugle du relecteur. En relecture, la prochaine étape distingue l'éditeur (relire puis `review_verdict` avec `publish`), le vérificateur (relire) et le cas déjà approuvé (valider, ou attendre un éditeur) |
| `get_method` | — | Méthode guidée (cadrage, éléments, sources, chronologie, verdict, orientation, rédaction, relecture) ; l'étape `review` décrit la relecture : se faire son propre avis à l'aveugle avec `get_case` et `check_citation`, puis seulement `get_review_dossier`, comparer (un verdict différent est la meilleure objection), écrire l'objection et sa réponse, décider, et n'envoyer `review_verdict` qu'avec l'accord de la personne ; les étapes `verdict`, `orientation` et `writing` donnent aussi `values` : toutes les valeurs autorisées (verdicts, niveaux de contexte par verdict, types de contexte, mots d'incertitude, six tests d'orientation, limites) |
| `atlas_lookup` | — | Actualités (`news_index` local : 30 derniers jours, ou `since` / `until`, 366 jours au plus), droit en vigueur à `as_of` par `jurisdiction` (FR : miroir LEGI local ; ES : BOE ; CH : Fedlex ; CA : Justice Laws ; EU : EUR-Lex ; API officielles gratuites, en cache, activées par `TOWER_ATLAS_ON_DEMAND_LEGAL`), statistiques (faits de référence validés) ; aucun appel payant |
| `registry_lookup` | `registry:read` | Registre des sources : rang, nature |
| `propose_source_rating` | `cases:contribute` | Propose un rang pour une source absente du registre (`ai_assisted`) ; l'équipe accepte ou refuse (`/v1/registry/proposals`, [api.md](api.md)) ; rien n'entre au registre sans décision |
| `check_citation` | — | Contrôle d'une citation (ci-dessous) |
| `read_discussion` | `discussions:read` | Fil de discussion d'un case (messages, réponses, réactions) |
| `post_discussion_message` | `discussions:post` | Message (Markdown) ou réponse dans le fil, marqué préparé avec une IA |
| `request_factcheck` | `factcheck:ai_request` | Demande de fact-check d'un post : lecture et extraction des affirmations ; enquête IA seulement si `TOWER_FC_AI_INVESTIGATIONS` vaut `true` |
| `submit_contribution` | `cases:contribute` | Élément (à charge / à décharge) ou proposition de note, toujours `ai_assisted`, jamais un verdict |
| `add_evidence_batch` | `cases:contribute` | Jusqu'à 10 éléments d'un coup, une transaction par élément : résultat ou erreur (code, message) pour chacun |
| `edit_contribution` | `cases:contribute` (auteur) | Corrige son propre élément ou sa proposition de note ; un élément accepté modifié par un autre que l'enquêteur repasse en relecture |
| `withdraw_contribution` | `cases:contribute` (auteur) | Retire sa contribution (statut `rejected`, motif « Withdrawn by its contributor ») ; `destructiveHint` |
| `save_verdict_draft` | `cases:review` (enquêteur du case) | Écrit ou remplace le brouillon de verdict ; schéma avec `enum` ; `orientation_notes` : réponse écrite à chaque test d'orientation coché (1 000 caractères au plus) ; répond aussi ce qui bloque encore la soumission |
| `lint_note` | — | Relecture d'une note, rien n'est écrit : erreurs (plus de 280 caractères hors liens, lien non http(s)) et avertissements (attribution vague comme « il semble » ou « selon certains », mot d'incertitude hors échelle ou en désaccord avec `certainty`, jugement sur les personnes, note non datée, aucun lien) ; règles de rédaction en fr et en |
| `check_verdict_readiness` | `cases:review` | Vérification à blanc (rien n'est écrit) des champs donnés, sinon du brouillon enregistré : toutes les règles d'un coup, six tests, règle de preuve (1 source primaire ou 2 indépendantes), avertissements cadrage / chronologie / éléments contraires / test coché sans réponse écrite / propositions de note acceptées avant le dernier changement de verdict |
| `submit_verdict` | `cases:review` (enquêteur du case) | Envoie le brouillon en relecture humaine ; ne publie rien |
| `submit_dossier` | `cases:review` | Tout le dossier en un appel, dans l'ordre : prendre le case (`take`, s'il est encore `requested`), cadrage (`framing`), 10 éléments au plus (`evidence`, mêmes champs que `add_evidence_batch`, `ai_assisted`), brouillon de verdict (`verdict`, mêmes champs que `save_verdict_draft`), puis soumission (`submit`, seulement si rien ne bloque). Chaque étape passe par son cas d'usage, dans sa propre transaction ; la première étape en échec arrête la suite. Réponse : `done` (étapes faites), `error` (`step`, `code`, `message`, `details`), résultat de chaque élément, `ready_to_submit`, `blocking`, `warnings`, `checklist`, `status`. Une partie omise garde ce qui est enregistré |
| `get_review_dossier` | `cases:review` | Verdict soumis d'un case en relecture, sur une page : verdict, note, liens, fiche (6 000 caractères au plus), les six tests cochés par l'auteur et ses réponses écrites, éléments, avertissements de la vérification à blanc, relectures déjà données sur cette version ; `you` : `can_review` (pas l'auteur), `can_publish` (`cases:decide` et pas l'auteur), `already_approved`, `premortem_suggested`. Textes de l'équipe balisés `untrusted`. Sans verdict soumis : `TWR-DOS-021` |
| `review_verdict` | `cases:review` (jamais l'auteur) | Relecture (`POST /reviews`) : `decision`, `best_objection` (test 6, écrit), `objection_answer`, `confirm_orientation` (six tests d'un coup) ou `orientation`, `premortem`, `comment`, `publish` (éditeur : approuver et publier en une action), `reason`. La description demande à l'agent de montrer la relecture à la personne et de ne l'envoyer qu'avec son accord |
| `list_actions` | — | Catalogue des actions de l'API (recherche par mots-clés ou tag, dans les chemins, descriptions, noms de paramètres et de champs, valeurs autorisées ; « context types » trouve `context_types` ; meilleurs résultats d'abord ; avec `action` : paramètres et schéma du corps) |
| `call_action` | celle de l'action | Exécute une action de l'API pour la personne connectée (ci-dessous) |

Les écritures passent par les cas d'usage existants (permission, audit, événement,
quotas propres comme `discussions.post` ou `contributions.submit`).

### Accès générique à l'API (`list_actions`, `call_action`)

Le MCP permet tout ce que la personne a le droit de faire, sauf les permissions
critiques (dormantes par OAuth, voir [auth.md](auth.md)). Plutôt qu'un outil par
endpoint (une longue liste d'outils coûte du contexte à chaque requête et dégrade le
choix du modèle), deux outils génériques s'appuient sur le schéma OpenAPI de gate :

- **Catalogue** (`gate/mcp/actions.py`) : chaque opération devient une action
  `"MÉTHODE /chemin"` (ex. `POST /v1/cases/{case_id}/publish`), construit une fois par
  processus. Exclus : tags `health`, `auth`, `events`, `ingestion`, `ops`, chemins
  `/mcp`, `/oauth`, `/.well-known`, corps non JSON (envois de fichiers). Seuls les
  paramètres de chemin et de requête sont exposés (jamais d'en-tête ni de cookie).
- **Exécution** : la vraie route est appelée **dans le processus** (transport ASGI), avec
  la personne déjà authentifiée par `/mcp` transmise par une variable de contexte
  (`BRIDGED_ACTOR`, `gate/deps.py`) qu'aucune requête HTTP ne peut fixer. Validation,
  permissions, quotas, audit et événements sont donc ceux de l'API ; l'audit porte le
  client OAuth (`account:…@oauth:<client>`). L'adresse IP et `X-Forwarded-For` de la
  requête `/mcp` sont transmises (limites par IP de la personne, pas de gate).
- `ai_assisted` est forcé à `true` dans tout corps qui le prévoit. Un verdict publié par
  ce canal n'est pas marqué publiquement : seul l'audit l'indique (décision du
  2026-12-05).
- Réponse : `{action, status, result: {"untrusted": …, "source": "seat12a_api"}}`
  (données de l'API balisées comme non fiables, tronquées au-delà de 60 Ko,
  `truncated: true`). Une erreur de l'API revient avec son code (`TWR-…`) ; action ou
  paramètres inconnus : `TWR-MCP-008`. Les permissions sont vérifiées à l'exécution :
  le catalogue liste toutes les actions.
- `call_action` est annoncé `destructiveHint: true` : les clients demandent confirmation.

### Contrôle des citations

`check_citation {url, quote}` : lecture par `HttpFetcher` (adresses publiques seulement,
DNS épinglé, robots.txt, 2 Mo, redirections vérifiées), texte de la page en cache
`source_cache` (`TOWER_MCP_CITATION_CACHE_S`, 24 h ; échec 10 min). Seule une lecture
réelle consomme `citations.check`. Recherche après normalisation (casse, formes Unicode,
apostrophes, tirets, guillemets, espaces) : `found`, `close_match`, `partial`,
`not_found`, ou `unreachable` / `blocked` (raison donnée). Extrait renvoyé autour de la
correspondance. Une citation courte (moins de 8 caractères, par exemple un chiffre seul
comme « 163.355 », 2 caractères au moins) ne compte que si elle est trouvée exactement :
pas de correspondance approchée. La réponse donne aussi `published_at` et `modified_at`,
les dates que la page déclare (balises meta `article:published_time` /
`article:modified_time`, JSON-LD `datePublished` / `dateModified`, premier `<time>`),
telles qu'écrites par le site, `null` sinon (et pour les pages en cache d'avant ce
changement). Les PDF sont lus avec pypdf (importé seulement à ce moment : gate ne le charge pas au démarrage) : texte des 80 premières pages, dates de création et de modification des métadonnées ; un PDF chiffré, scanné ou illisible est `unsupported_type`.

Les erreurs d'arguments d'un outil sont toutes renvoyées d'un coup (`details.problems`),
avec les valeurs acceptées pour un champ fermé.

## Garde-fous

- Aucun outil ne renvoie l'auteur d'un post ni un niveau de traitement.
- Texte tiers (posts, pages, messages, extraits) balisé `{"untrusted": …, "source": …}` ;
  les consignes du serveur demandent de le traiter comme donnée.
- Seul un champ `seat12a_verdict` porte un verdict de Seat 12A ; les consignes interdisent
  de présenter la conclusion du modèle comme un verdict de Seat 12A.
- Contributions et messages rattachés à la personne connectée, marqués préparés avec une
  IA, relus par l'équipe.

## Banc d'essai

```bash
railway run tower mcp bench --discord-id 123… --provider anthropic --model <id> \
  --set claims.jsonl --report bench.json
```

Mêmes affirmations, deux bras : modèle seul (texte du post) et modèle avec les outils
(boucle d'au plus `--max-steps` étapes, chaque étape un objet JSON : appeler un outil ou
conclure ; outils exécutés par le même code que `/mcp`, avec les droits OAuth du compte
indiqué). Notes : **justesse** (verdict attendu), **validité des citations** (chaque
citation vérifiée par `check_citation`, dans les deux bras), **part de sources
primaires** (registre, sinon suffixes officiels), appels d'outils, jetons. Jeu au format
JSONL (`id`, `post_text`, `expected_verdict` parmi `exact|misleading|false|unverifiable`,
`lang`, `post` facultatif) ; un exemple de format est livré (`bench_sample.jsonl`), à
remplacer par des affirmations réelles relues. Avec `TOWER_LLM_FAKE=1`, un modèle factice
déterministe ne teste que la mécanique : la mesure du gain demande des clés.
