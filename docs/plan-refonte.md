# Plan d'implémentation de la refonte

> **Statut** : proposition du 2026-12-03. Met en œuvre [strategie.md](strategie.md) et
> [methodologie.md](methodologie.md). **Six sessions**, chacune livrant un lot complet et
> déployable (tests, ruff, mypy strict, `alembic check`, migrations aller-retour, smoke
> test, documentation, résumé de session), selon les règles de `CLAUDE.md`.

## Vue d'ensemble

| Session | Lot | Résultat visible | Décisions utiles |
|---|---|---|---|
| **1** | Simplification | Plus de vagues, de niveaux ni de juge systématique ; processus plus légers ; plus de type de case « modération » | Modération hors périmètre |
| **2** | Comptes, rôles, permissions, journal | Rôles façon Discord, permissions personnelles à trois états, journal de toutes les actions | — |
| **3** | Connexion et session sécurisée | Connexion des utilisateurs, OAuth, double authentification, permissions critiques protégées, console d'exploitation | Inscription au choix ; `ops:execute` complet |
| **4** | Nouveau circuit des cases | Méthode dans le produit : instruction à charge et à décharge, contributions, relecture, verdicts, corrections | Quatre verdicts |
| **5** | Discussions | Fil de discussion typé par case, réponses obligatoires, droit de réponse, modération | — |
| **6** | MCP | Serveur MCP pour tous les comptes, outils par permission, contrôle des citations, banc d'essai | — |

L'ordre suit les dépendances : on allège d'abord (moins de code à adapter ensuite), puis
les comptes et permissions dont tout dépend, puis la connexion (prérequis du MCP et des
discussions), puis le cœur métier, et enfin les deux portes d'entrée publiques.

**Contrainte de déploiement** : les migrations de suppression (contract) ne peuvent
partir qu'une fois en production le code qui n'utilise plus l'objet supprimé. Chaque
session regroupe donc les suppressions préparées par la précédente : **Jules déploie
entre deux sessions** (au moins les sessions 1, 2 et 4).

---

## Session 1 — Simplification

**Objectif** : retirer ce qui n'a plus de raison d'être, sans rien casser de ce qui
reste.

- **Retiré** : vagues, récits et signaux de coordination ; niveaux N0 à N4, profils de
  traitement, ordonnanceur et vérification légère ; type de case `moderation`
  (modération hors périmètre pour l'instant) ; enquête automatique (cadrage, juge,
  second avis, objection, escalade, seconde passe) déclenchée par le flux ; recalibrage
  et distillation liés au juge automatique. Côté gate : routes `levels`, `narratives`,
  `profiles`. Côté bot : `/narratives`, `/profiles` et les boutons associés.
- **Gardé** : ingestion, radar, découpage en affirmations et regroupement par petits
  modèles, réutilisation des verdicts, traduction, Atlas, registre des sources, notes
  manuelles (qui deviennent le circuit principal), badges, cases. Le service
  `investigate` reste, mais ne tourne plus que **sur demande** (job déclenché
  explicitement, futur `factcheck:ai_request`).
- **Base** : plus aucune écriture dans les tables retirées ; leur suppression part en
  session 2. Permissions `profiles:*` et `levels:override` marquées dépréciées.
- **Docs** : `fact-check.md`, `factcheck/`, `configuration.md`, `.env.example`,
  `events.md`, `api.md`, `intercom.md`, `errors.md` (codes marqués `deprecated`, jamais
  renumérotés).
- **Mesures** : RAM de gate, hangar et intercom avant et après (gain attendu).
- **Délégation** : deux sous-agents Sonnet en parallèle (pipeline et services ; gate,
  bot et docs), l'agent principal arbitre ce qui reste et relit.

## Session 2 — Comptes, rôles, permissions, journal

**Objectif** : le modèle d'accès de la refonte, utilisé par gate et le bot, avant même
que le public puisse se connecter.

