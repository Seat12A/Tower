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

Le grand modèle sur demande prend surtout la forme du **MCP** (section 7) : c'est le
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
- quatre verdicts : Exact, Trompeur, Faux, Invérifiable (choisis le 2026-12-03, Jules
  ayant délégué ce choix) ;
- **le contexte**, second axe indépendant du verdict (aucun, utile, nécessaire, avec un
  type dans une liste fermée), gardé à la demande de Jules ;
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

- **Trois rôles de départ** (de simples rôles au sens de la section 5, créés par défaut
  et modifiables comme les autres) :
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

## 5. Comptes, rôles et permissions (décidé ; détails proposés)

### Ce que Jules a décidé

- **Plus de distinction entre l'équipe et les utilisateurs** dans la base : tout le monde
  a un compte du même type, et toutes les actions (y compris sur les cases) passent par
  **la même API**.
- **On garde le système de permissions.** N'importe qui peut recevoir une permission, si
  une personne qui a le droit de gérer les permissions la lui donne.
- **Des rôles comme sur Discord** : les personnes qui ont la permission de gérer les
  rôles peuvent, depuis l'interface, **créer des rôles**, leur **attribuer des
  permissions** et y **ajouter des personnes**.
- **Des permissions personnelles** : les mêmes permissions que pour les rôles, mais
  attribuées à une seule personne, sans créer de rôle pour elle.
- Les permissions personnelles (et elles seules) ont **trois états**, comme les
  dérogations d'un salon Discord (coche rouge, barre oblique, coche verte) :

| État (nom proposé) | Valeur d'API | Effet |
|---|---|---|
| **Refusée** | `deny` | La personne ne l'a pas, **même si un de ses rôles la donne** |
| **Héritée** | (aucune ligne) | État par défaut : la personne l'a si un de ses rôles la donne |
| **Accordée** | `allow` | La personne l'a, même si aucun de ses rôles ne la donne |

Exemple de Jules : un membre du rôle « Staff » abuse de la permission d'exclure des
gens. On lui met « Refusée » sur cette permission : il garde le rôle et tout le reste.

### Règle de calcul (proposée)

> Permissions effectives = (permissions de tous ses rôles ∪ ses permissions « Accordée »)
> − ses permissions « Refusée ».

Le refus personnel l'emporte toujours. Comme une permission personnelle n'a qu'un état à
la fois, il n'y a jamais de conflit à arbitrer.

### Détails proposés

- **Aucune permission codée en dur pour les personnes** (décidé par Jules) : même les
  permissions les plus banales (lire un case, écrire dans une discussion…) viennent d'un
  rôle et doivent pouvoir être **décochées**. Seuls les propriétaires et les acteurs qui ne
  sont pas des personnes (services, extension, organisations) gardent des droits fixes.
- **Rôle de base, comme `@everyone`** : un rôle que tout compte connecté a d'office ; il
  porte les permissions banales et celles du contributeur (section 4), toutes
  décochables.
- **Rôle « Visiteurs »** (proposé) : le même principe pour les personnes non connectées,
  modifiable aussi, mais limité aux permissions de lecture (et aux demandes et
  signalements de badges, déjà ouverts aux anonymes) : sans compte, aucune écriture ne
  peut être rattachée à une personne.
- **Hiérarchie, comme sur Discord** : les rôles sont ordonnés. On ne gère que les rôles
  **strictement en dessous** de son rôle le plus haut, et que les personnes dont le rôle
  le plus haut est strictement en dessous du sien. Cette vérification, aujourd'hui faite
  par le bot à partir des rôles Discord, passe dans **gate**, seule autorité.
