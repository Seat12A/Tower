# Stratégie de Seat 12A (refonte de décembre 2026)

> **Statut** : direction fixée par Jules le 2026-12-03. Ce qui est **décidé** et ce qui
> est seulement **proposé** est distingué partout ; le détail est dans
> [decisions.md](decisions.md) (section du 2026-12-03). La méthode de fact-check est dans
> [methodologie.md](methodologie.md). **Le code n'a pas encore changé** : les pages
> techniques ([fact-check.md](fact-check.md), [factcheck/](factcheck/README.md))
> décrivent toujours le système existant.

## Pourquoi changer

Le système actuel a été conçu pour que **l'IA fasse le travail et que l'humain relise** :
juge automatique, second avis, escalade, profondeurs. Presque toute sa complexité
(niveaux N0 à N4, profils de traitement, budgets par niveau, ordonnanceur, vagues,
récits) sert à rationner une IA chère.

Or un fact-check systématique par de grands modèles coûte trop cher, même avec des tokens
gratuits. La seule façon de le financer serait de faire payer les utilisateurs, ce qui
est exclu : personne ne paierait, et demander une carte bancaire est incompatible avec
la posture d'objectivité du projet.

Conséquence : **l'humain redevient le juge**, et la machinerie de rationnement perd sa
raison d'être.

## La stratégie en une phrase

**La communauté instruit, l'équipe tranche selon une méthode publique, et un verdict vaut
pour toutes les reprises de la même affirmation.**

## 1. Le rôle de l'IA (décidé)

| Usage | Qui | Quand |
|---|---|---|
| Découper un post en affirmations, écarter le non-vérifiable | Petits modèles | Automatique |
| Regrouper les reformulations d'une même affirmation, rattacher un nouveau post à un verdict existant | Petits modèles (embeddings) | Automatique |
| Traduire | Petits modèles | Automatique |
| Juger, rédiger un verdict | **Humain** | Toujours |
| Enquête par un grand modèle | Grand modèle | **Seulement sur demande**, jamais systématiquement |

Le regroupement par affirmation est le levier principal : chaque verdict humain
s'applique à toutes les reprises, reformulations et traductions de l'affirmation.

Le grand modèle sur demande prend surtout la forme du **MCP** (section 6) : c'est le
modèle de l'utilisateur, sur son propre abonnement, qui raisonne.

À supprimer du fonctionnement (décidé) : le système de **vagues** (et les récits qui
le portent). À supprimer ou désactiver (proposé, découle de la décision sur l'IA) : juge
automatique systématique, second avis, objection, escalade, ordonnanceur, signaux de
coordination, niveaux N0 à N4 et profils de traitement.

## 2. Ce qui nous distingue des Community Notes (décidé : être différent ; contenu proposé)

Jules veut une participation réellement ouverte, mais **un système différent des
Community Notes**, sinon le projet n'a pas d'intérêt. Proposition :

| | Community Notes | Seat 12A |
|---|---|---|
| Ce qui décide | Le vote : une note s'affiche si des contributeurs d'avis opposés la jugent utile | **Les preuves**, jugées selon une méthode publique |
| Responsabilité | Anonyme | Une équipe identifiée signe chaque verdict |
| Unité | Le post | **L'affirmation**, et toutes ses reprises |
| Transparence | La note | Le case : sources, instruction à charge et à décharge, contributions, relecteur, historique |
| Effet du brigadage | Fort (le vote décide) | Faible : cent soutiens n'ajoutent aucune preuve |

Le mécanisme de consensus des Community Notes produit par construction du faux
équilibre et bloque les sujets les plus clivants ; une méthode fondée sur les preuves
n'a pas ce défaut ([methodologie.md](methodologie.md), sections 1 et 8).

## 3. Une méthode simple et publique (décidé : la méthode ; contenu proposé)

Jules veut une **vraie méthodologie, simple mais claire**, que tout le monde suit. Elle
est rédigée dans [methodologie.md](methodologie.md) (proposition à valider). Points
saillants :

- instruction **à charge et à décharge** (demande explicite de Jules) ;
- conditions de vérité écrites avant de chercher ;
- quatre verdicts (proposé) : Exact, Trompeur, Faux, Invérifiable ;
- contrôle d'orientation des notes (le problème de la note exacte mais qui ne montre
  qu'une facette) ;
- pratiques reprises des professionnels de l'enquête (magistrats, police, renseignement,
  police scientifique, journalistes).

Principe fixé par Jules : la neutralité parfaite est un **idéal impossible**, mais on
doit s'en approcher le plus possible ; objectif ne veut pas dire neutre à mi-chemin
(règle 10 de `CLAUDE.md`, [factcheck/objectivite.md](factcheck/objectivite.md)).

## 4. Un fonctionnement compréhensible au quotidien (décidé : simplifier ; forme proposée)

Jules juge le système actuel incompréhensible (niveaux, profils, profondeurs).
Proposition :