- **Tables** : comptes (un seul type pour tous), comptes liés (Discord, X), rôles
  (ordonnés, affichage public ou non, rôle de base et rôle « Visiteurs »), attributions,
  permissions personnelles (`allow` / `deny`, l'absence valant « Héritée »), journal des
  actions (partitionné par mois, rôle PostgreSQL limité à l'insertion, chaînage par
  empreinte des actions critiques).
- **Domaine** : catalogue des permissions (renommages avec anciens noms acceptés,
  nouvelles permissions, liste des critiques) ; calcul `(rôles ∪ allow) − deny` ;
  hiérarchie, `hierarchy:bypass`, anti-escalade, propriétaires.
- **Cas d'usage et API** : rôles (créer, modifier, ordonner, supprimer, attribuer),
  permissions personnelles, consultation du journal ; journalisation de toutes les
  écritures existantes dans la transaction de l'action (un mécanisme commun, pas un
  ajout à la main dans chaque cas d'usage).
- **Bascule** : acteur « compte » à la place de l'acteur `staff` ; le bot agit au nom du
  compte lié à l'ID Discord ; administrateurs codés en dur devenus propriétaires ;
  rôles de départ créés (contributeur, vérificateur, éditeur). `staff_members` n'est plus
  lue.
- **Bot** : `/permissions` et `/team` remplacés par la gestion des rôles et des
  permissions personnelles (trois états), en attendant l'interface web.
- **Contract** : suppression des tables retirées en session 1.
- **Délégation** : un sous-agent Sonnet pour la journalisation des cas d'usage existants
  (volume mécanique), l'agent principal fait le domaine des permissions et la sécurité.

## Session 3 — Connexion et session sécurisée

**Objectif** : que tout le monde puisse se connecter, et que les permissions critiques
soient réellement protégées.

- **Connexion** au choix : X, Discord, Google, Apple, GitHub, e-mail vérifié, clé
  d'accès ; liaison d'autres méthodes au même compte ; sessions normales, révocation ;
  quotas progressifs contre les comptes multiples (le compte X lié sert aussi au droit de
  réponse).
- **Serveur d'autorisation OAuth** pour le MCP et les autres clients : vérifier au moment
  de l'implémentation la version en vigueur de la spécification MCP sur l'autorisation
  et ce que les clients (Claude, ChatGPT) acceptent, dans leur documentation officielle.
- **Session sécurisée** : WebAuthn (clé de sécurité, clé d'accès) et TOTP, codes de
  secours, second jeton côté serveur, signal de présence de la fenêtre, expiration par
  inactivité et durée maximale, reconfirmation par clé pour les actions les plus graves,
  alertes aux propriétaires, refus des permissions critiques hors session sécurisée et
  par le MCP ou le bot.
- **Exécution à distance** (`ops:execute`, tous les droits) : service hangar `ops` sur un
  réplica dédié, seul détenteur des accès élevés ; commandes signées par clé de sécurité
  et vérifiées par l'exécuteur lui-même ; usage unique ; écritures en deux temps ; quatre
  yeux dès deux détenteurs.
- **Quotas par compte** : le mécanisme commun (compteurs par compte, par rôle, par jour),
  réutilisé ensuite par les discussions et le MCP.
- **Tests de sécurité** : jeton volé sans second facteur, rejeu, session restaurée par le
  navigateur, escalade par `manage_self`, tentative depuis le MCP, SSRF.
- **Contract** : suppression de `staff_members`.
- **Délégation** : aucune pour la sécurité (l'agent principal implémente) ; un
  sous-agent Sonnet possible pour les quotas.

## Session 4 — Nouveau circuit des cases

**Objectif** : la méthode devient le fonctionnement du produit.

- **Statuts** : Demandé, En instruction, En relecture, Publié, Classé (expand : nouveaux
  statuts à côté des anciens, contrainte `CHECK` élargie, reprise des cases existants).
- **File unique** : score aveugle à l'auteur (demandes, portée, risque, ancienneté),
  action `queue:manage` motivée.
- **Instruction** : affirmation neutre, conditions de vérité écrites avant la recherche,
  intuition de départ, hypothèses, éléments **à charge et à décharge**, sources pesées
  (rang, indépendance, compétence, intérêt), changements d'avis tracés.
- **Contributions** (`cases:contribute`) : éléments et propositions de note, marqués
  « préparé avec une IA » au besoin.
- **Verdicts** : Exact, Trompeur, Faux, Invérifiable, **plus le contexte** (aucun, utile,
  nécessaire, types existants ; règles de cohérence avec le verdict) ; « Trompeur » avec mécanisme obligatoire ;
  « ce qui changerait ce verdict » ; vocabulaire d'incertitude fixe.
- **Relecture** : contrôle d'orientation en six tests et meilleure objection écrite,
  relecteur distinct du rédacteur, validation par un éditeur ; pré-mortem proposé sur les
  cases sensibles.
- **Corrections** versionnées et journal public des corrections ; statut « non vérifié »
  et publication des « Exact » dans les réponses de l'API (site, extension).
- **Grand modèle sur demande** (`factcheck:ai_request`) branché sur ce circuit : son
  résultat entre comme une contribution, jamais comme un verdict.
- **Visibilité** : cases en instruction lisibles selon `cases:read`, bandeau « En
  instruction », verdict proposé masqué avant validation.
- **Délégation** : deux sous-agents Sonnet (instruction et contributions ; verdicts,
  corrections et API publique), l'agent principal fait les statuts, la file et
  l'intégration.

## Session 5 — Discussions

**Objectif** : débattre des cases sans que le débat devienne un vote.

- Messages typés (question, élément à charge, élément à décharge, objection de méthode,
  demande de correction, commentaire), réponses en fil.
- Versement d'un élément au case (passerelle vers les contributions).
- Obligation de réponse motivée aux objections et demandes de correction
  (`cases:respond`), compteur « traitées / en attente ».
- Droit de réponse de l'auteur du post (compte X lié et vérifié), mis en évidence.
- Modération (`discussions:moderate`, `users:restrict`), signalements, quotas, mode lent,
  fermeture temporaire d'un fil sans bloquer les demandes de correction.
- Événements et notifications de l'équipe sur Discord.
- **Délégation** : un sous-agent Sonnet pour l'API et les tests, l'agent principal pour
  le domaine et la modération.

## Session 6 — MCP

**Objectif** : un agent qui utilise le MCP fait nettement mieux qu'un modèle à qui l'on
donne seulement le tweet.

- Serveur MCP monté dans gate (`/mcp`), chargé seulement s'il est activé ; connexion
  OAuth obligatoire ; outils visibles selon les permissions effectives ; quotas par
  compte ; aucune permission critique.
- Outils : lire un post (texte exact, post cité, fil), verdicts existants sur la même
  affirmation, recherche de fact-checks, méthode et parcours guidé, Atlas, registre des
  sources, **contrôle des citations** (protections SSRF de `WebFetcher`, cache, quota),
  lecture et écriture dans les discussions, demande de fact-check, envoi d'une
  contribution.
- Garde-fous : distinction « verdict Seat 12A » / « conclusion du modèle », contenu non
  fiable balisé, contribution rattachée à la personne.
- **Banc d'essai** : mêmes affirmations, modèle avec et sans MCP, notées sur la justesse,
  la validité des citations et l'usage de sources primaires. Sans clés de modèle, seule
  la mécanique est testée avec des doublures : la mesure réelle du gain demande des clés,
  et le résumé dira clairement ce qui a été appelé pour de vrai.
- **Délégation** : un sous-agent Sonnet pour les outils de lecture, l'agent principal
  pour l'authentification, les quotas, le contrôle des citations et le banc d'essai.

---

## Sessions en parallèle

| Combinaison | Possible ? | Pourquoi |
|---|---|---|
| 1 et 2 | **Non** | La session 2 journalise tous les cas d'usage, y compris ceux que la session 1 supprime ; les deux touchent gate, le bot et la chaîne des migrations |
| 2 et 3 | **Non** | La connexion et la session sécurisée reposent sur les comptes et les permissions de la session 2 |
| 3 et 4 | **Partiellement** | Le circuit des cases n'a besoin que des comptes et des permissions (session 2) ; mais les deux ajoutent des migrations et touchent les mêmes routes. Possible avec des fichiers bien séparés, déconseillé |
| 5 et 6 | **Oui** | Après la session 4, discussions et MCP touchent des fichiers différents ; le MCP part sans ses outils de discussion, ajoutés à la fin quand la session 5 est fusionnée |
| Site, extension (autres dépôts) | **Oui**, à tout moment | Ils ne dépendent que du contrat de l'API, documenté au fil des sessions |

Règles pour deux sessions en parallèle : une branche chacune ; un ordre de fusion fixé à
l'avance ; la seconde à fusionner raccroche sa migration à la tête de la première
(Alembic n'accepte qu'une seule tête) ; base de test distincte ; aucun fichier modifié
par les deux. Chaque session parallèle consomme aussi du forfait : le gain de temps se
paie en usage.

## Hors de ce dépôt

Le **site** et l'**extension** sont d'autres projets. Ce plan leur fournit l'API
(connexion, rôles, cases, discussions, session sécurisée) ; leurs écrans (interface des
rôles avec les trois états, journal des actions, session sécurisée, discussions) sont à
planifier à part. En attendant l'interface web, le bot couvre la gestion des rôles et des
permissions (session 2), mais **pas** les permissions critiques, réservées au web
(session 3).

## Risques

- **Volume de la session 1** : beaucoup de code à retirer (plus de 70 000 lignes de
  Python au total dans le dépôt). Si elle déborde, la coupe se fait entre « surfaces »
  (gate, bot) et « pipeline », pas en laissant du code mort branché.
- **Sécurité (session 3)** : c'est la session où une erreur coûte le plus cher ; elle
  n'est pas déléguée et ses tests de sécurité sont obligatoires.
- **Exécution à distance (session 3)** : c'est la permission la plus dangereuse ; sa
  conception (exécuteur séparé, signature par clé) ne doit pas être simplifiée en cours
  de route.