- **Permissions de contournement** (décidé par Jules) : certaines permissions permettent
  de passer outre la hiérarchie. Proposition :

  | Permission (nom provisoire) | Effet | Limite proposée |
  |---|---|---|
  | `permissions:manage_self` (existe déjà) | Modifier ses propres rôles et permissions personnelles | Anti-escalade : on ne s'ajoute que ce qu'on détient déjà (utile pour s'attribuer un rôle, se retirer une permission, ou agir sur soi au même titre que sur un autre) |
  | `hierarchy:bypass` | Agir sur des rôles et des personnes de rang égal ou supérieur au sien | Jamais sur les propriétaires ; l'anti-escalade s'applique toujours |

  Ce sont des **permissions critiques** (voir « Permissions critiques et session
  sécurisée ») : signalées comme telles dans l'interface, utilisables seulement en
  session sécurisée, chaque usage journalisé et notifié aux propriétaires, et elles se
  refusent comme les autres (« Refusée »).
- **Pas de contournement de l'anti-escalade, sauf pour les propriétaires** (validé par
  Jules le 2026-12-03) :
  une permission qui permettrait de donner ce qu'on n'a pas, combinée à
  `permissions:manage_self`, équivaudrait à tout pouvoir. Ce pouvoir reste celui des
  propriétaires. Pour la même raison, pas de permission « Administrateur » qui ignorerait
  les refus : un « Refusée » est toujours respecté, sauf chez un propriétaire.
- **Anti-escalade conservée** : on ne peut donner, refuser ou retirer que des permissions
  qu'on détient soi-même (règle actuelle, `TWR-STF-006`), que ce soit sur un rôle ou sur
  une personne.
- **Propriétaires intouchables** : les administrateurs codés en dur
  (`TOWER_ADMIN_DISCORD_IDS`) deviennent les propriétaires, comme le propriétaire d'un
  serveur Discord : toutes les permissions, aucun refus possible, au-dessus de tout rôle.
  Cela évite qu'une erreur de configuration verrouille tout le monde dehors.
- **Permissions non attribuables conservées** (celles des services, de l'extension, des
  organisations).
- **Rôle affiché publiquement ou non**, au choix, comme l'option Discord d'affichage
  séparé : utile pour qu'un message d'éditeur dans une discussion soit reconnaissable,
  et pour que les verdicts soient signés par des personnes identifiées.
- **Audit** : chaque création de rôle, changement de permissions et attribution est
  journalisé et publie un événement, comme aujourd'hui.
- **Rôles Seat 12A distincts des rôles du serveur Discord** : pas de synchronisation
  automatique au départ. Le bot reste un client de gate qui agit au nom du compte lié à
  l'ID Discord (jeton du bot ∩ permissions de la personne, comme aujourd'hui).
- **Nouvelles permissions à prévoir** : gestion des rôles, suspension et exclusion de
  comptes, modération des discussions, réponse aux objections, etc.

### Catalogue des permissions (proposé)