- **Trois rôles** :
  - **contributeur** (toute personne inscrite) : demande un fact-check, apporte des
    preuves ou des contre-preuves, propose une note ;
  - **vérificateur** (contributeur confirmé par ses contributions acceptées) : instruit
    un case de bout en bout, propose un verdict ;
  - **éditeur** (l'équipe) : valide, publie, signe.
- **Une file unique**, triée par un score lisible et aveugle à l'auteur : nombre de
  demandes, portée, risque, ancienneté.
- **Quatre statuts** de case : Demandé → En instruction → En relecture → Publié (ou
  Classé).
- Réputation fondée sur la **justesse** (contributions acceptées), pas sur la
  popularité.

## 5. Les discussions sur les cases (décidé : principe ; forme proposée)

Jules a décidé d'intégrer des **discussions** pour que les gens puissent débattre des
cases. Le terme reste **case** (décision du 2026-11-15). Le défi : un espace de débat
qui nourrit l'enquête sans devenir un vote déguisé ni un champ de bataille.

### Principe (proposé)

**La discussion alimente l'instruction, elle ne la remplace pas.** Le verdict ne change
que par des preuves versées au case et par des objections auxquelles l'équipe a répondu,
jamais par le volume ou la tonalité des messages.

### Forme (proposée)

- **Un fil de discussion par case**, sur le site (et lisible ou alimentable par le MCP).
  Lecture publique pour les cases publiés ; pour les cases en instruction, cela dépend
  de la question ouverte n° 2. Connexion obligatoire pour écrire.
- **Messages typés** : question ; élément à charge ; élément à décharge ; objection de
  méthode ; demande de correction ; commentaire. Le type permet le tri et rend visible
  le débat sur les preuves, séparé des réactions.
- **Passerelle vers l'instruction** : un élément à charge ou à décharge sourcé peut être
  **versé au case** comme contribution (par son auteur ou par un vérificateur), et suit
  alors les règles de la méthode.
- **Pas de vote, pas de score public** : ordre chronologique, filtre par type. Un
  classement par popularité récompenserait le camp le plus nombreux, ce qu'on refuse
  pour les verdicts ; on le refuse aussi pour le débat.
- **Obligation de réponse** : chaque objection de méthode et chaque demande de correction
  reçoit une réponse motivée de l'équipe (acceptée, et le case est corrigé ; ou rejetée,
  avec la raison), comme une décision de justice doit répondre aux arguments des
  parties. Le case affiche les objections traitées et en attente.
- **Droit de réponse de l'auteur du post** : si son compte X est lié et vérifié, ses
  messages sont marqués comme tels et sa réponse est mise en évidence sur la page du
  case (à côté du verdict, pas dedans).

### Règles et modération (proposées)

- On discute de l'affirmation et des preuves ; aucune attaque contre l'auteur du post,
  les contributeurs ou l'équipe ; pas d'appel au camp.
- Règles publiées, sanctions graduées et publiques dans leur principe : message masqué
  (avec la raison), écriture suspendue, compte suspendu. Signalement par les
  utilisateurs.
- **Contre-pression** : quota de messages par compte et par jour ; mode lent sur un case
  très actif ; fermeture temporaire d'un fil submergé, sans fermer la voie des demandes
  de correction.
- Le forum Discord des cases reste l'espace de travail interne de l'équipe, sans
  recopie automatique (bruit et modération) ; l'équipe est notifiée des objections et
  demandes de correction.

### Technique (proposé, pour plus tard)

Table des messages (type, auteur, réponse à, statut de modération), événements de
publication et de modération, routes de l'API, outils MCP (lire un fil, écrire un
message typé). Dépend des comptes (connexion obligatoire).

## 6. Le serveur MCP (décidé : principe, connexion, quotas ; conception proposée)

### Ce que Jules a décidé

- Un serveur **MCP** pour que chacun puisse vérifier une information **avec son modèle
  préféré** (Claude, ChatGPT ou tout client compatible).
- Des outils **plus poussés pour l'équipe**, selon le rôle.
- **Connexion obligatoire** pour tout usage, **quotas par personne**.
- Exigence de qualité : un agent qui utilise le MCP doit être **nettement meilleur**
  qu'un modèle à qui l'on a seulement donné le tweet, grâce aux outils et à la méthode.

Avantage économique : le raisonnement (la partie chère) est fait par le modèle de
l'utilisateur, sur son abonnement. Seat 12A fournit les données, la méthode et les
contrôles, sans payer l'inférence et sans demander de carte bancaire.

### Ce qui rend l'agent meilleur (proposé)

