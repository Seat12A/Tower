# 2026-12-04 — Discussions simplifiées

## Objectif

Demande de Jules : les discussions de la session 5 sont « beaucoup trop compliquées ».
Sur un case, on doit seulement pouvoir envoyer des messages simples, répondre à un
message, réagir à un message ; ceux qui ont la permission gèrent les messages et peuvent
fermer la discussion. Le site rendra le Markdown et permettra de mentionner des personnes
et des cases. Le reste est retiré.

## Réalisé

- Récupération de `main` (session 5 et session 6 MCP fusionnées).
- **Domaine** `core/domain/discussions.py` réécrit : Markdown, mentions `<@id>` et
  `<#id_court>`, validation des réactions, fermeture.
- **Migration 0025** (expand) : `discussion_reactions`, `mention_account_ids`,
  `case_mentions`, valeur par défaut de `kind`. Colonnes et table retirées gardées,
  marquées dépréciées, en attente d'un contract.
- **Cas d'usage** : `get_thread`, `post_message`, `react`, `unreact`, `hide_message`,
  `restore_message`, `set_closed`. Retirés : types, réponse obligatoire, droit de réponse,
  versement au case, signalements, mode lent.
- **Gate** : 7 routes (fil, message, réaction ajoutée/retirée, masquer, rétablir,
  fermeture `PUT /discussion/closure`).
- **MCP** : `read_discussion` et `post_discussion_message` sans types ni compteurs.
- **Bot** : notifications de discussion retirées.
- **Erreurs** : `TWR-DSC-004`, `006` à `010` dépréciés ; `013`, `014` ajoutés.
- **Docs** : `discussions.md` réécrit (syntaxe des mentions pour le site), `api.md`,
  `events.md`, `database.md`, `mcp.md`, `intercom.md`, `decisions.md`, `errors.md`.

## Décisions

Voir [decisions.md](../decisions.md#discussions-simplifiées-2026-12-04-demande-de-jules).
« Fermer la possibilité de faire une case » est compris comme fermer la discussion d'un
case.

## Vérifications

- Suite complète sur PostgreSQL réel : **2030 réussis, 0 échec**.
- `ruff format --check`, `ruff check`, `mypy` strict (455 fichiers) : OK.
- `alembic check` OK ; aller-retour 0024 ↔ 0025 OK.
- Smoke test `tower gate` : santé 200, 6 chemins de discussion dans OpenAPI.
- RAM non mesurée (ajustement d'une brique existante, code chargé plus petit qu'avant).
- Rien n'a été appelé pour de vrai.

## Points ouverts / suite

- Migration contract (après déploiement de la 0025) : supprimer les colonnes dépréciées
  de `discussion_messages`, `case_discussions.slow_mode_s` et `discussion_reports`.
- Modification et suppression d'un message par son auteur : non faites (non demandées).
- Notifications des mentions : les données sont là (`mentions` dans l'événement), pas
  encore de canal de notification des personnes.
- `TOWER_DATABASE_URL` de l'environnement cloud pointe toujours vers la production : à
  retirer.