Jules a décidé de **reprendre les noms des permissions actuelles**, en ajoutant ou
modifiant ce qui est nécessaire. Les anciens noms modifiés restent acceptés en lecture
pendant la transition (comme `dossiers:*` aujourd'hui, via `to_permission`).

Rôles de départ : **B** = rôle de base (tout compte connecté, le contributeur),
**V** = vérificateur, **É** = éditeur (qui a aussi tout ce qu'a V), **—** = dans aucun
rôle de départ (à attribuer explicitement), **Vis.** = aussi dans le rôle « Visiteurs »,
**NA** = non attribuable (acteurs qui ne sont pas des personnes). Tout ce qui est dans un
rôle de départ se décoche.

#### Cases et fact-check

| Permission | Statut | Rôle | Effet |
|---|---|---|---|
| `cases:read_public` | gardée, **devient attribuable** | B, Vis. | Lire les cases publiés |
| `cases:read` | gardée, **élargie** | B, Vis. | Lire les cases en instruction (décidé : visibles par défaut, décochable) |
| `cases:create` | gardée, **élargie** | B | Ouvrir un case, c'est-à-dire demander un fact-check (avec quota) |
| `cases:contribute` | **nouvelle** | B | Verser un élément à charge ou à décharge, proposer une note |
| `cases:review` | gardée | V | Prendre un case, l'instruire, proposer un verdict, relire celui d'un autre (avis favorable) |
| `cases:respond` | **nouvelle** | V | Répondre officiellement aux objections de méthode et demandes de correction |
| `cases:decide` | gardée | É | Valider ou rejeter un verdict, corriger un case publié |
| `cases:publish` | gardée | É | Marquer comme publié sur X (lien de la publication) |
| `queue:manage` | **nouvelle**, remplace `levels:override` | É | Avancer, reculer ou retirer un case de la file, avec un motif journalisé |
| `factcheck:ai_request` | **renommée** (ancien `factcheck:request`) | É | Lancer une enquête par un grand modèle sur un case (coûteux, budget) |
| `claim_groups:manage` | gardée | É | Fusionner ou scinder des groupes d'affirmations |
| `reference_facts:write` | gardée | V | Créer une fiche de référence |
| `reference_facts:validate` | gardée | É | Valider les fiches et les bandes de valeurs |

#### Discussions

| Permission | Statut | Rôle | Effet |
|---|---|---|---|
| `discussions:read` | **nouvelle** | B, Vis. | Lire les discussions des cases |
| `discussions:post` | **nouvelle** | B | Écrire un message typé dans la discussion d'un case |
| `discussions:moderate` | **nouvelle** | É | Masquer un message (avec motif), mode lent, fermer un fil |

#### Comptes, rôles et permissions

| Permission | Statut | Rôle | Effet |
|---|---|---|---|
| `users:read` | **renommée** (ancien `staff:read`) | É | Voir les comptes, leurs rôles et leurs permissions |
| `users:restrict` | **nouvelle** | É | Suspendre temporairement l'écriture d'un compte (discussions, contributions) |
| `users:manage` | **nouvelle** | — | Gérer un compte : modifier son profil, ses comptes liés (X, Discord), révoquer ses sessions, réinitialiser sa double authentification, le supprimer (**critique**) |
| `users:ban` | **nouvelle** | — | Exclure un compte de la plateforme (**critique**) |
| `roles:manage` | **nouvelle**, remplace `staff:manage` (**critique**) | — | Créer, modifier, ordonner, supprimer des rôles ; leur attribuer des permissions ; y ajouter ou retirer des personnes |
| `permissions:manage_others` | gardée (**critique**) | — | Modifier les permissions personnelles des autres |
| `permissions:manage_self` | gardée (**critique**) | — | Modifier ses propres rôles et permissions personnelles |
| `hierarchy:bypass` | **nouvelle** (**critique**) | — | Agir sur des rangs égaux ou supérieurs, jamais sur les propriétaires |

#### Sources, surveillance, badges

| Permission | Statut | Rôle | Effet |
|---|---|---|---|
| `registry:read` | gardée, **élargie** | B, Vis. | Lire le registre de fiabilité des sources (public par transparence) |
| `registry:write` | gardée | É | Modifier le registre |
| `watchlist:read` | gardée | V | Lire la liste des comptes suivis |
| `watchlist:write` | gardée | É | Modifier la liste des comptes suivis |
| `badges:read_public`, `badges:submit` | gardées, **deviennent attribuables** | B, Vis. | Lookup des badges, demandes et signalements |
| `badges:read` | gardée | V | Historique, demandes, signalements, affiliations |
| `badges:manage` | gardée | É | Attribuer, retirer, bloquer, affilier, décider |
| `badges:org_manage` | gardée | NA (organisations) | Une organisation gère ses affiliés |

#### Exploitation

| Permission | Statut | Rôle | Effet |
|---|---|---|---|
| `usage:read` | gardée, **élargie** | É | Budgets, allocation gratuite et consommation des quotas |
| `quotas:manage` | **nouvelle**, remplace `profiles:manage` (**critique**) | — | Régler les quotas par rôle et les budgets |
| `errors:read`, `errors:manage` | gardées | — | Erreurs et incidents |
| `audit:read` | **nouvelle** (**critique**) | — | Consulter le journal des actions (il révèle l'activité de chaque compte) |
| `ops:execute` | **nouvelle** (demandée par Jules) | — | Exécuter du code ou des requêtes à distance sur la base et les services (**critique**, portée à valider : voir « Permissions critiques ») |
| `content:ingest`, `events:read` | gardées | NA (services) | Extension et radar ; flux d'événements des services |

#### Retirées (avec la fin des niveaux et des profils)

`profiles:read`, `profiles:manage` (remplacée par `quotas:manage`), `levels:override`
(remplacée par `queue:manage`), `staff:manage` (remplacée par `roles:manage`). Marquées
dépréciées d'abord, retirées ensuite (expand/contract).

### Permissions critiques et session sécurisée

#### Ce que Jules a décidé

- Les permissions **critiques** doivent être protégées au plus haut niveau.
- Une connexion normale **ne donne pas accès** aux permissions critiques, même à qui les
  détient. Il faut ouvrir une **session sécurisée**, qui demande une double
  authentification (clé de sécurité, code temporaire qui change).
- La session sécurisée **expire quand on ferme la fenêtre**.
- Une permission pour les développeurs permet d'**exécuter du code à distance** sur la
  base et les services (`ops:execute`, critique).

Note d'honnêteté : aucun système n'est « impossible à craquer ». L'objectif réaliste est
qu'une attaque exige **à la fois** le compte, le facteur physique (clé de sécurité) et une
fenêtre ouverte à ce moment-là, et que les dégâts possibles restent limités et visibles.

#### Liste des permissions critiques (proposée)

`roles:manage`, `permissions:manage_others`, `permissions:manage_self`,
`hierarchy:bypass`, `users:manage`, `users:ban`, `quotas:manage`, `ops:execute`,
`audit:read`. La liste
est fixée dans le code (un rôle ne peut pas rendre une permission critique « banale »).

#### Fonctionnement de la session sécurisée (proposé)

| Point | Règle |
|---|---|
| Ouverture | Bouton « Ouvrir une session sécurisée » ; demande le second facteur, même si l'on vient de se connecter |
| Facteurs | **Clé de sécurité ou clé d'accès (WebAuthn)** : résiste au hameçonnage, car liée au domaine du site. **Code temporaire (TOTP)** accepté pour les permissions critiques sauf `ops:execute`, qui exige une clé de sécurité. Pas de SMS ni d'e-mail comme second facteur (interceptables) |
| Séparation | La session sécurisée est un **second jeton**, distinct de la session normale, conservé côté serveur (révocable à tout moment), dans un cookie `HttpOnly`, `Secure`, `SameSite=Strict`, sans durée (cookie de session) |
| Fin à la fermeture de la fenêtre | Un cookie de session ne suffit pas : les navigateurs le restaurent quand on rouvre avec « reprendre là où j'en étais ». La fenêtre ouverte envoie donc un **signal de présence** régulier ; sans signal pendant une minute ou deux, le serveur révoque la session. S'ajoutent une expiration après une courte inactivité et une durée maximale absolue |
| Actions les plus graves | Nouvelle confirmation par la clé **à chaque action** pour `ops:execute`, `users:ban` et la suppression d'un compte |
| Canaux | **Jamais par le MCP ni par le bot Discord** : un agent d'IA exposé à l'injection de prompt ne doit pas pouvoir utiliser une permission critique, et Discord ne permet pas la clé de sécurité. Les permissions critiques ne s'utilisent que depuis l'interface web |
| Alertes | Chaque ouverture de session sécurisée et chaque action critique sont notifiées aux propriétaires (et à la personne elle-même), avec l'appareil et l'heure |
| Journal | Journal des actions critiques en **ajout seul** (aucune modification ni suppression, chaînage des entrées par empreinte pour détecter une altération) |
| Second facteur lui-même | Ajouter ou retirer une clé exige une session sécurisée ; codes de secours à usage unique, donnés une fois ; limitation stricte des essais |
| Propriétaires | Soumis aux mêmes règles de session sécurisée : être propriétaire ne dispense pas de la double authentification |

#### `ops:execute` : tous les droits (décidé par Jules)

Jules a choisi l'exécution **complète** : code et requêtes arbitraires sur la base et les
services, depuis l'application. Le risque reste celui décrit plus haut (une compromission
réussie donne tout) ; la conception doit donc rendre cette compromission aussi difficile
que possible et la limiter à un seul endroit. Proposition :

1. **Un exécuteur séparé, seul à détenir les accès élevés** : un service hangar `ops` sur
   un réplica dédié, avec ses propres secrets (accès privilégié à la base, jeton de l'API
   Railway). Gate et les autres réplicas gardent des droits minimaux et ne peuvent rien
   exécuter eux-mêmes.
2. **Chaque commande est signée par la clé de sécurité** : le défi WebAuthn contient
   l'empreinte de la commande exacte, avec un nonce et une heure. L'exécuteur vérifie
   **lui-même** la signature avec la clé publique enregistrée du compte, et la permission
   en base. Résultat : même un gate entièrement compromis ne peut pas fabriquer une
   commande valide sans la clé physique. Clé de sécurité obligatoire (pas de TOTP).
3. **Usage unique et validité courte** (de l'ordre d'une minute) : une commande signée ne
   peut pas être rejouée.
4. **Écritures en deux temps** : une commande qui modifie des données s'exécute d'abord
   dans une transaction annulée qui montre son effet ; la validation demande une seconde
   signature.
5. **Quatre yeux** dès que deux personnes détiennent la permission : la seconde signe
   aussi. Tant que Jules est seul, sa signature suffit.
6. **Journal et alerte** : commande, signataires et résultat (tronqué) en ajout seul,
   alerte immédiate aux propriétaires.

Limite honnête : si l'ordinateur de la personne est lui-même compromis au moment où elle
signe, l'attaquant peut lui faire signer autre chose que ce qu'elle croit. L'affichage
clair de la commande avant signature réduit ce risque sans l'annuler.

### Connexion et méthodes de connexion (décidé par Jules ; détails proposés)

Les personnes **choisissent** comment s'inscrire, parmi plusieurs méthodes, puis peuvent
**lier d'autres méthodes** à leur compte (autres réseaux sociaux ou services).

Détails proposés :

- **Méthodes de départ** : X, Discord, Google, Apple, GitHub, e-mail (lien de connexion,
  adresse vérifiée) et clé d'accès. La liste est extensible.
- **Données minimales** : on ne demande à chaque fournisseur que l'identifiant et le
  strict nécessaire (jamais l'accès aux posts ou aux messages). Une identité externe est
  stockée par son **ID** chez le fournisseur, jamais par pseudo.
- **Liaison** : lier ou retirer une méthode exige une connexion récente ; une identité
  externe ne peut être liée qu'à un seul compte ; impossible de retirer la dernière
  méthode.
- **Comptes multiples** : laisser le choix rend plus facile la création de comptes en
  série pour multiplier les quotas. Parade : quotas plus bas pour un compte récent, qui
  montent avec l'ancienneté, les contributions acceptées et la liaison d'une méthode
  difficile à créer en masse (X ou Discord anciens, par exemple) ; limitation des
  inscriptions par adresse IP ; refus des adresses e-mail jetables.
- **Compte X lié** : sert aussi au droit de réponse de l'auteur d'un post (section 6).

### Journal des actions

#### Ce que Jules a décidé

**Toutes les actions sont journalisées, même les plus petites.**

#### Mise en œuvre (proposée)

- **Ce qui est journalisé** :
  - toute écriture, quelle qu'elle soit (un message de discussion, une réaction de
    relecture, un changement de rôle, une demande de fact-check…), par une personne, un
    service ou le système ;
  - toute action faite en session sécurisée, **lectures comprises** (consultation d'un
    compte, requête SQL de la console) ;
  - les lectures sensibles hors session sécurisée (données personnelles d'un compte) ;
  - les **tentatives refusées** (permission manquante, second facteur faux) : c'est souvent
    le premier signe d'une attaque.
- **Ce qui ne l'est pas, par personne** (proposé) : la simple consultation des pages
  publiques. La journaliser compte par compte créerait un historique de navigation de
  chaque utilisateur, contraire à la minimisation des données (RGPD) et à la règle « rien
  sur l'utilisateur » ; on garde des compteurs agrégés.
- **Contenu d'une entrée** : qui (compte, ou service, ou système), par quel canal (site,
  bot, MCP, CLI, job), quelle action (code stable), sur quoi, l'état avant et après (ou
  la différence), le motif quand il y en a un, l'identifiant de la requête, la date.
  Jamais de secret (jeton, code, mot de passe).
- **Écrit dans la même transaction** que l'action, par le cas d'usage (prolongement de la
  règle d'architecture n° 2) : pas d'action sans entrée, pas d'entrée sans action.
- **Impossible à modifier, techniquement** : le rôle PostgreSQL de l'application n'a que
  le droit d'**insérer** dans la table du journal (ni modification ni suppression). Les
  entrées des actions critiques sont chaînées par empreinte, ce qui rend visible toute
  altération faite directement en base.
- **Consultation** : un « journal des actions » filtrable, comme celui de Discord, avec la
  permission critique `audit:read`. Chacun peut voir **ses propres** actions.
- **Volume et durée** : table partitionnée par mois ; durée de conservation à fixer (les
  données personnelles ne se gardent pas indéfiniment), plus longue pour les actions
  critiques. L'adresse IP n'est conservée que pour les actions critiques et les
  tentatives refusées, avec une durée courte.
- **Remplace les journaux dispersés** : `case_events` et les autres historiques actuels
  sont repris dans ce journal unique au fil de la refonte (expand/contract).

### Passage depuis l'existant (décidé : pas de reprise des membres)

Jules est aujourd'hui le seul membre de l'équipe : **la table `staff_members` est
abandonnée sans reprise de données**. Jules reste propriétaire au titre de
`TOWER_ADMIN_DISCORD_IDS` (à vérifier dans la configuration Railway), sans avoir besoin
d'un rôle. Ordre proposé, pour respecter la règle expand/contract (la migration tourne
avant le nouveau code, donc l'ancien code lit encore la table pendant le déploiement) :

1. Créer les comptes, les rôles, les attributions et les permissions personnelles.
2. Basculer gate et le bot sur le nouveau calcul ; plus aucun code ne lit `staff_members`.
3. Supprimer `staff_members` dans une migration du déploiement suivant.

## 6. Les discussions sur les cases (décidé : principe ; forme proposée)

Jules a décidé d'intégrer des **discussions** pour que les gens puissent débattre des
cases. Le terme reste **case** (décision du 2026-11-15). Le défi : un espace de débat
qui nourrit l'enquête sans devenir un vote déguisé ni un champ de bataille.

### Principe (proposé)

**La discussion alimente l'instruction, elle ne la remplace pas.** Le verdict ne change
que par des preuves versées au case et par des objections auxquelles l'équipe a répondu,
jamais par le volume ou la tonalité des messages.

### Forme (proposée)

- **Un fil de discussion par case**, sur le site (et lisible ou alimentable par le MCP).
  Lecture ouverte par défaut, y compris pour les cases en instruction (permissions
  `discussions:read` et `cases:read`, décochables). Connexion obligatoire pour écrire.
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

## 7. Le serveur MCP (décidé : principe, connexion, quotas ; conception proposée)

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

Les outils visibles dépendent des **permissions effectives** du compte (section 5) ; le
tableau ci-dessous suppose les trois rôles de départ.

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

## 8. Ordre de réalisation (proposé)

Six sessions, détaillées dans [plan-refonte.md](plan-refonte.md) : simplification ;
comptes, rôles, permissions et journal ; connexion et session sécurisée ; nouveau circuit
des cases ; discussions ; MCP.

Ce qui reste : gate, hangar, intercom, cases, badges, extension, notes manuelles (qui
deviennent le circuit principal), Atlas et registre des sources (outils de recherche
pour les humains et le MCP), découpage et regroupement par petits modèles.

## 9. Questions tranchées le 2026-12-03

1. **Inscription** : au choix parmi plusieurs méthodes, puis liaison d'autres méthodes
   (section 5, « Connexion et méthodes de connexion »).
2. **Cases en instruction** : visibles par défaut via une permission du rôle de base,
   décochable ; bandeau « En instruction, pas un verdict » et verdict proposé masqué
   avant validation (proposé).
3. **Échelle** : quatre verdicts, choisis par Claude à la demande de Jules, **plus le
   contexte** comme second axe (demande de Jules).
4. **Modération de contenus X** : hors périmètre pour l'instant ; le type de case
   `moderation` est retiré en session 1. La modération des discussions reste nécessaire.
5. **`ops:execute`** : tous les droits, avec un exécuteur séparé et des commandes signées
   par clé de sécurité (section 5).

Les autres propositions de cette page (hiérarchie, propriétaires, rôle « Visiteurs »,
pas de synchronisation avec les rôles Discord, catalogue des permissions, journal sans
historique de navigation) sont **adoptées faute d'objection** et restent modifiables.