| Apport | Pourquoi un modèle seul ne l'a pas |
|---|---|
| Lecture exacte du post (texte, post cité, fil, date) par l'API officielle | Les modèles lisent mal X |
| Découpage en affirmations et verdicts existants sur la même affirmation, y compris reformulée ou traduite, avec sa date d'apparition | Il repartirait de zéro |
| Données primaires de l'Atlas (INSEE, Eurostat, Banque mondiale, OCDE, FMI, droit), valeurs exactes et datées | Un modèle seul approxime ou invente les chiffres |
| Registre de fiabilité des sources, propriétaires des médias, sources officielles d'une entité | Il distingue mal source primaire et reprise |
| Méthode guidée (consignes du serveur, parcours « vérifier un post ») et critères d'objectivité | Il bâcle ou équilibre à tort |
| **Contrôle des citations** : chaque lien existe et contient le passage cité, règle des sources respectée, verdict dans l'échelle, note au format | Les citations inventées sont un défaut classique des modèles |
| Envoi du résultat comme contribution à un case, marquée « préparée avec une IA » | Le travail serait perdu |

Le gain doit être **mesuré** par un banc d'essai : mêmes affirmations, modèle avec et
sans MCP, notés sur la justesse du verdict, la validité des citations et l'usage de
sources primaires (réutiliser [factcheck/evaluation.md](factcheck/evaluation.md)).

### Outils par rôle (proposé)

| Rôle | Outils |
|---|---|
| Contributeur (tout compte) | Vérifier un post ; chercher dans les fact-checks ; lire un fact-check ; lire la méthode ; fiabilité d'une source ; badge d'un compte ; Atlas ; contrôle des citations ; demander un fact-check ; ajouter une preuve ou une contre-preuve ; proposer une note ; lire la discussion d'un case et y écrire un message typé |
| Vérificateur | + prendre un case, enregistrer l'instruction, proposer un verdict |
| Éditeur | + valider, rejeter, publier ; gérer la file ; badges, registre des sources, liste de suivi |

### Quotas (décidé : par personne ; valeurs à mesurer)

Comptés par jour et par compte, selon le rôle, réglables à chaud : lectures X d'un post
absent de la base (appel payant), contrôles de citations (téléchargements), requêtes à
l'Atlas, découpage par petit modèle hors cache, demandes et contributions (temps humain).
Les lectures dans notre base ont une simple limite de débit. L'utilisateur voit ce qu'il
lui reste ; un quota atteint est expliqué au modèle, pas une erreur muette.

### Garde-fous (proposé)

1. « Seat 12A a vérifié » et « aucun verdict Seat 12A » sont deux réponses distinctes ;
   la conclusion du modèle de l'utilisateur n'est jamais présentée comme un verdict de
   Seat 12A.
2. Toute contribution est rattachée à une personne, qui en reste responsable.
3. Le texte des posts et des pages est une donnée non fiable (injection de prompt),
   balisé comme tel.
4. Le contrôle des citations télécharge des URL arbitraires : protection SSRF, taille et
   délai bornés, cache, quota.
5. L'auteur du post est visible (il fait partie du post), avec une consigne de méthode :
   on juge l'affirmation, jamais la personne. La règle « nos modèles ne reçoivent jamais
   l'auteur » reste valable pour les modèles de Seat 12A.

### Technique (proposé)

- Monté dans **gate** comme sous-application `/mcp` (transport HTTP standard), chargé
  seulement s'il est activé (cible de RAM de gate) ; pas de nouveau processus.
- Passe par les mêmes cas d'usage que l'API : mêmes permissions, audit, événements.
- Authentification **OAuth**, partagée avec le site et l'extension ; l'équipe peut garder
  Discord comme fournisseur d'identité. La prise en charge des connecteurs OAuth par
  chaque client évolue vite : à vérifier dans la documentation officielle au moment de
  l'implémentation.

## 7. Ordre de réalisation (proposé)

1. Valider la méthodologie et les points ouverts ci-dessous.
2. **Simplifier** : désactiver par configuration ce qui part (vagues, juge systématique,
   niveaux…), puis supprimer le code en expand/contract. Gain de RAM attendu.
3. **Comptes et OAuth** (prérequis du MCP, puisque la connexion est obligatoire).
4. **MCP** : outils de lecture et de vérification, contrôle des citations, banc d'essai.
5. **Participation** : outils de contribution, rôles, file unique, **discussions des
   cases**, puis outils des éditeurs.

Ce qui reste : gate, hangar, intercom, cases, badges, extension, notes manuelles (qui
deviennent le circuit principal), Atlas et registre des sources (outils de recherche
pour les humains et le MCP), découpage et regroupement par petits modèles.

## 8. Questions ouvertes

1. **Inscription des contributeurs** : compte X, Discord, e-mail ? C'est la plus urgente :
   elle conditionne les comptes, l'OAuth du MCP et la résistance aux comptes multiples
   (une inscription par simple e-mail permet de multiplier les quotas).
2. **Cases en instruction** publics (transparence maximale, risque de voir citer un
   brouillon) ou visibles seulement une fois publiés ?
3. **Échelle à quatre verdicts** (suppression de « plutôt vrai ») ?
4. **Modération de contenus X** : toujours dans le périmètre, ou concentration sur le
   fact-check ? (Indépendant de la modération des discussions, qui est nécessaire
   dans tous les cas.)
