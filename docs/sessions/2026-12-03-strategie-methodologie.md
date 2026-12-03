# 2026-12-03 — Nouvelle stratégie et méthodologie

## Objectif

Jules veut changer en profondeur la stratégie de Seat 12A :

- l'IA coûte trop cher pour juger chaque affirmation, et faire payer les utilisateurs
  est exclu (personne ne paierait, et c'est incompatible avec la posture du projet) ;
- le jugement revient à l'humain ; un grand modèle seulement sur demande, jamais
  systématiquement ; les petits modèles gardent le découpage des affirmations, le
  regroupement et la traduction ;
- suppression du système de vagues, simplification forte (les niveaux N0–N4 sont
  incompréhensibles au quotidien) ;
- une méthodologie simple et claire, une participation réellement ouverte, mais un
  système différent des Community Notes ;
- un serveur MCP : les utilisateurs vérifient une information avec leur propre modèle
  (qui paie donc l'inférence), l'équipe a des outils avancés selon son rôle ; connexion
  obligatoire et quotas par personne ; le MCP doit rendre l'agent nettement meilleur
  qu'un modèle à qui l'on donne seulement le tweet.

Demande de la fin de session : un document de méthodologie fondé sur des études, avec un
traitement du problème de la note exacte mais orientée (une seule facette).

## Réalisé

- `docs/methodologie.md` (proposition, à valider) : principes, ce qu'on vérifie ou non,
  sept étapes, échelle à quatre verdicts avec règles de décision, règles des notes,
  contrôle d'orientation en six tests (problème de la facette), sélection, participation
  ouverte, trois zones (établi, débattu, valeurs), corrections, synthèse des études et
  leurs limites.
- Deuxième passe, à la demande de Jules : principe d'instruction **à charge et à
  décharge** (article 81 du code de procédure pénale) dans les principes et l'étape 4 ;
  section 11 sur les méthodes des professionnels (juge d'instruction, rapport Outreau,
  règle ABC de la police britannique, vision tunnel, hypothèses concurrentes, ICD 203,
  démasquage séquentiel, discipline de vérification, Bellingcat, pré-mortem) et
  vocabulaire fixe de l'incertitude.
- `docs/strategie.md` : toute la discussion sur la stratégie (rôle de l'IA, différence
  avec les Community Notes, rôles, file, MCP, quotas, garde-fous, ordre de réalisation),
  en séparant ce qui est décidé de ce qui est proposé.
- `docs/decisions.md` : section du 2026-12-03 (décidé par Jules, proposé, questions
  ouvertes).
- Bandeau de renvoi vers la stratégie dans `roadmap.md`, `factcheck/README.md`,
  `factcheck/niveaux.md` et `factcheck/vagues.md`.
- Discussions sur les cases (décision de Jules) : section 5 de `strategie.md`, ligne
  dans `decisions.md`, renvoi dans la section 8 de `methodologie.md`. Vocabulaire
  corrigé : « case » partout (et non « dossier »), comme décidé le 2026-11-15.
- Comptes, rôles et permissions (décision de Jules : un seul type de compte, une seule
  API, rôles comme sur Discord, permissions personnelles à trois états) : section 5 de
  `strategie.md`, lignes dans `decisions.md`. Ajout : permissions de contournement de la
  hiérarchie (décision de Jules) et leurs limites proposées ; catalogue des permissions
  (noms actuels repris, ajouts, renommages, retraits) ; abandon de `staff_members` sans
  reprise de données (Jules est le seul membre) ; `users:manage` et `ops:execute` ;
  permissions critiques derrière une session sécurisée à double authentification ;
  journalisation de toutes les actions (décision de Jules).
- `docs/plan-refonte.md` : plan d'implémentation en six sessions (simplification ;
  comptes, rôles, permissions, journal ; connexion et session sécurisée ; circuit des
  cases ; discussions ; MCP).
- `docs/README.md` : pages ajoutées au sommaire.
- Aucun changement de code.

## Décisions

Reportées dans `docs/decisions.md` (section du 2026-12-03), en deux tableaux : ce que
Jules a décidé (humain juge, grands modèles sur demande seulement, petits modèles pour
découpage, regroupement et traduction, fin des vagues, simplification, méthode unique à
charge et à décharge, participation ouverte différente des Community Notes, MCP avec
connexion obligatoire et quotas par personne) et ce qui reste proposé. Propositions
principales :

- La communauté instruit, l'équipe tranche selon une méthode publique ; un verdict vaut
  pour toutes les reprises d'une même affirmation.
- Trois rôles (contributeur, vérificateur, éditeur), une file unique triée par un score
  aveugle à l'auteur, quatre statuts de case.
- MCP monté dans gate (`/mcp`), connexion OAuth obligatoire, quotas par compte sur ce qui
  coûte (lectures X, contrôle des citations, Atlas, petit modèle, demandes) ; outils qui
  apportent ce que le modèle n'a pas : lecture exacte du post, verdicts existants,
  données primaires de l'Atlas, registre des sources, méthode guidée, contrôle des
  citations ; gain à mesurer par un banc d'essai avec et sans MCP.
- Simplification du code en deux temps : désactiver par configuration, puis supprimer en
  expand/contract.

## Vérifications

- Recherche web sur les études citées (résumés et notices, pas toujours les articles
  complets) ; les limites sont écrites dans le document.
- Pas de code modifié : ni tests, ni lint, ni migration.

## Points ouverts / suite

Questions posées à Jules :

1. Inscription des contributeurs (compte X, Discord, e-mail) : conditionne les comptes,
   l'OAuth du MCP et la résistance aux comptes multiples.
2. ~~Cases en instruction publics ou non~~ : tranché, visibles par défaut via une
   permission du rôle de base, décochable ; aucune permission codée en dur pour les
   personnes.
3. Échelle à quatre verdicts (suppression de « plutôt vrai »).
4. Modération de contenus X : dans le périmètre ou non.
5. Portée de `ops:execute` (console limitée recommandée, exécution arbitraire laissée à
   Railway).

Ensuite : session 1 de `docs/plan-refonte.md` (simplification). Avant cela : valider la
méthodologie, écrire la stratégie et la page MCP, reporter les
décisions, puis planifier la simplification du code.
