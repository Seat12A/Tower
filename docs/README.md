# Documentation de 12A Tower

12A Tower est le backend de **Seat 12A**, service francophone de fact-checking et de
modération centré sur X. Il sert l'API publique (site, extension Chromium), le bot
Discord interne et la surveillance de X, et héberge les services de fact-check et de
modération.

## Sommaire

| Page | Contenu |
|---|---|
| [architecture.md](architecture.md) | Vue d'ensemble, processus, flux, principes de scalabilité et de sobriété mémoire |
| [configuration.md](configuration.md) | Toutes les variables d'environnement |
| [database.md](database.md) | Tables, conventions, migrations (règles expand/contract) |
| [strategie.md](strategie.md) | Stratégie de décembre 2026 (refonte) : l'humain juge, petits modèles en automatique, participation ouverte, MCP, ordre de réalisation, questions ouvertes |
| [plan-refonte.md](plan-refonte.md) | Plan d'implémentation de la refonte en six sessions (proposition) |
| [methodologie.md](methodologie.md) | Méthodologie du fact-check (proposition) : principes, étapes, échelle des verdicts, règles des notes, contrôle d'orientation, sélection, participation, corrections, études |
| [cases.md](cases.md) | Cycle de vie des cases, permissions, publication |
| [discussions.md](discussions.md) | Discussions des cases : messages Markdown, réponses, mentions, réactions, modération, fermeture |
| [events.md](events.md) | Bus d'événements (outbox, LISTEN/NOTIFY, consommateurs, SSE) |
| [jobs.md](jobs.md) | File de travaux, worker hangar, relances, bail, maintenance |
| [services.md](services.md) | Écrire et brancher un service (fact-check, modération…) |
| [auth.md](auth.md) | Acteurs, rôles, permissions, connexion, sessions, session sécurisée, seconds facteurs, serveur OAuth, tokens de service |
| [mcp.md](mcp.md) | Serveur MCP (`/mcp`) : protocole, connexion, outils par permission, contrôle des citations, garde-fous, banc d'essai |
| [ops.md](ops.md) | Exécution à distance (`ops:execute`) : exécuteur séparé, commandes signées par clé, deux temps, quatre yeux |
| [error-handling.md](error-handling.md) | Gestion des erreurs : codes, stockage, incidents |
| [errors.md](errors.md) | Catalogue des codes d'erreur (**généré**) |
| [logging.md](logging.md) | Logs structurés et affichage dans Railway |
| [api.md](api.md) | Référence de l'API HTTP (gate) |
| [api-reference.md](api-reference.md) | Référence générée de l'API : chaque endpoint, ses paramètres, son corps et les champs de ses réponses |
| [llm.md](llm.md) | Routeur de modèles : routes, cache de contenu, budgets, allocation gratuite, prompts, adaptateurs |
| [extension-api.md](extension-api.md) | API de l'extension Chromium : ce qu'elle envoie et reçoit, route par route |
| [ingestion.md](ingestion.md) | Ingestion multi-plateforme : API de l'extension, quotas, vie privée, partitions, copies, liste de suivi |
| [extension.md](extension.md) | Guide d'implémentation de l'extension Chromium : présentation du projet, contrat avec l'API, i18n obligatoire, architecture MV3, étapes (observations, verdicts, badges), vie privée, tests, points ouverts |
| [fact-check.md](fact-check.md) | Fact-check implémenté (lot 3) : flux, services et jobs, enquête, Atlas, confiance, quota, revue, langues, budgets, fournisseur factice, évaluation, réglages |
| [quotas.md](quotas.md) | Quotas quotidiens par compte : catalogue, limites par défaut, paliers de confiance, limites par rôle, API, stockage, purge |
| [badges.md](badges.md) | Badges de vérification Seat 12A : catégories, affiliations, clés d'organisation, demandes, signalements, import Wikidata, vérification X, lookup de l'extension |
| [radar.md](radar.md) | Radar : lecture des comptes suivis par l'API X, planification adaptative, coûts, vérifications de l'API |
| [intercom.md](intercom.md) | Bot Discord : commandes, notifications, reprise du flux, langues, RAM |
| [deployment-railway.md](deployment-railway.md) | Déploiement et exploitation sur Railway |
| [development.md](development.md) | Environnement local, tests, commandes |
| [decisions.md](decisions.md) | Journal des décisions (retenues et écartées) |
| [roadmap.md](roadmap.md) | Prochaines étapes et lien avec le plan de fact-check |
| [factcheck/](factcheck/README.md) | Plan d'implémentation du fact-check : niveaux, pipeline, vagues de rumeurs, modèles OpenAI et Anthropic, sources intégrées, contexte, biais, plateformes et médias, données, coûts, évaluation, feuille de route |
| [sessions/](sessions/) | Résumés de chaque session de travail |

## Règle d'or

Toute modification de comportement met à jour la page concernée **dans le même
commit**. Une documentation fausse est pire qu'une documentation absente.
