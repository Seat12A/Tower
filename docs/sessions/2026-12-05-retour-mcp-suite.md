# 2026-12-05 — Retour d'expérience du MCP : points restants

## Objectif

Intégrer les points de la liste de Jules restés en attente après
[2026-12-05-retour-mcp.md](2026-12-05-retour-mcp.md) : 7, 10, 12, 13, 14, 15, 16, 19, 20
et 21.

## Réalisé

- **7. Justification écrite des tests d'orientation** : `case_verdicts.orientation_notes`
  (JSONB), `parse_orientation_notes` (1 000 caractères au plus par test, test inconnu
  refusé), champ dans `PUT /verdict`, `POST /verdict/check` et les outils MCP. La
  vérification à blanc avertit d'un test coché sans réponse.
- **10. Contradictions, corriger et retirer ses contributions** :
  - cas d'usage `edit_evidence`, `edit_note`, `withdraw_evidence` et `withdraw_note`
    (auteur seul, `TWR-DOS-028`) ;
  - routes `PATCH`/`withdraw` ;
  - outils `edit_contribution` et `withdraw_contribution` ;
  - quatre topics `case.*_edited` / `case.*_withdrawn` ;
  - avertissement quand des propositions de note acceptées précèdent le dernier
    changement de verdict ;
  - `get_case` donne l'`id` des éléments, `mine`, `source_date` et `note_proposals`.
- **12. PDF** : `check_citation` lit les PDF (pypdf, importé seulement pour un PDF ; 80
  pages au plus), avec les dates de création et de modification des métadonnées.
- **13. Liens t.co** : `entities.urls` de l'API X (`unwound_url` de préférence), colonne
  `content_items.links`, ingestion (radar, fact-check), `read_post.links`.
- **14. Atlas** :
  - `atlas_lookup` cherche le droit par juridiction : FR via LEGI local, ES via BOE, CH
    via Fedlex, CA via Justice Laws, EU via EUR-Lex (`legal_source` dans
    `knowledge/factory.py`) ;
  - presse filtrée entre `since` et `until`, 366 jours au plus (`NewsIndexSource(since=)`).
- **15. Registre** :
  - table `source_registry_proposals` ;
  - cas d'usage `propose_source`, `list_proposals` et `decide_proposal` (accepter crée
    l'entrée par `create_entry`) ;
  - routes `/v1/registry/proposals` ;
  - outil `propose_source_rating` ;
  - codes `TWR-ATL-018` et `019` ;
  - topics `source_registry.proposed` et `source_registry.proposal_decided`.
- **16. Filtre `context_type`** : `CaseSearch.context_type` (chevauchement avec les types
  du verdict publié), `GET /v1/cases/search` et `/stats`, `search_factchecks`.
- **19. Droit étranger** : nouvel adaptateur `core/adapters/knowledge/boe.py` (API open
  data du BOE, gratuite et sans clé). Il trouve l'acte par identifiant `BOE-A-…` ou par
  les mots du titre, puis l'article (`artículo N`) dans sa rédaction en vigueur à `as_of`.
  `boe` est ajouté à `TOWER_ATLAS_ON_DEMAND_LEGAL`. CENDOJ est écarté (pas d'API, donc
  scraping).
- **20. `add_evidence_batch`** : 10 éléments au plus, une transaction par élément,
  résultat ou erreur pour chacun.
- **21. `lint_note`** (`methodology.lint_note`, pur) :
  - erreurs : longueur au-delà de 280 caractères hors liens, liens qui ne sont pas en
    http(s) ;
  - avertissements : attributions vagues, mots hors de l'échelle d'incertitude ou en
    désaccord avec `certainty`, jugements sur les personnes, note non datée, aucun lien.
- Migration `0026` (expand) : `content_items.links`, `case_verdicts.orientation_notes`,
  `source_registry_proposals`.
- Dépendance ajoutée : `pypdf`.
- Docs : mcp.md, api.md, cases.md, database.md, events.md, configuration.md,
  `.env.example`, decisions.md ; errors.md et api-reference.md régénérés.

## Décisions

Voir `docs/decisions.md`, section « Retour d'expérience du MCP : la suite ». Points
principaux :

- CENDOJ est écarté.
- `lint_note` et les justifications d'orientation produisent des avertissements, pas
  des blocages.
- Un retrait de contribution passe la contribution en `rejected`, il ne la supprime pas.
- Rien n'entre au registre sans décision humaine.

## Vérifications

- `ruff format --check`, `ruff check` et `mypy` (strict) : verts.
- Tests purs : verts. Ils couvrent `lint_note`, `parse_orientation_notes`,
  `clean_links`, les liens de `parse_post`, la lecture des PDF (dates, fichier
  illisible, PDF généré), le BOE (analyse et recherche sur `MockTransport`) et l'isolation
  des imports (gate ne charge pas pypdf). `test_domain` (catalogue d'erreurs) et
  `test_api_reference` sont verts après régénération.
- **BOE appelé pour de vrai** : l'article 510 du Code pénal ressort en rédaction 2015
  par défaut et en rédaction 1996 avec `as_of` 2010.
- **Non vérifié ici** :
  - tests qui utilisent la base (modification et retrait des contributions, propositions
    de registre, outils MCP de bout en bout, filtre `context_type`) ;
  - `alembic check` et l'aller-retour des migrations.

  La base de test de ce conteneur n'a que pgvector 0.6 et l'installation d'une version
  plus récente a été refusée. La migration 0026 a seulement été relue et compilée hors
  ligne (`alembic upgrade 0025:0026 --sql`). À lancer en CI ou en local avant la fusion.
- Pas de mesure de RAM : pypdf n'est importé qu'à la lecture d'un PDF (test
  d'isolation), et l'adaptateur BOE seulement quand on l'utilise.

## Points ouverts / suite

- Lancer la suite complète avec une vraie base (pgvector récent), plus `alembic check`
  et l'aller-retour 0025 ↔ 0026.
- Rien n'est en production tant que la branche n'est pas fusionnée dans `main` et
  redéployée (migration 0026 en pre-deploy).
- Reste du point précédent : traiter `insufficient_quota` d'OpenAI comme une erreur
  définitive.
- `lint_note` ne vérifie la rédaction qu'en français et en anglais.
- Pas d'interface (site ou bot) pour décider des propositions de registre : passer par
  l'API ou `call_action`.
