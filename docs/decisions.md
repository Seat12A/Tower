# Journal des décisions

Format : date, décision, raison. Les décisions écartées sont conservées pour ne pas
rouvrir les mêmes débats.

## Produit et données

| Date | Décision | Raison |
|---|---|---|
| 2026-11 | Aucune publication automatique sur X : le bot notifie, l'équipe publie et colle le lien | Contrôle éditorial humain, traçabilité |
| 2026-11 | Copie du post X stockée à l'ouverture d'un case | Les posts peuvent être modifiés ou supprimés |
| 2026-11 | Deux sources de surveillance : extension « bridée » et API officielle de X sur comptes ciblés | Coût maîtrisé, conformité |
| 2026-11 | Données de l'extension non fiables par défaut ; relecture via l'API X avant ouverture de case (une lecture par case) | Résistance aux signalements coordonnés |
| 2026-11 | Liste des comptes politiques surveillés équilibrée sur tout le spectre, idéalement publique | Neutralité mesurable |

### Écartées

| Option | Raison du rejet |
|---|---|
| Comptes X automatisés pour lire les posts (scraping) | Interdit par les conditions d'X ; dommages-intérêts forfaitaires (15 000 par million de posts au-delà d'un million en 24 h) |
| Extension qui collecte tout ce que voit l'utilisateur | Responsabilité comme facilitateur, RGPD, règles du Chrome Web Store |

## Architecture (socle, 2026-11-10)

| Décision | Raison |
|---|---|
| Monolithe modulaire, une image, N processus (gate, hangar, radar, intercom) | Une seule base de code, déploiement simple, scalabilité par processus |
| PostgreSQL comme seule infrastructure (données, file, bus, verrous) | Moins de pièces, transactions communes ; Redis seulement sur mesure |
| Outbox transactionnelle + LISTEN/NOTIFY, lecture par `(xid, id)` | Pas d'événement perdu ni fantôme, pas de trou de lecture |
| File de jobs maison (`SKIP LOCKED`, bail, reaper) plutôt que Celery/Arq | Zéro dépendance, transactionnelle avec les données, assez rapide pour nos volumes |
| SQLAlchemy 2 asynchrone (asyncpg) | Cohérent avec FastAPI et discord.py, un processus asyncio par réplica |
| Le bot passe par gate, jamais par la base ; il reçoit les événements en SSE | Un seul point d'autorisation ; SSE plus simple qu'un WebSocket, reprise native |
| Permissions vérifiées dans les cas d'usage, staff = rôles ∩ scopes du service | Défense en profondeur |
| Codes d'erreur stables `TWR-*` et stockage agrégé par empreinte | Diagnostic rapide, table petite, alertes sans spam |
| Logs JSON sur une ligne, stdout uniquement | Format attendu par Railway |
| Statuts en TEXT + CHECK, IDs X en BIGINT exposés en chaînes | Migrations simples ; précision JavaScript |
| Imports paresseux par processus, pools SQL petits, uvloop | Railway facture la RAM |

### Écartées

| Option | Raison du rejet |
|---|---|
| Redis dès le départ | Pièce de plus sans besoin mesuré |
| Enums PostgreSQL | `ALTER TYPE` pénible dans les migrations |
| Plusieurs workers uvicorn par conteneur | RAM multipliée ; on scale en réplicas |
| Accès direct du bot à la base | Contournerait l'autorisation et l'audit |

## Fact-check automatisé (plan Fable du 2026-11-10, résumé)

Voir [roadmap.md](roadmap.md). Principes retenus : on vérifie des **affirmations**,
pas des posts ; cascade E0 à E8 ; signature structurée à sept champs pour réutiliser
un verdict ; fiches de référence (cache de faits) ; collecte hors modèle et juge sans
outil ; verdict aveugle (le juge ne voit ni l'auteur, ni son bord, ni l'engagement) ;
aucun verdict sans sources ; profils Masse, Viral, Ciblé, Critique, versionnés en
base et modifiables à chaud ; budgets avec dégradation. Le goulot est le temps de
relecture humaine.

## Fact-check : plan d'implémentation (2026-11-10, proposé, à valider par Jules)

Détail et justification : [factcheck/](factcheck/README.md). Ces décisions orientent
l'implémentation ; celles qui dépendent d'une réponse de Jules sont signalées.

| Décision | Raison |
|---|---|
| Routage des modèles par **rôle**, table versionnée en base (`llm_routes`) ; le code ne nomme jamais un modèle | Changer de modèle ou de fournisseur sans déploiement ; rejouabilité |
| OpenAI pour les petits rôles (extraction, arbitrage, vérification légère, requêtes) et le contradicteur ; Anthropic pour le cadrage, le jugement, la rédaction et l'audit | Tokens gratuits OpenAI ; raisonnement Anthropic ; juge et contradicteur de fournisseurs différents (erreurs décorrélées, pas d'auto-préférence) |
| Comptage de l'allocation gratuite OpenAI et bascule avant dépassement ; repli payant pour chaque rôle | Une requête qui dépasse l'allocation est facturée en entier ; le programme peut s'arrêter |
| Seules des données publiques, mentions pseudonymisées, vont vers une organisation OpenAI avec partage (**dépend de la validation juridique**) | Les données partagées peuvent servir à l'entraînement d'OpenAI |
| Embeddings par API (`text-embedding-3-small`, 512 dimensions, `halfvec`), pas de modèle local | Moins de 1 $/mois contre 20 à 25 $/mois de RAM Railway pour un modèle local |
| Aucun numpy, pandas, lxml ni modèle local dans les chemins de production ; calculs vectoriels dans PostgreSQL ; classifieur en Python pur | RAM |
| Cinq niveaux de traitement N0 à N4, clé unique de tous les réglages, avec promotion et rétrogradation | Puissance de calcul proportionnée à la portée et au rôle public |
| Le niveau peut dépendre du **rôle public** de l'auteur, jamais de son bord ; le juge ne voit ni le niveau ni l'auteur | Neutralité (règle 10) ; à confirmer par Fable |
| Atlas : sources intégrées interrogées avant la recherche web (fiches, ClaimReview, Wikidata, statistiques, droit, Wikipédia, actualité, puis web) | Coût ; fiabilité (le contexte curé surpasse la recherche web) |
| Wikipédia comme source tertiaire : révision figée, contrôle « revert risk », suivi des références vers les sources primaires | Vandalisme, fiabilité |
| Droit : miroir local LEGI des codes prioritaires français avec dates de vigueur ; adaptateurs à la demande pour l'UE, la Suisse, le Canada et les autres pays | Pas de base mondiale unique ; accès sans recherche web |
| Étage de **cadrage** (E6) avant la collecte | Prendre du recul : définitions, période, sous-entendus, principe de charité |
| Deux axes de sortie : véracité et besoin de contexte (types fermés), note de contexte de 280 caractères au plus | Système de contexte demandé par Jules ; modèle des notes de la communauté |
| Récits (groupes de groupes) et mode vague (z-score robuste, enquête unique, voie rapide, quota réservé, compteurs d'observations, échantillonnage sous charge) | Traiter les rumeurs qui explosent, à coût et RAM bornés |
| Micro-lots de 10 à 20 posts par appel d'extraction | ~× 5 moins de tokens ; tient dans l'allocation gratuite ; à confirmer par Fable |
| Cache de contenu des appels de modèles (`llm_calls`) | Idempotence, rejeu gratuit, évaluations reproductibles |
| Réservation de budget atomique en base (réserver puis régler) | Exacte avec plusieurs réplicas |
| Confiance calculée par le système et calibrée, jamais déclarée par un modèle | Les confiances verbalisées sont gonflées |
| Deux sources indépendantes pour « Vrai » ou « Faux » : passages quasi identiques (dépêche reprise) comptent pour une | Indépendance réelle des sources |
| Couverture mondiale : langue et juridiction distinctes sur chaque affirmation (`text_original`, `text_fr` pivot, `jurisdictions`), registres de sources par pays, niveaux de couverture A/B/C, citations vérifiées sur le texte original | Le fact-check couvre tous les pays et toutes les langues, sans code spécifique à un pays |
| Contenus multi-plateformes : `content_items (platform, external_id TEXT)` + colonne générée `x_post_id BIGINT` | Plateformes futures sans violer la règle des IDs X en BIGINT ; à confirmer par Fable |
| Médias prévus dans le modèle (`media_assets`, étages M0 à M2), livrés plus tard ; la date de première apparition prime sur les détecteurs de deepfakes | Images et vidéos prévues ; les médias détournés sont plus fréquents que les médias fabriqués |
| Conservation des seuls passages cités et de l'empreinte des pages ; respect des opt-out de fouille | Droit d'auteur (L. 122-5-3 CPI), stockage |
| Démarrer avec un seul réplica hangar dédié (`factcheck,investigate,atlas`), séparer par configuration ensuite | Chaque processus Python coûte ~70 Mo de base |

### Écartées

| Option | Raison du rejet |
|---|---|
| Modèle d'embeddings local (bge-m3, e5) sur Railway | Coût RAM permanent très supérieur au coût de l'API |
| Outil de recherche web des fournisseurs (Anthropic, OpenAI) dans le jugement | Plus cher que la collecte par le backend, et donne un outil au modèle qui lit du contenu hostile |
| Une base juridique mondiale unique | N'existe pas : adaptateurs par juridiction |
| Confier la conclusion « campagne coordonnée » ou « deepfake » au système | Indices seulement ; la qualification reste humaine |
| Scraping de l'AFP ou de plateformes sans API | Interdit par les règles du projet et les conditions des services |

### Arbitrages après l'avis de Fable (2026-11-10)

Réponses complètes : [factcheck/reponses-fable.md](factcheck/reponses-fable.md). Ces
arbitrages **remplacent** les propositions correspondantes du tableau ci-dessus.

| Sujet | Décision | Remplace | Raison |
|---|---|---|---|
| Profondeur et niveau N3 | Profondeur d'enquête uniforme (Sonnet, 4 recherches, second avis) ; escalade en profondeur renforcée (Opus, +4 recherches, seconde passe) sur désaccord de fond, sources contradictoires ou confiance < 0,6 ; N4 toujours renforcé. Le rôle public n'achète que la surveillance et la latence | Juge Opus d'office en N3 | Égalité de traitement ; le quota de brouillons rend l'uniformité presque gratuite |
| Mesure de neutralité de la sélection | Rapport brouillons ÷ affirmations vérifiables par bord, à rôle et portée égaux, alerte au-delà de 1,25 sur un trimestre ; 30 groupes non promus enquêtés par mois ; pays à pluralisme faible : titulaires de fonctions + 50 comptes à plus forte audience | — | Mesurer sans que le pipeline connaisse le bord |
| Contradicteur | **Second avis aveugle** (autre fournisseur, sans le verdict, passages dans un autre ordre) ; objection typée seulement en cas de désaccord de fond | Objection systématique au verdict | Un modèle ancré sur un verdict trouve toujours une objection ; l'accord de deux jugements indépendants est un signal plus fort |
| Confiance | Régression logistique à coefficients posés à la main, plafonnée à 0,90 avant calibration ; réestimation partielle à 200 revues, complète à 100 refus | Grille fixe puis régression à 200 revues | 200 revues ne donnent qu'environ 30 refus |
| Seconde passe du juge | Sur désaccord et toujours en N4 | Systématique en N3/N4 | Le second avis couvre déjà le biais de position |
| Lots d'extraction | 10 posts ou 2 500 tokens (plafond 12), N3/N4 en solo, préfixe de 900 tokens, composition par dissemblance, fidélité dans les deux sens, rejeu solo de 2 %, canaris, réglage automatique | Micro-lots de 10 à 20 | Moins de risque de contamination pour presque le même coût |
| Récits | Un récit partage un **case de preuves**, pas un verdict ; rattachement à deux signaux dont un non sémantique et une ancre spécifique ; médoïdes ; clôture après 7 jours, scission au-delà de 25 groupes ; variantes jugées à bas coût sur le case | Une enquête et un verdict pour tout le récit | Séparer détection (lâche) et application (stricte) |
| Détection de vague | Part du flux observé, écart de type Poisson avec plancher, seuils absolus jusqu'à 1 000 récits clos puis quantiles ; filtres de l'extension versionnés ; veille sur 2 plateformes = vague | z-score robuste par thème | Le z-score dégénère sur des comptages creux |
| Échantillonnage en vague | Passage forcé d'une nouveauté qui prend (3 posts de 3 comptes, ou 90e centile d'engagement), un exemplaire, plafond de 20 % du budget du récit | — | Ne pas rater la variante décisive sans ouvrir une faille de coût |
| Identifiants et partitions | `content_items` non partitionnée, clé interne `BIGINT`, index sur expression pour les IDs X ; `observations` partitionnée | Colonne générée `x_post_id` et partition mensuelle | Une partition impose sa clé dans toute clé unique et étrangère |
| Index vectoriels | HNSW sur les groupes seulement ; vecteurs de posts 14 jours sans index, en partitions hebdomadaires | HNSW sur posts (fenêtre) et affirmations | ~5 Go d'index par an évités |
| Langue pivot | Français tant qu'il est majoritaire (révision au-delà de 50 % de non-français) ; vecteurs du texte d'origine dans une même langue ; signature neutre en langue ; arbitre systématique interlingue | Vecteurs sur `text_fr` pour tout | Ne pas traduire la majorité du volume |
| Réutilisation des verdicts | Directe seulement à signature normalisée identique ; sinon fiche + bande de valeurs (intervalles tirés de la précision, τ = max(plancher, 5 %)), bande validée une fois par un relecteur | Similarité + signature compatible | Fausse réutilisation < 1 % |
| Notes de contexte | 15 types ; trois régimes (objet, formulation, provisoire de 6 h au plus) ; notes rattachées à des objets ; empreinte perceptuelle des images dès l'ingestion | 12 types, notes liées au groupe | Une note sur un média ou une définition vaut partout où l'objet apparaît |
| Indépendance des sources | Par **origine** de l'information ; partie prenante par jointure avec le registre `controlled_by` ; statistique sous indépendance statutaire acceptée seule ; auto-déclaration de bilan → « Non vérifiable » et note d'attribution | SimHash et domaine ; jugement au cadrage | Règle fermée, symétrique, applicable à tous les pays |

Coût estimé après arbitrages : 63 à 91 $ par mois d'IA et de recherche selon le taux
d'escalade (77 $ à 25 %), voir [factcheck/couts.md](factcheck/couts.md).

### Réponses de Jules (2026-11-11)

Détail : [factcheck/questions.md](factcheck/questions.md).

| Décision | Raison |
|---|---|
| Plafond de 50 brouillons par jour, sélection par doute puis portée ; rien n'est publié sans relecture (hypothèse à confirmer) | Capacité de relecture adaptable ; contrôle éditorial humain |
| Partage des données avec OpenAI activé, palier 1 ; minimisation stricte des données envoyées | Tokens gratuits ; avis juridique recommandé |
| Budget « le moins possible » : plafond par défaut de 30 $/mois, escalade Opus suspendue à 80 %, enquêtes non prioritaires suspendues à 100 % | Coût minimal ; le budget borne la dépense, pas le quota |
| Cadence de l'ordonnanceur adaptée au débit (`borne(60 s, 30 min, 5 ÷ débit)`), réveil immédiat pour N3/N4, lots N1 envoyés à 10 posts ou après 6 h | Démarrage à une dizaine de tweets par jour, montée rapide possible |
| Application automatique des verdicts aux variantes de signature identique ou de bande validée | Réponse oui de Jules, dans les limites strictes du plan |
| Liste des comptes suivis tenue librement par l'équipe ; elle ne change que surveillance et latence | Choix éditorial ; publication recommandée |
| Étiquettes politiques limitées aux partis, organisations et affiliations officielles d'élus et de candidats ; jamais déduites pour un compte ordinaire | RGPD article 9 : données rendues publiques par les personnes concernées seulement |
| Registre `controlled_by` amorcé depuis Wikidata et registres officiels, corrigé par l'équipe, publié | Règle de partie prenante applicable sans jugement au cas par cas |
| Brouillons pièges non activés au départ | Petite équipe ; à revoir sur mesure |
| Réponse dans la langue du tweet ; version de référence relue en français ou en anglais ; autres langues en traduction automatique signalée ; langue au choix dans l'extension | Équipe francophone et anglophone ; tout doit être traduisible |
| Plateforme portée par chaque contenu, compte, observation et événement dès le lot 2 | Autres plateformes à venir, système déjà prêt |
| Jeton d'installation transformé en pseudonyme du jour (HMAC avec secret quotidien détruit), aucune IP stockée | Compter les observateurs indépendants sans possibilité technique de profilage ni de traçage |
| Liens des sources toujours conservés, passages cités et empreinte ; lien d'archive publique à étudier | Traçabilité des verdicts ; droit d'auteur |
| Pas de contrat AFP pour l'instant | Budget |

### Objectivité plutôt que faux équilibre (2026-11-11)

| Décision | Raison |
|---|---|
| Le projet vise l'**objectivité** (égalité de traitement, verdict dicté par les preuves), pas une neutralité à mi-chemin ; règle 10 de `CLAUDE.md` reformulée | Demande de Jules : pas de neutralité sur le nazisme et les sujets du même ordre |
| Registre publié `established_facts` à critères fermés (décision de justice définitive, consensus scientifique des organismes de référence, consensus historiographique) ; mêmes critères pour toutes les idéologies | Éviter que l'exception devienne un biais politique |
| Sur un fait établi : issue « Faux » ou « Trompeur », pas d'abstention ; qualifications juridiques et historiques établies autorisées dans les notes | Pas de fausse symétrie |
| L'exception porte sur des faits, jamais sur des personnes ou partis actuels (pas de qualification morale d'un acteur actuel hors décision de justice) | Égalité de traitement |
| Négation, apologie, incitation : signalées aussi à la modération | Relève du droit pénal et de la modération, pas seulement du fact-check |

Détail : [factcheck/objectivite.md](factcheck/objectivite.md).

### Partie 1 : fondations et ingestion (2026-11-11)

Détail : [llm.md](llm.md), [ingestion.md](ingestion.md).

| Décision | Raison |
|---|---|
| Adaptateurs partagés (OpenAI, Anthropic, embeddings, récupération web) dans `core/adapters`, SDK importés dans les constructeurs | Un service n'importe que `tower.core` ; gate et les réplicas sans fact-check ne chargent jamais les SDK (test d'isolation des imports) |
| Repli de modèle fait par le routeur, pas par le repli côté serveur d'Anthropic (`fallbacks`) | Le routeur doit connaître le modèle réellement servi pour le coût, le cache et le journal |
| Un modèle à groupe gratuit n'est jamais appelé en payant : sans allocation suffisante (ou sans clé partagée), il est sauté au profit du repli | Certains sont chers hors allocation (`gpt-5.6-terra`) ; prudence |
| Réservation atomique aussi sur l'allocation gratuite (`llm_free_usage`), puis ajustement au réel | Exact avec plusieurs réplicas, comme le budget |
| Cache = index unique partiel sur la clé parmi les succès ; chaque tentative (refus, sortie invalide, échec) est journalisée et facturée | Le cache ne sert que des sorties valides ; le coût réel inclut les échecs |
| Compteur de budget du mois créé à la première réservation depuis le plafond du mois précédent ; une portée sans aucun compteur n'est pas plafonnée | Pas de tâche planifiée nécessaire ; seul `global` est obligatoire (créé par `tower llm seed`) |
| Famille GPT-6 non marquée gratuite | Éligibilité non vérifiée (à confirmer par Jules dans le tableau de bord) |
| Domaine d'erreurs `TWR-WEB-*` pour la récupération web | Le plan ne prévoyait que `LLM` et `ING` ; les erreurs du fetcher (SSRF, taille, robots) ont leur propre domaine |
| Fetcher : IP résolue et vérifiée à chaque saut, requête envoyée à cette IP (en-tête `Host`, SNI), ports 80 et 443 seulement, `Accept-Encoding: identity` | Protection SSRF sans fenêtre de rebinding DNS ; plafond de taille non contournable par compression |
| Partitions hebdomadaires créées par la migration (semaine précédente à +2) puis par le service `ingest` ; pas de partition par défaut | Une partition par défaut remplie bloquerait la création des partitions suivantes |
| `observed_at` du client accepté seulement dans les 24 dernières heures (5 min d'avance), sinon heure du serveur | Garantit une partition existante et borne la falsification |
| Tâches périodiques singleton déclarées par les services (`Service.periodic`, verrou consultatif) | Partitions et secrets sans processus supplémentaire |
| Liaison des copies écrite par le job sans cas d'usage ni événement | Donnée dérivée et idempotente ; un événement par copie gonflerait l'outbox pendant une vague |
| Audit de la liste de suivi dans `watched_account_events` | Les événements de l'outbox sont purgés après 30 jours |
| Item invalide refusé seul, le reste du lot traité ; quota dépassé : lot entier refusé | Un post mal formé ne doit pas faire perdre le lot ; le quota reste exact |
| Limite par IP en mémoire par réplica, adresse = dernière entrée de `X-Forwarded-For` | Rien n'est persisté ; le quota en base reste la limite exacte |
| Secret du jour créé à la demande par l'ingestion s'il manque, en plus de la maintenance | L'ingestion ne dépend pas du passage de la maintenance |
| Filtres de l'extension publiés par la CLI (`tower ingest publish-filters`), une seule version active | Pas encore d'interface d'administration ; le bot pourra appeler le même cas d'usage |

### Partie 2 : radar et intercom (2026-11-11)

Détail : [radar.md](radar.md), [intercom.md](intercom.md), [llm.md](llm.md#budgets).

| Décision | Raison |
|---|---|
| Radar en **service hangar** `radar`, pas en processus `tower radar` | Un processus coûte environ 70 Mo de RAM, un service hangar quelques Mo ; isolable sur un réplica dédié (`TOWER_SERVICES=radar`) |
| Paramètres de l'API X tirés de la spécification OpenAPI officielle (v2.174) : `post.fields`, `referenced_posts`, `note_post` ; anciens noms lus aussi | Les noms ont changé depuis `tweet.fields` ; pas de clé pour vérifier en réel, les constantes sont isolées dans l'adaptateur |
| Pas d'expansion des posts référencés pendant le polling ; contexte lu à la demande en un appel groupé | X facture chaque ressource renvoyée, `includes` compris |
| `exclude=retweets` par défaut | Le texte d'un repost appartient à son auteur d'origine ; économie de lectures |
| Coût réservé `max_results × prix` puis réglé au réel ; le radar réserve sur `provider:x` seul, pas sur `global` | Le budget des modèles et celui de X sont distincts ; une lecture vide ne coûte rien |
| Radar jamais sans plafond : la planification crée `provider:x` (`TOWER_X_MONTHLY_CAP_USD`, 20 $) s'il manque | Une portée sans compteur n'est pas plafonnée ; inacceptable pour une dépense automatique |
| Plafond quotidien = budget restant ÷ jours restants ÷ (posts attendus par lecture × prix), lectures du jour comptées sur les jobs créés depuis minuit UTC | Pas de table de comptage supplémentaire ; la réservation reste la garde stricte |
| Bail à l'enfilage (`next_poll_at` repoussé d'un intervalle) | Un job en échec n'est pas réenfilé à chaque passage de la planification |
| Lecture d'un compte : règlement, ingestion et planification dans **une** transaction finale | Idempotence : rejouer avant validation relit la même fenêtre (non refacturée sous 24 h), après validation ne trouve rien |
| Colonnes de planification écrites en SQL direct, sans cas d'usage, événement ni incrément de `version` | Donnée opérationnelle dérivée ; incrémenter `version` mettrait en conflit les éditions de l'équipe |
| Ajout par pseudo : `platform_accounts.external_id` nullable, compte « en attente », résolu par le job `radar.resolve_account` via le cas d'usage `resolve_watched_account` | gate ne doit pas appeler X ; l'abonnement reste court |
| Registre commun des budgets `core/budget.py` et table `budget_reservations` (TTL 30 min, libération par la maintenance du socle) | Un processus tué entre réservation et règlement ne bloque plus de budget ; seul un règlement qui supprime réellement la réservation décrémente `reserved` (pas de double décrément) |
| Curseurs SSE des clients rangés dans `event_cursors` (`sse:<client>:<nom>`), sans audit ni événement | Pas de nouvelle table ; un événement de curseur serait renvoyé dans le flux |
| Bot : logique dans des gestionnaires purs, discord.py importé seulement par `intercom/app.py` ; notifications dans la langue `TOWER_DISCORD_LOCALE`, réponses dans la langue Discord de l'utilisateur | Testable sans Discord ; un salon est partagé, une réponse est personnelle |
| Codes `TWR-BOT-*` seulement journalisés | Le bot n'a pas accès à la base (`error_reports`) |

### Lot 3 : MVP du fact-check (2026-11-11)

Détail : [fact-check.md](fact-check.md).

| Décision | Raison |
|---|---|
| Profondeur renforcée par des **rôles distincts** `frame_reinforced` et `judge_reinforced` (routes Opus, repli Sonnet), prompts partagés avec `frame` et `judge` | Le routeur choisit la route par rôle et niveau ; la profondeur ne dépend pas du niveau (escalade en N3), et changer de modèle reste une affaire de base |
| Un groupe par affirmation et une enquête par affirmation vérifiable ; `claim_group_members` historisé | Le lot 4 ajoute le regroupement sans réécriture |
| Schémas de sortie sans contraintes de longueur ni de taille dans le JSON Schema ; bornes vérifiées par pydantic après l'appel | Les sorties structurées d'Anthropic (et le mode strict d'OpenAI) refusent ou ignorent `maxLength`, `maximum`, `maxItems` |
| Passages : découpage d'environ 120 mots, BM25 en Python pur, SimHash ; aucun embedding | Lot 3 sans pgvector ; RAM et coût minimaux |
| Datamarking par le caractère `ˆ` entre les mots des posts et des passages ; citations « démarquées » puis vérifiées sur le texte **original** | Défense contre l'injection (spotlighting) sans fausser le contrôle des citations |
| Escalade : tour 2 (4 recherches de plus, seconde passe du juge renforcé sur tous les passages en ordre inverse) ; une enquête déjà renforcée fait la seconde passe sans nouvelle collecte ; le verdict final est celui de la seconde passe, une divergence devient un point à vérifier | Plan E8 ; l'ordre inverse couvre le biais de position |
| Cadrage « non vérifiable » : pas de brouillon en N3, brouillon « Non vérifiable » en N4 | Ne pas occuper le quota avec des opinions ; une demande manuelle de l'équipe reçoit toujours une réponse |
| Refus d'un modèle : jamais converti en « Vrai » ou « Faux » ; refus du juge → brouillon « Non vérifiable » signalé au relecteur | Règle des refus du plan ; l'équipe tranche |
| La règle d'indépendance ne relève le besoin de contexte qu'en cas de rétrogradation | Un « Vrai » bien sourcé ne doit pas recevoir un besoin de contexte artificiel |
| Revue : `accept` ou `edit` par un `reviewer` = avis favorable (case en revue) ; par un `editor` = validation (verdict actif, `verdict.published`) ; `reject` réservé à l'`editor` | Modèle de permissions existant des cases (`cases:review`, `cases:decide`) |
| Origine des versions de la note : `machine` pour tout texte de modèle non relu (y compris la version du rédacteur dans la langue du post), `original` pour une version fr/en validée telle quelle, `human` pour une correction | La lecture publique signale toute traduction ou rédaction non relue (AI Act, article 50) |
| Quota : ouverture immédiate s'il reste une place, sinon attente et tâche `factcheck:drain_quota` (priorité : N4, doute, « Faux »/« Trompeur », portée, ancienneté) | Flux continu : la priorité ne peut s'appliquer qu'aux brouillons en attente |
| Source d'observation `manual` pour les demandes de l'équipe (CHECK élargi en 0005) | Distinguer ces contenus des lectures du radar et de l'extension |
| `cases.content_id` (multi-plateforme) ; `x_post_id` conservé pour X | Expand : rien n'est supprimé |
| `verdicts.notified_at` écrit par le bot (marqueur opérationnel, sans audit ni événement) et réconciliation au démarrage | Corrige la limite du notificateur au tout premier démarrage ; idempotent |
| Rejeu de l'extraction avec une consigne ajoutée à l'entrée ; requêtes du tour 2 avec les requêtes précédentes en entrée | Le cache de contenu renverrait sinon la même sortie |
| Pages web récupérées jamais mises en cache ; seules les réponses des API (et des recherches) le sont | Conservation limitée aux passages cités (droit d'auteur, article L. 122-5-3) |
| INSEE BDM interrogé sur `bdm.insee.fr` sans clé ; `TOWER_INSEE_API_KEY` gardée pour un futur portail | Accès ouvert constaté le 2026-11-11 |

Question ouverte (posée à Jules) : le tableau des coefficients de
[factcheck/pipeline.md](factcheck/pipeline.md) donne +0,8 à un second avis « du même
côté », alors que Q3 dit qu'un écart de style est « sans effet sur la confiance ». Le
code applique le tableau ; le coefficient se règle par `TOWER_FC_CONFIDENCE_COEFFICIENTS`.

## Lot 4 (V1 du fact-check, 2026-11-11)

Décisions prises en session ; Jules, absent, a demandé de trancher sans lui.

| Décision | Raison |
|---|---|
| pgvector : template PostgreSQL de Railway avec pgvector (l'image standard ne le fournit pas), bascule par `pg_dump`/`pg_restore` ; la migration `0006` échoue avec `TWR-FCK-035` si l'extension manque ou est < 0.8 | Réponse de Jules à la question posée en début de session ; procédure dans [deployment-railway.md](deployment-railway.md#pgvector) |
| Type `halfvec` maison (`core/db/vector.py`) au lieu du paquet Python `pgvector` | Le paquet tire numpy (RAM) ; vecteurs échangés en texte, calculs dans PostgreSQL |
| Un groupe = des affirmations qui disent la même chose. Rattachement seulement à **signature normalisée identique**, et similarité ≥ 0,92 (même langue) ou avis « même affirmation » de l'arbitre ; arbitre toujours pour une paire interlingue | Tout membre d'un groupe est couvert par le verdict du groupe : rattacher, c'est réutiliser (Q9, règle 1) |
| Signature compatible sans être identique (un champ absent d'un côté) et arbitre favorable : **nouveau groupe**, avec le groupe proche suggéré pour une fusion manuelle | Dans le doute, ne pas réutiliser ; l'équipe fusionne d'un clic |
| Variantes chiffrées de valeurs différentes : groupes distincts reliés à la même fiche ; héritage seulement par une bande validée d'une fiche validée | Q9, règle 2 : jamais de réutilisation par similarité entre variantes chiffrées. Écart avec le scénario du prompt (« un groupe ») : la variante voisine a son propre groupe |
| Le prédicat (texte libre) n'entre pas dans l'identité de la signature ; il sert à résoudre la fiche | Il n'est pas neutre en langue ; la similarité et l'arbitre couvrent le sens |
| Vecteur représentatif des groupes dans l'espace pivot français ; seuil testé sur les vecteurs d'origine pour une paire de même langue | Q8 : vecteur d'origine dans une même langue, pivot pour les autres, un seul index |
| Fusion refusée si seule la source porte un verdict (`TWR-FCK-023`) ou si les deux verdicts diffèrent (`TWR-FCK-022`) ; une fusion s'annule par la scission des affirmations déplacées | Une fusion ne doit jamais étendre un verdict sans décision explicite ; réversibilité par le journal |
| Scission : nouveau groupe sans verdict, nouvelle enquête | Une scission ne propage jamais un verdict |
| Verdict hérité par bande : nouvelle ligne `verdicts` active (`reuse_rule = band`, `reused_from_verdict_id`), hors quota, sans relecture ; note d'origine montrée seulement si elle n'est ni provisoire, ni de régime « formulation » | Traçabilité et réversibilité ; régimes de [factcheck/contexte.md](factcheck/contexte.md) |
| E1 au lot 4 : classe et enregistre (N0/N1, échantillon de 2 % marqué `sampled`), ne déclenche pas d'extraction ; le déclenchement N3 du lot 3 reste immédiat, sans passer par E1 | Le flux de masse (extraction N1, échantillon envoyé à E2) est au lot 5 ; ne pas ajouter de latence au N3 |
| Lots d'embeddings par minute : l'abonnement enfile un job dédoublonné par minute (`emb:<minute>`) retardé de 30 s, qui prend tous les contenus en attente | Lots de 100 à 2 000 textes sans état en mémoire |
| Cache des embeddings : contenus déjà vectorisés sautés, vecteurs d'affirmations réutilisés à texte identique, cache mémoire borné par processus ; un `llm_calls` par requête, sans sortie | Pas de nouvelle table de cache ; aucun texte payé deux fois en pratique |
| Profils : JSON versionné, version 0 = configuration ; bornes vérifiées par le cas d'usage (seuil ≥ 0,85, zone grise < seuil, N4 sans réutilisation et seuil E1 nul, plafond unitaire ≤ budget mensuel…) ; l'activation met à jour les plafonds `level:N*` de la période courante | Modifiable à chaud depuis Discord avec retour arrière |
| Forçage de niveau : le plus précis l'emporte (contenu > groupe > compte) ; jamais de baisse pendant une enquête en cours ; l'expiration ne fait pas redescendre le groupe | Promotion monotone ([factcheck/niveaux.md](factcheck/niveaux.md)) |
| Péremption par type d'affirmation (statistique 120 j, situation en cours 2 j, procédure 14 j…), plafonnée par la prochaine publication de la fiche et à 6 h avec une note provisoire | Valeurs de départ, réglables par `TOWER_FC_VERDICT_TTL_DAYS` |
| Fiches INSEE automatiques créées `pending` : un relecteur valide avant tout usage | Une fiche fausse propagerait des verdicts faux |
| Création de groupe sérialisée par famille de signature (verrou consultatif de transaction) avec une nouvelle recherche pgvector dans la transaction ; seule la règle sans arbitre s'y applique | Le smoke test a montré deux extractions simultanées de la même affirmation créant deux groupes ; l'arbitre (réseau) ne peut pas tourner dans une transaction : une paire interlingue simultanée reste un groupe à part, à fusionner |
| Fusion : les brouillons de la source passent en `superseded` ; la revue d'un brouillon d'un groupe fusionné est refusée (`TWR-FCK-021`) | Un verdict ne doit jamais devenir actif sur un groupe absorbé |
| Copie exacte d'un post (même empreinte) : reliée aux mêmes affirmations par le chemin du lot 3, sans E3 ni `verdict.reused` | La copie porte déjà les affirmations du contenu d'origine, donc son verdict |
| Plafond unitaire du profil : profondeur standard et N4 ; la profondeur renforcée hors N4 garde `TOWER_FC_CAP_REINFORCED_USD` | Le tableau des profondeurs de [factcheck/niveaux.md](factcheck/niveaux.md) distingue standard et renforcée |

## Lot 5 (V2 du fact-check, 2026-11-12)

Décisions de conception arrêtées au début du lot (contrat des sous-agents :
`factcheck/prompts/lot-5-briefs/CONTRACT5.md`) et tranchées en session, Jules absent.

| Décision | Raison |
|---|---|
| API Batch d'Anthropic reportée | L'allocation gratuite couvre le volume de départ ; les micro-lots synchrones suffisent |
| Voie rapide : priorité 10 (`FAST_LANE_PRIORITY`) pour l'extraction N3/N4, toutes les étapes d'une enquête N3/N4 ou marquée `flags.wave`, et leur assemblage (pas de nouvelle file) | Pas de processus ni de file supplémentaires (RAM) ; un worker qui sert plusieurs files les trie par priorité : sans elle, une vague retardait les N3 de 40 s au smoke test |
| Groupes N1 (et N2 issus des lots) créés dormants, sans enquête : l'ordonnanceur décide ; N3 et N4 ne l'attendent jamais | Le coût de masse reste borné ; aucun retard pour les comptes suivis |
| Lot entier rejoué post par post dès 2 échecs de fidélité ou un canari contaminé ; les affirmations du canari ne sont jamais enregistrées | Dans le doute, ne pas faire confiance au lot |
| Un post contenant un marqueur d'injection de prompt est extrait seul | Il ne doit pas pouvoir contaminer les autres posts du lot |
| La promotion N1 → N2 relit toujours les métriques quand un client de plateforme existe ; une raison non métrique confirme dès que la lecture réussit ; lecture en échec ⇒ pas de promotion ; pas de client ⇒ promotion `unconfirmed` | Confirmer avant de dépenser, sans bloquer les plateformes sans API |
| Vérification légère : une fiche validée passe toujours par la bande (déterministe, sans modèle) ; le modèle ne voit jamais la fiche comme preuve | Moins d'appels ; même issue qu'une variante couverte |
| Quota quotidien de brouillons de l'ordonnanceur et de la vidange : brouillons de vague (`flags.surge`) exclus | Ils ont leur propre quota (`TOWER_FC_SURGE_DAILY_QUOTA`) |
| Les règles « N3 » et « 2 plateformes » du palier `surge` exigent aussi les planchers de `watch` ; gel de 24 h après un changement des filtres de l'extension : la croissance ne peut pas être remplie | Un post isolé n'est jamais une vague ; un nouveau filtre fait monter le volume artificiellement |
| Une vague qui monte de `surge` à `alert` republie `narrative.surge_detected` (`tier = alert`) ; la notification du bot est idempotente par récit et palier | L'alerte doit être signalée même si la vague était déjà annoncée |
| Pas de topic `narrative.created` : la fondation d'un récit n'est inscrite qu'au journal `narrative_events` | Un récit par nouveau groupe serait un bruit sans consommateur |
| Le chemin « copie qui hérite des affirmations » n'écrit pas `content_extractions` | Une copie n'est jamais en attente de lot (filtre « pas une copie ») ; écrire écraserait le niveau d'une promotion N4 |

## Périmètre après le lot 5 (Jules, 2026-11-12)

| Décision | Raison |
|---|---|
| Lot 7 (multi-plateforme) reporté : aucune nouvelle plateforme pour l'instant, X seulement | Choix de Jules ; le modèle de données reste multi-plateforme (`platform`) |
| Lot 8 (médias) reporté : ni image ni vidéo pour l'instant | Choix de Jules |
| Lot 9 traité comme un audit (mesure de neutralité), pas comme un lot de fonctionnalités | Choix de Jules ; il suppose des verdicts réels |

## Vérification des contenus de l'extension (2026-11-14)

| Décision | Raison |
|---|---|
| Le texte et l'auteur déclarés par l'extension ne sont jamais crus sur parole : ils n'ouvrent pas de fact-check ciblé (N3, forçage de compte) tant que le contenu n'est pas `platform` ou `verified` | Une extension modifiée pouvait inventer un post attribué à un compte suivi (enquête payante, place dans le quota, brouillon sur une déclaration inexistante), ou empoisonner un vrai post avant le radar |
| Une lecture de la plateforme (radar, demande manuelle, flux) remplace un texte déclaré par l'extension et non confirmé | Le « premier écrit gagne » laissait un faux texte en place pour toujours et empêchait le déclenchement N3 du vrai post |
| Vérification par l'intégration publique d'X (oEmbed) : gratuite, sans quota de l'API X ; usage validé par Jules | Lire chaque post par l'API X serait ruineux (la majorité des posts vient de l'extension) |
| Volume borné : un lot par minute tous réplicas confondus (30 requêtes), 2 simultanées, 20 000 par jour, contenus de moins de 24 h vérifiés une seule fois, pause sur 429 et sur panne | Demande de Jules de « ne pas spammer » ; la documentation d'X annonce l'absence de limite, des sources tierces de 2026 signalent un bridage des appels en masse |
| Un 403 d'oEmbed est une panne, pas un post absent | Un refus d'X ne doit pas marquer tous les posts `unavailable` |
| Post long possiblement tronqué : non concluant, jamais `verified` | Format des posts longs dans oEmbed non vérifié |

### Écartées

| Option | Raison |
|---|---|
| Point d'accès non documenté `cdn.syndication.twimg.com/tweet-result` | Non officiel, déjà cassé par le passé, assimilable à du scraping (règle 9) |
| Consensus entre installations comme preuve | Le jeton d'installation est généré par l'extension et aucune IP n'est stockée : un attaquant peut simuler autant d'installations qu'il veut. Reste un signal, pas une preuve |
| Lecture par l'API X de chaque post de l'extension | Coût (environ 0,005 $ par lecture) |

## Lot 6 (V3 du fact-check, 2026-11-14)

Décisions tranchées en session, Jules absent.

| Décision | Raison |
|---|---|
| Synchronisations dans un service hangar `atlas` (file `atlas`, réplica dédié) | RAM : aucun autre réplica ne charge les synchronisations (tests d'isolation) |
| Dump LEGI global importé une fois par `tower atlas legi-sync` ; le job quotidien n'applique que des différences (10 au plus par passe) | 1,3 Go ne tiennent pas dans le bail d'un job (300 s) ; une différence fait environ 6 Mo |
| Tar et gzip lus en flux avec un analyseur d'en-têtes maison, XML par `pyexpat` avec rejet de toute déclaration d'entité et de toute entité externe (`safe_xml.py`) | Mémoire bornée sans `tarfile` à accès aléatoire ; protection explicite quelle que soit la version d'expat (2.9.0 ici, déjà protégée contre l'expansion) ; pas de dépendance ajoutée |
| `legal_articles` : une ligne par version d'article (identifiant LEGIARTI), `valid_to` nul pour « en vigueur » | Répondre « que disait l'article à la date du post ? » ; le juge reçoit toujours les dates |
| Légifrance (PISTE) seulement si le miroir n'a rien trouvé | Le miroir est gratuit et local ; PISTE a des quotas |
| Pas de `country_profiles` ni d'`official_domains` dans ce lot : domaines officiels = `jurisdiction_sources.domain` de niveau primaire + domaines primaires du registre | Évite une table en double ; suffit pour restreindre la recherche d'un pays sans adaptateur |
| Indicateurs statistiques internationaux en variable JSON (`TOWER_ATLAS_STAT_INDICATORS`), comme l'INSEE | Même mécanisme que le lot 4 ; une table viendra si l'équipe veut les éditer depuis Discord |
| Fiches statistiques internationales créées **en attente** (`origin = statistics`) | Même règle que l'INSEE : une fiche ne sert qu'après validation |
| FMI gardé malgré un 403 depuis le bac à sable | API publique documentée ; le 403 (Akamai) semble lié à l'IP de sortie partagée ; la source est sautée proprement (`TWR-ATL-005`) |
| Aucun flux d'agence amorcé | AFP et Reuters n'ont pas de flux gratuit officiel |
| Une grappe de reprises (SimHash ≤ 3 sur 72 h) = une seule preuve | « Une dépêche reprise par dix titres compte pour une seule source » |
| Règle partie prenante : rôles `actor`, `accuser`, `accused` des entités extraites en E2, types `record`, `conduct`, `accusation`, jointure sur noms normalisés avec l'éditeur, ses alias et `controlled_by` | Règle fermée de Q11, symétrique, sans modèle ; les entités et rôles existent déjà en E2 |
| `controlled_by` amorcé par l'API Action de Wikidata (P749 puis P127), jamais au-dessus d'une correction `team` ; pas de résolution du QID par le domaine | Le graphe SPARQL est scindé (2025) ; une erreur d'amorçage ne doit pas écraser un choix humain |
| Motif obligatoire pour tout changement de niveau ; indépendance statutaire seulement avec un critère externe fermé | Neutralité : le niveau dépend du processus éditorial, jamais de l'orientation |
| Aucun scrutin amorcé dans `election_calendar` | Aucune date confirmée sur une source officielle pendant la session |
| Recalibrage : seuils fixes dans le domaine (200 revues, 100 refus), rétrécissement vers les coefficients actuels, activation seulement si l'ECE hors échantillon baisse | « N'active rien sans mesure » ; pas de réglage qui contournerait les garde-fous |
| Distillation E1 : critère du lot (≥ 50 % d'appels E2 évités, ≤ 2 points de rappel perdus) exigé à l'activation, en plus du rappel ≥ 0,90 | Rappel mesuré contre les étiquettes E2 (rappel de E2 = 1 par définition) |
| N4 : revalidation continue par une durée de vie plafonnée (24 h, `TOWER_FC_N4_REVALIDATE_HOURS`) | Seul élément de `niveaux.md` absent du code ; réutilise la péremption et la revalidation existantes |
| Date de vérification de l'évaluation fixée à son jour | Cause de l'échec intermittent du test de bout en bout : la minute courante changeait le prompt du rédacteur |
| Tâches périodiques lancées une fois au démarrage du hangar | Correctif : l'origine 0 de l'horloge monotone empêchait les tâches quotidiennes de tourner sur un conteneur démarré depuis moins d'un jour |
| Constitution identifiée par `JORFTEXT000000571356` | C'est l'identifiant du case et du `cid` des articles dans le dump LEGI (mesuré à la synchronisation réelle) |

## Substitution temporaire des modèles Anthropic (2026-11-14)

| Décision | Raison |
|---|---|
| Tous les modèles Anthropic sont servis par OpenAI, **temporairement** (demande de Jules) | Coût |
| Substitution faite par le routeur (`TOWER_LLM_MODEL_SUBSTITUTIONS`), routes en base inchangées | Réversible par une variable, sans migration ni nouvelle version de route ; s'applique aussi à une base déjà amorcée |
| Haiku → `gpt-6-luna` ; Sonnet, Opus et Fable → `gpt-6.1-terra` | Modèles sans groupe gratuit, utilisables avec la clé sans partage des routes `frame`, `judge`, `writer`, `auditor` (`gpt-5.6-sol` y serait sauté) ; moins chers |
| Toutes les routes de modèles de langage passent par l'organisation **avec partage** (`frame`, `judge`, `writer`, `auditor` compris) ; l'amorçage réaligne les routes qu'il possède encore | Décision de Jules. Toutes les entrées passent par `core/factcheck/inputs.py` (contenu public pseudonymisé, sans auteur) : la règle « données publiques seulement » est respectée. `TOWER_OPENAI_API_KEY` devient facultative |
| Décorrélation juge / contradicteur réduite (même fournisseur, modèles différents) acceptée pendant la substitution | Écart temporaire à la décision « juge et contradicteur de fournisseurs différents » |

## Séries INSEE par défaut (2026-11-15)

| Décision | Raison |
|---|---|
| Liste de séries INSEE fournie avec le code (`insee_series.json`), utilisée quand `TOWER_INSEE_SERIES` est vide ; `{}` coupe la source | Demande de Jules (« viser très large ») ; un JSON de 200 entrées dans une variable Railway serait illisible |
| Mots-clés en minuscules sans accents, singulier et pluriel pour les plus courants ; mots trop vagues écartés (« croissance », « industrie », « habitants ») | Le sélecteur exige tous les mots du mot-clé et garde deux séries : un mot vague ferait remonter une série hors sujet |
| L'adaptateur lit 12 observations et ignore les valeurs `NaN` | Les séries annuelles annoncent l'année en cours en `NaN` : le juge recevait « NaN » comme valeur |
| `TOWER_INSEE_API_KEY` déclarée inutilisée (gardée dans les réglages) | L'adresse publique ne demande pas de clé ; la supprimer casserait un déploiement qui l'a renseignée |

## Refonte d'intercom et permissions de l'équipe (2026-11-15)

| Décision | Raison |
|---|---|
| Interface du bot refaite avec le kit de design de Moddy (`docs/design/`) : Components V2 seulement, émojis d'application seulement, composants persistants seulement (`DynamicItem`, `custom_id` `t12a:…`), modals V2 pour les motifs et formulaires | Demande de Jules |
| Les handlers restent purs et renvoient une carte décrite en données (`Reply`) ; seul `ui/render.py` construit les vues | Tests sans Discord ; une seule anatomie de carte |
| Le français du bot vouvoie | Ton du catalogue existant |
| Permissions individuelles par membre (`staff_members.permissions`) ; les rôles restent des préréglages pour la CLI ; au premier changement par le bot, les permissions des rôles sont recopiées et les rôles vidés | Une seule source de vérité sans casser `tower staff` (expand/contract) |
| Admins codés en dur dans `TOWER_ADMIN_DISCORD_IDS`, lus par **gate** : toutes les permissions, rangés d'office, intouchables | Demande de Jules ; gate reste la seule autorité |
| La hiérarchie des rôles Discord est vérifiée par le **bot** (gate ne connaît pas les rôles) ; gate vérifie les permissions et l'anti-escalade (un non-admin ne donne ou ne retire que ce qu'il a) | Règle propre à Discord ; la vérification par gate garde le bot sous contrôle |
| Permissions non attribuables : `cases:read_public`, `content:ingest`, `events:read` | Réservées aux anonymes, à l'extension et au radar, et aux services |
| Un brouillon validé garde ses boutons de groupe et de fiche ; un rejeté perd tout | « Créer une fiche » et « Valider la bande » exigent un verdict validé |
| Les anciens boutons de brouillon `fc:…` restent acceptés | Messages déjà publiés |

## Forum des cases et messages publics en anglais (2026-11-15)

| Décision | Raison |
|---|---|
| Messages publics (salons, forum, éditions de message) toujours en anglais ; `TOWER_DISCORD_LOCALE` dépréciée et ignorée | Les lecteurs d'un salon sont inconnus (demande de Jules) ; les réponses éphémères suivent la langue Discord de la personne |
| Le texte produit par les modèles reste dans sa langue (français aujourd'hui) | Le traduire coûterait des appels de modèle ; à rouvrir si l'équipe le demande |
| Cases dans un **forum** : un post par case, le message d'origine seul panneau d'actions (une barre + un menu « More actions »), le fil en sections fixes puis un journal | Un salon recevant des milliers de cases était illisible (3 à 4 messages par case, boutons éparpillés, URL répétées) |
| Le post n'est jamais édité au clic : le notificateur le met à jour d'après les événements | Une seule source de vérité, pas de course entre clics et événements |
| Lien case ↔ post dans gate (`cases.discord_thread_id`, `PUT /v1/cases/{id}/discord-thread`), marqueur opérationnel sans audit ni événement, comme `notified` | Le bot n'a pas de base ; il retrouve le post après un redémarrage |
| Tags modérés, créés par nom sans jamais en supprimer, sans icône | Seul le bot fait foi sur le statut ; un tag de forum n'accepte probablement pas un émoji d'application |
| Archivage (pas de verrouillage) des posts `published`, `rejected`, `superseded` | Limite de fils actifs du serveur ; on peut encore écrire dans le fil |
| Alertes de vague dans un salon texte séparé (`TOWER_DISCORD_CHANNEL_NARRATIVES`) | Une vague n'est pas un case |
| Icônes : tout ou rien par type d'élément ; icônes manquantes déclarées vides en attendant leur ajout | Règle de Jules : jamais une icône sur un bouton et pas sur ses voisins |
| Le long et le facultatif (citations, détail du contexte, note dans les autres langues) derrière des boutons sous leur section ou dans le menu, affichés à la seule personne qui clique ; actions secondaires dans le menu | Un fil lisible à des milliers de cases ; le détail reste accessible, relu dans gate à chaque clic |

## Renommage « dossier » → « case » (2026-11-15)

| Décision | Raison |
|---|---|
| « case » remplace « dossier » partout : textes (fr et en), commande `/case`, docs, code, API `/v1/cases`, permissions `cases:*`, topics `case.*`, tables `cases`, `case_events`, `case_claim_groups`, colonnes `case_id`, variables `TOWER_DISCORD_*_CASES` | Demande de Jules (« plus joli »), technique compris |
| Renommage fait par **script** (sans appel de modèle), puis couche de compatibilité écrite à la main | Coût nul en usage ; cohérence garantie |
| **Expand** (migration 0012) : tables, colonnes, index, contraintes et séquences renommés + **vues** aux anciens noms ; anciens chemins `/v1/dossiers`, noms `dossiers:*`, topics `dossier.*`, variable `TOWER_DISCORD_CHANNEL_DOSSIERS`, clé de job `dossier_investigation_id` et raison `dossier_opened` encore acceptés | Le pre-deploy tourne avant le nouveau code : rien ne casse pendant la bascule, ni le site ni l'extension |
| **Contract** (lot suivant, une fois le site, l'extension et les jetons passés aux nouveaux noms) : supprimer les vues, réécrire les noms stockés (`dossiers:*`, `dossier_opened`), retirer les alias | Règle expand/contract : jamais de renommage en une étape |
| Codes d'erreur `TWR-DOS-*` et leurs constantes `DOS_*` inchangés ; identifiants de boutons `t12a:dos:*` inchangés | Un code n'est jamais renuméroté ; les boutons des anciens messages doivent continuer à marcher |
| Résumés de session (`docs/sessions/`) et migrations existantes non modifiés | Historique |

## Identifiants courts (2026-11-15)

| Décision | Raison |
|---|---|
| Le bot accepte l'identifiant court (6 caractères ou plus) partout où il demande un identifiant ; gate le complète (`GET /v1/ids/{kind}/{ref}`, plage sur l'index unique, `TWR-GEN-005` si ambigu) | Demande de Jules : le bot n'affiche que 8 caractères ; une recherche par plage reste rapide quelle que soit la taille des tables |

## Légitimité des sources inconnues (2026-11-16)

Demande de Jules : une source absente du registre (site d'Anthropic pour un fait sur
Claude, site de maths sérieux) était présentée comme peu fiable. Détails :
[factcheck/sources.md](factcheck/sources.md).

| Décision | Raison |
|---|---|
| Nouveau niveau `unrated` (non évalué) pour tout domaine inconnu, au lieu de `tertiary` ; le registre humain ne connaît pas `unrated` | Inconnu ne veut pas dire peu fiable |
| Ordre : registre > site officiel du sujet > table d'identité Wikidata > suffixes officiels fermés > `unrated` ; un `avoid` du registre n'est jamais remonté | Le jugement humain garde le dernier mot ; le reste est déterministe et gratuit |
| Site officiel du sujet résolu par le QID du sujet (P856 du sujet, de son développeur, fabricant, éditeur, opérateur, organisation mère, propriétaire), jamais par une recherche par nom ni par le modèle ; primaire, mais partie prenante pour `record`, `conduct`, `accusation` | Un homonyme ou un modèle pourraient donner un faux domaine (domaine piège) ; règle fermée et symétrique comme `controlled_by` |
| Table `domain_identities` depuis Wikidata (classes listées), hebdomadaire, lue en flux et interrogée en base par lot ; presse identifiée = `unrated` (statut `press`), pas `secondary` | Wikidata dit qui publie, pas si c'est fiable (des sites de désinformation y figurent) ; RAM : jamais chargée en mémoire |
| Statut donné par le juge dans sa réponse existante, plafonné à `secondary`, affichage seulement, jamais renvoyé aux modèles suivants | Aucun appel supplémentaire ; le modèle ne peut pas fabriquer la source primaire exigée par la règle d'indépendance |
| Plateformes d'hébergement et catalogues exclus (identité, suffixes, site du sujet) | Un site officiel hébergé sur Facebook ne rend pas Facebook officiel |
| ROR, DOAJ, liste `.gov` et collectivités non importés dans ce lot | Wikidata et les suffixes couvrent l'essentiel ; ROR/DOAJ demandent un analyseur JSON en flux |
| Niveau, statut et origine d'une `sources` recalculés à chaque collecte de l'URL (upsert) | Une source jugée `tertiary` par défaut avant ce lot se corrige d'elle-même |

## Badges de vérification Seat 12A (2026-11-16)

| Décision | Raison |
|---|---|
| Valeurs d'API des catégories en anglais : `institutional`, `organization`, `media`, `expert`, `personality` (noms français dans la doc) | Règle de langue du dépôt (tout sauf la doc en anglais) ; correspondance un pour un avec les noms donnés par Jules |
| Un badge = une ligne `badges` par compte de `platform_accounts` (plateforme + ID natif), avec `status` `active`/`revoked`/`blocked` | Un seul badge par compte, identification jamais par pseudo, multi-plateforme sans changement de schéma ; le blocage existe même sans badge |
| Une décision de l'équipe l'emporte toujours : retrait manuel collant, blocage, catégorie modifiée → `manual` ; seule une révocation par le système peut être annulée par une source | Point 3 de la demande (« on peut quand même bloquer ») ; dans le doute, ne pas redonner un badge |
| Organisations authentifiées par une **clé d'organisation** délivrée par l'équipe (`X-Organization-Token`, acteur `organization`), et non par le site agissant pour elles | Pas encore d'authentification des organisations côté site ; une clé révocable, liée à un badge actif, se vérifie dans gate sans faire confiance à un tiers |
| Affiliations ajoutées par l'organisation : actives tout de suite ; par l'équipe : actives par défaut, `pending` sur demande ; par Wikidata : toujours `pending` | « Validation obligatoire par l'organisation ou par l'équipe » ; Wikidata n'est pas une validation |
| Wikidata : P6552 lu comme **qualificatif** de P2002 ; portées par pays (P27 personnes, P17 organisations) + `intl` ; détails par lots de 200 en `VALUES` | Constaté en direct : P6552 en déclaration principale n'existe presque pas ; la requête groupée tout-en-un expirait |
| Classification Wikidata par tables restreintes de QID vérifiés, sans sous-classes P279 | Sûreté (pas de badge en cas de doute) et coût SPARQL ; liste à enrichir au besoin |
| Éléments Wikidata sans P6552 ignorés (pas de résolution du pseudo par l'API X) | Jamais d'identification par pseudo ; éviter des appels payants |
| Retrait automatique des badges Wikidata non revus depuis 30 jours, seulement si l'import tourne | Suivre Wikidata sans qu'une panne de Wikidata retire tous les badges |
| X « government » : l'extension n'envoie que des **indices** ; vérification par `GET /2/users` (`verified_type`), plafond quotidien et budget `provider:x` | Un indice client est falsifiable ; l'API X fait foi ; coût borné |
| Lookup public en `GET` avec `ETag` fort et `Cache-Control` ; un ID absent = pas de badge | Demande « pensé pour être mis en cache » : un GET se met en cache (navigateur, CDN), une seule requête SQL par lot |
| Signalements : rien sur l'auteur ; seuls les comptes qui affichent un badge ou une affiliation peuvent être signalés | Règle 9 (rien sur l'utilisateur) ; pas de lignes créées pour des IDs arbitraires |
| Pas de commande Discord de badges dans le premier lot (permissions ajoutées à `/permissions` seulement) | Lot déjà large ; l'API couvre tout. Remplacé le jour même par `/badge` (voir ci-dessous) |
| Commande `/badge` : carte de compte avec actions, file de travail unique (demandes, signalements, affiliations en attente) avec onglets et menu d'ouverture, clés d'organisation affichées une seule fois en carte privée ; comptes saisis par ID natif seulement | Demande de Jules ; mêmes conventions que `/registry` et la liste de suivi (cartes V2 persistantes, modals pour tout texte) ; la file absorbe le volume du premier import Wikidata |
| `/badge` accepte un `@pseudo` X, converti une fois en ID par gate via l'API X (`badges:manage`, sans cache, compte trouvé affiché) | Demande de Jules : l'ID X n'apparaît nulle part dans l'interface ; l'identification reste par ID, le pseudo n'est qu'une saisie ; pas de cache car un pseudo peut changer de propriétaire |
| Identifiants courts étendus aux affiliations, demandes, signalements et clés (`/v1/ids/{kind}`, permission `badges:read`) | Le bot n'affiche que 8 caractères |

## Badges : expertise, « vérifié », affiliations indépendantes (2026-11-21)

| Décision | Raison |
|---|---|
| `personality` devient `verified` (même couleur, même rang) ; `personality` reste un alias accepté en entrée et lu en base, jamais écrit | Demande de Jules (catégorie plus large) ; règle expand/contract : réécrire les lignes dans la migration casserait le code déjà déployé pendant le pre-deploy. Une migration contract ultérieure réécrira les lignes et retirera `personality` des contraintes |
| Domaine d'expertise : colonne `badges.expertise`, texte libre en français (≤ 120), réservé à `expert` (`TWR-BDG-027`), effacé quand la catégorie change ; facultatif | Demande de Jules ; texte libre plutôt qu'une liste fermée (domaines trop variés) ; en français comme `label` (service francophone, affiché tel quel) ; facultatif car l'import Wikidata et les badges existants n'en ont pas toujours |
| Import Wikidata : domaine déduit des professions P106 experts par une table restreinte (`WIKIDATA_EXPERTISE`), rempli seulement s'il est vide | Aucun appel en plus (P106 est déjà lu) ; une saisie de l'équipe n'est jamais écrasée |
| Badge et affiliation indépendants : l'affilié n'hérite plus de la couleur de l'organisation ; l'affiliation n'affiche que le logo ; lookup `category`/`color` = badge propre seulement | Demande de Jules : affilié ≠ vérifié ; une coche héritée laissait croire à une vérification du compte lui-même |
| L'organisation parente doit toujours avoir un badge actif affiliable | Son logo à côté d'un pseudo engage Seat 12A : seule une organisation vérifiée peut le prêter ; garde les clés d'organisation et la chute des affiliations quand l'organisation perd son badge |
| Nouvelles couleurs de Jules, en deux variantes : `color` (thème clair, champ inchangé) et `color_dark` (sombre et Dim) ajouté à côté partout | Compatibilité : `color` garde son sens ; X n'a que deux familles de fonds (clair ; sombre et Dim), une seule couleur sombre suffit |
| Logo à côté du pseudo = celui de l'affiliation principale (choisie par l'équipe) ; image = `logo_url` du badge de l'organisation, modifiable par l'équipe ; lookup liste aussi toutes les affiliations actives (5 au plus) | Plusieurs organisations possibles mais une seule place à côté du pseudo ; réutilise `is_primary` et `logo_url` existants (pas de nouvelle table) ; borne la réponse du lookup |

## Notes manuelles sans IA (2026-11-16)

| Décision | Raison |
|---|---|
| Une note manuelle crée un **brouillon** relu comme les autres (salon des cases, E11), jamais une publication directe | Garde la relecture à quatre yeux et un seul circuit de publication ; un éditeur peut valider sa propre note d'un clic |
| Relecteurs et éditeurs peuvent écrire une note (`cases:review` + `cases:create`) | Le relecteur rédige, l'éditeur publie : même partage que pour les brouillons du pipeline |
| Post absent de la base : lecture par la plateforme dans un job `factcheck.manual` (aucun modèle), pas de texte saisi à la main | Un texte saisi par l'équipe n'est pas une lecture de la plateforme : le marquer `platform` serait faux |
| L'affirmation est saisie en français ; groupe N4 sans embedding ni enquête | Simplicité ; N4 interdit toute réutilisation directe sans relecture. Les variantes reformulées ne profitent pas du verdict (limite assumée) |
| La traduction automatique des versions manquantes reste active à la validation | Utile pour l'anglais et la langue du post ; signalée au lecteur (`machine_translated`) ; le texte de l'équipe reste `human` |
| Idempotence par empreinte (auteur, post, contenu) cherchée parmi les verdicts du post, sans index ni migration | Protège du double envoi sans coût de schéma ; la recherche reste bornée au post |

## Lien direct case ↔ brouillon (2026-11-21)

Bug signalé par Jules : « Mark as published » dans le forum renvoyait `TWR-DOS-002` sur
un case validé. Un groupe d'affirmations peut porter plusieurs cases (un par brouillon),
et gate prenait le case le plus récent du groupe au lieu de celui du brouillon.

| Décision | Raison |
|---|---|
| Colonne `cases.verdict_id` (unique), écrite à l'ouverture du case ; toutes les actions d'un brouillon (affichage, revue, publication) visent ce case | Un brouillon n'a qu'un case ; le dernier case du groupe peut appartenir à un autre brouillon |
| Migration 0016 en expand : remplissage par le brouillon du groupe dont `drafted_at` est le plus proche de `created_at` (5 min au plus, un case par brouillon) | Les deux sont écrits dans la même transaction ; dans le doute, pas de lien |
| Case sans lien (ouvert par l'ancien code pendant le déploiement) : utilisé seulement s'il est le seul case non lié du groupe, sinon aucun case | Sûreté : ne jamais agir sur un case incertain |

## Affichage des vérifications sur tous les posts (2026-11-21)

Demande de Jules : un post vérifié hors des filtres n'affichait rien dans l'extension.

| Décision | Raison |
|---|---|
| Index par **boîte de hachage** : l'extension calcule `sha256(ID natif)`, demande la boîte des 4 premiers caractères hex (65 536 boîtes) et compare les hachages complets localement ; `GET /v1/verdict-index/{platform}/{bucket}` | Tower ne reçoit que la boîte, jamais le post ; la réponse reste petite quel que soit le nombre de vérifications (environ 30 par boîte à 2 millions), ce qu'une liste complète ou un filtre de Bloom téléchargé en entier ne permet pas |
| Calcul à la demande par SQL, avec un index sur expression `(platform, substring(sha256(external_id::bytea) FROM 1 FOR 2))`, et cache HTTP 5 minutes + `ETag` | Même règle que la route du verdict (expiration, groupes, rattachements) sans table à maintenir ni risque de désynchronisation ; mesuré à 0,06 ms par boîte sur 200 000 contenus |
| Les filtres ne décident plus de l'affichage, seulement de l'envoi des posts | L'affichage ne révèle plus la navigation ; l'envoi reste limité aux posts filtrés |


## Liste amorce de badges (2026-11-22)

Demande de Jules : badger en masse des listes de comptes (dirigeants, institutions,
médias, personnalités, experts) en respectant la catégorie.

| Décision | Raison |
|---|---|
| Commande `tower badges seed` + liste CSV livrée dans le paquet, plutôt qu'un script collé dans la console Railway | Passe par les cas d'usage (permission, audit, événement), testée, relançable ; un long script collé dans un terminal web est fragile |
| Dry run par défaut ; ID d'abord par Wikidata (P2002 + P6552, gratuit), sinon par l'API X officielle | Un pseudo n'identifie pas un compte ; pas de scraping ; 628 lignes sur 770 gratuites au 2026-11-22 |
| Un ID Wikidata unique est cru sans contrôle (même pour une ligne `review`) ; ID multiples ignorés | Décision de Jules : une erreur y est peu probable ; dans le doute (plusieurs ID), on passe par X |
| Hors Wikidata : coche X obligatoire (`blue`, `business` ou `government`), grise pour une ligne `review` | Décision de Jules ; un compte sans coche est listé (`no_check`) pour l'équipe |
| Wikidata indisponible : arrêt, pas de repli sur X | Aucune dépense non prévue |
| Icônes d'organisation : copiées **une fois** depuis le site officiel (Wikidata P856) et servies par Tower (`badge_logos`, `GET /v1/badges/logos/{sha256}.{ext}`), jamais chargées par l'extension depuis le site de l'organisation ; formats matriciels seulement (jamais SVG) ; `TOWER_PUBLIC_GATE_URL` | Choix de Jules (option gratuite) ; vie privée des utilisateurs de l'extension ; un SVG servi depuis le domaine de Tower pourrait porter du script ; PostgreSQL reste la seule infrastructure (images ≤ 200 kB, adressées par contenu, cache immuable) |
| Pas de logo par l'avatar X (≈ 13 $ pour ~1 270 organisations) ni par le logo Wikidata carré (155 trouvés, dont environ un quart faux à l'échantillon : photos, logos périmés, texte) ; logos = icônes Wikidata (18) + ajout manuel par l'équipe | Décision de Jules (coût) ; dans le doute, pas de logo plutôt qu'un logo faux affiché au nom de Seat 12A |
| ID X figés dans la liste (colonne `x_id`, 3 656 lignes lues sur Wikidata avec les règles de la commande) | Demande de Jules : relecture possible avant `--apply`, plus de dépendance à Wikidata au lancement ; un ID X ne change jamais |
| Logo d'organisation = **icône** (P8972 « petit logo ou icône », sinon P2910), jamais le logo complet P154, dans l'import et dans la liste ; sans icône, pas de logo | Demande de Jules ; un logo complet est illisible en pastille à côté d'un pseudo |
| Affiliés de la liste (demande de Jules) : dirigeants actuels (P169, P488, P1037) des organisations et médias ; employés (P108) des médias et ONG seulement, avec un emploi commencé en 2018 ou après sans date de fin ; fondateurs exclus ; badge `verified` (un élu en fonction reste `institutional`) | Fondateur = qualité permanente sur Wikidata (Musk sortait affilié à OpenAI) ; « employés » d'entreprises = mannequins ou égéries ; dates de fin souvent absentes (Berenson sortait au NYT, quitté en 2010) |
| Extension de la liste par collecte Wikidata (abonnés P8687, tables `classify_wikidata`), pas par des listes écrites de mémoire | Données sourcées avec ID ; un mandat ne compte que s'il est daté (2020 ou après, sans fin), un expert doit avoir un domaine précis |
| Jamais de modification d'un compte déjà badgé, bloqué ou retiré par l'équipe | Une décision de l'équipe l'emporte toujours |
| Contrôle du nom (un mot commun avec le nom affiché ; repli sur le pseudo seulement pour un nom affiché sans alphabet latin) et lignes `review` réservées aux comptes `government` de X | Sûreté : les listes fournies ne sont pas authentifiées ; dans le doute, ne pas attribuer |
| `institutional` seulement pour les personnes en fonction (dont direction de parti), sinon `verified` | Consigne de Jules ; la catégorie vient de la fonction, jamais de l'opinion |
| Domaine des experts en français | Décision du 2026-11-21 (expertise en texte libre français) |

## Qualité des fact-checks après l'export des cases (2026-11-23)

Examen des 85 cases exportées le 2026-11-22 (48 posts) : 75 % de « Non vérifiable »,
sources hors sujet citées dans les notes, « Vrai » bien sourcés rétrogradés, doublons.
Détails dans [sessions/2026-11-23-qualite-fact-check.md](sessions/2026-11-23-qualite-fact-check.md).

| Décision | Raison |
|---|---|
| « Vrai » ou « Faux » : deux origines indépendantes **et** une source primaire **ou** deux sources établies (primaire, secondaire, ou presse / fact-checker / université / revue selon le registre ou la table d'identité, jamais selon le modèle). Remplace « deux origines dont une primaire » (2026-11-10) | La presse est `unrated` et jamais primaire : un décès, une panne ou une candidature rapportés par Reuters et Paris Match sortaient « Non vérifiable » (16 rétrogradations sur 89). La règle reste symétrique et fermée ; deux relais d'une même dépêche comptent pour une origine |
| Recherche web sur tout le web pour les faits d'actualité, citations, conduites et accusations ; restriction aux domaines officiels de la juridiction seulement pour statistique, texte juridique et procédure | Restreindre un fait divers à `gouv.fr` renvoyait des pages électorales sans rapport ; l'élargissement ne se déclenchait jamais (budget) |
| Site officiel du sujet (QID → P856, y compris le parti P102) cherché en premier, puis les articles | Demande de Jules : pour un programme ou une accusation visant une personne ou une organisation, lire d'abord le document officiel, avec prudence (partie prenante pour sa conduite ou son bilan) |
| Textes de loi seulement pour `legal_text` ; `procedure` = fonctionnement général d'une procédure ; une étape d'une affaire (garde à vue, procès) est un fait | Les codes renvoyaient des articles sans rapport (vidéosurveillance en garde à vue, orientation professionnelle) |
| Places réservées aux pages web ; index d'actualités à deux mots communs au moins ; seuil de pertinence BM25 (15 % du meilleur score) | Wikidata (une propriété = un document) et les articles de loi remplissaient le plafond avant le web ; un seul mot commun (« présidentielle ») ramenait n'importe quelle dépêche |
| Revalidation à la demande : nouvelle enquête seulement si un post a rejoint le groupe depuis le verdict ; jamais pour une note manuelle | Chaque expiration rouvrait une enquête et une case en double (cases 10, 11, 85), même pour une blague ou un test |
| Rattachement d'une affirmation hors statistique dont la signature est seulement compatible, si similarité ≥ seuil de rattachement et arbitre « même affirmation » | La même rumeur postée deux fois (similarité 0,99) faisait deux groupes, deux enquêtes et une fusion manuelle ; une statistique reste séparée (définition ou période manquante = autre chiffre) |
| Consignes : 1 à 3 affirmations par post (un sondage = une affirmation), propos rapportés vérifiés comme attribution, jugement à la date du post, aucune source hors sujet citée ni décrite, pas d'horodatage de vérification ni de jargon d'enquête dans la note | Sondage Elabe en 5 cases, « À la Philharmonie, il y a plein d'origines » vérifié comme un fait, GTA 6 « non confirmé » à sa sortie, notes « Au 21 novembre à 18 h 32 UTC, la fiche Wikidata indique une date de naissance » |

## API de lecture des cases pour le site (2026-11-25)

Demande de Jules : un endpoint de statistiques, un détail complet des cases, une
recherche filtrée et paginée. Détails : [api.md](api.md) et
[sessions/2026-11-25-api-site-cases.md](sessions/2026-11-25-api-site-cases.md).

| Décision | Raison |
|---|---|
| Public : cases `published` et verdicts **validés** (actif, remplacé ou périmé) seulement, filtre appliqué dans la jointure SQL | Un brouillon ne doit sortir ni dans un résultat, ni dans un filtre, ni dans un compte |
| Verdict périmé ou remplacé montré avec `verdict_state` et sa date de validation, note seulement si elle est encore validée (mêmes règles que l'extension) | Archive fidèle de ce que l'équipe a publié, sans présenter un verdict ancien comme actuel |
| Ni auteur ni texte du post dans ces réponses ; le site intègre le post depuis `url` | Règle 10 (égalité de traitement) ; payload minimal |
| Pas de raisonnement (`rationale`) ni de passages cités en public : la note et ses liens suffisent | Contenu interne de relecture, non relu pour le public |
| Pagination par pages numérotées avec total (`page`, `per_page` ≤ 100), plafonnée à 10 000 lignes de profondeur | Demande de Jules (pages de recherche du site) ; un compte reste bon marché au volume actuel, la profondeur bornée évite les `OFFSET` géants |
| Recherche texte calculée à la volée (plein texte français + texte original + sous-chaîne), sans nouvel index ni migration | Quelques centaines de cases : un parcours suffit ; un index GIN viendra si le volume l'exige |
| Pas de limite de débit sur ces GET publics : `Cache-Control: public, max-age=300` pour les réponses anonymes | Même choix que `/v1/content/…/verdict` ; un CDN absorbe la charge |
| Filtres de date et chronologie des statistiques sur la date de **création** du case | Colonne indexée ; la date de publication est renvoyée (`published_at`) mais n'est pas une colonne |
| Nouvelles routes absentes des anciens chemins `/v1/dossiers` | Aucun client ancien ne les utilise ; rien à retirer au « contract » |

## Identifiants courts des cases partout (2026-11-25)

Demande de Jules : interne et externe n'utilisent que l'id court, pour que le lien d'un
case tienne dans un post X. Détails : [api.md](api.md#cases) et
[sessions/2026-11-25-ids-courts-cases.md](sessions/2026-11-25-ids-courts-cases.md).

| Décision | Raison |
|---|---|
| Colonne `cases.short_id` unique, figée à la création (8 premiers caractères hexadécimaux du UUID, un de plus par collision), posée par un déclencheur SQL | Un simple préfixe deviendrait ambigu le jour où un case plus récent partagerait ses 8 caractères : un lien déjà publié sur X cesserait de marcher. Le déclencheur remplit aussi les insertions du code déjà déployé (expand) |
| Mêmes 8 caractères que l'affichage existant du bot | Les ids déjà vus sur Discord restent valables |
| Routes des cases : correspondance **exacte** sur `short_id`, UUID complet encore accepté ; réponses avec `short_id` en plus de `public_id` | Transition expand/contract : le site et l'extension déployés lisent encore `public_id`. Contract : retirer `public_id` des réponses quand plus aucun client ne le lit |
| Champ nommé `short_id` (pas `id`) | `id` désigne déjà l'UUID dans d'autres blocs (verdict, brouillon) ; évite toute confusion pendant la transition |
| Cases seulement pour l'instant ; groupes, brouillons et récits gardent l'affichage à 8 caractères avec complétion par préfixe | Seuls les cases partent dans des liens publics ; les autres objets restent internes |

## Niveau des demandes de fact-check de l'équipe (2026-11-25)

Demande de Jules : les demandes depuis le bot seront nombreuses ; une enquête N4 (Opus à
chaque étape, seconde passe du juge) par demande épuiserait le forfait.

| Décision | Raison |
|---|---|
| `TOWER_FC_REQUEST_LEVEL`, `N3` par défaut (`N4` possible) | N3 : profondeur standard (Sonnet), renforcée automatiquement seulement en cas de doute (`TOWER_FC_ESCALATION_THRESHOLD`), plafond de 0,10 $ au lieu de 0,60 $, réutilisation d'un verdict actif permise |
| Une demande N3 sur un contenu déjà extrait relance une enquête si besoin | Sans cela, une demande sur un post déjà vu par le flux de masse ne produirait rien |
| Différence de comportement à connaître : en N3, une affirmation jugée non vérifiable ne produit pas de brouillon (en N4, un brouillon « Non vérifiable » allait à l'équipe) | Règle existante du N3, gardée telle quelle |

## Nouvelle stratégie : l'humain juge, l'IA assiste (Jules, 2026-12-03)

Refonte de la stratégie de Seat 12A. Détails : [strategie.md](strategie.md) et
[methodologie.md](methodologie.md). **Le code n'a pas encore changé.** Ces décisions
remettent en cause, sur décision de Jules, une partie des décisions antérieures des lots
3 à 6 (juge automatique, niveaux, vagues) ; celles-ci restent consignées plus haut comme
historique.

### Décidé par Jules

| Décision | Raison |
|---|---|
| Plus de fact-check systématique par de grands modèles : le jugement revient à l'humain ; un grand modèle seulement sur demande ou ponctuellement | Coût trop élevé, même avec des tokens gratuits ; faire payer les utilisateurs est exclu (personne ne paierait, et c'est incompatible avec la posture d'objectivité) |
| Les petits modèles gardent les tâches automatiques : découpage en affirmations, regroupement, traduction | Peu coûteux et utiles ; le regroupement fait profiter chaque verdict humain à toutes les reprises d'une affirmation |
| Suppression du système de vagues | Apporte peu |
| Simplification forte des systèmes (niveaux et réglages actuels jugés incompréhensibles) | Le système doit être compréhensible et utilisable au quotidien |
| Une méthodologie unique, simple et claire, toujours suivie ; instruction **à charge et à décharge** | Fiabilité et objectivité ; principe repris de l'instruction judiciaire |
| La neutralité est un idéal impossible, mais on doit s'en approcher le plus possible ; traitement explicite du problème de la note exacte mais orientée (une seule facette) | Demande de Jules ; complète la règle « objectif, pas neutre à mi-chemin » du 2026-11-11 |
| Participation réellement ouverte au fact-check, mais avec un système **différent des Community Notes** | Sans différence, le projet n'a pas d'intérêt |
| Un serveur **MCP** : vérification d'une information par l'utilisateur avec son modèle préféré ; outils plus poussés pour l'équipe selon le rôle | Le raisonnement est payé par l'utilisateur, sur son abonnement ; utile au public comme aux vérificateurs |
| L'agent qui utilise le MCP doit être nettement meilleur qu'un modèle à qui l'on donne seulement le tweet, grâce aux outils et à la méthode | Sans gain réel, le MCP ne sert à rien |
| Connexion **obligatoire** pour utiliser le MCP, **quotas par personne** | Contrôle des abus et des coûts par compte plutôt que par adresse IP |
| **Discussions** sur les cases, pour que les gens puissent en débattre | Participation ouverte ; le terme reste « case » (décision du 2026-11-15) |
| Plus de distinction entre l'équipe et les utilisateurs dans la base : un seul type de compte, toutes les actions (cases comprises) par la même API | Simplicité ; la participation ouverte fait de chacun un acteur potentiel |
| Système de permissions conservé ; n'importe qui peut recevoir une permission de la part d'une personne autorisée à gérer les permissions | Les droits suivent la confiance accordée, pas un statut |
| **Rôles comme sur Discord** : créés depuis l'interface par ceux qui ont la permission de gérer les rôles, avec leurs permissions et leurs membres | Gérer les droits sans code ni CLI ; modèle connu de toute l'équipe |
| **Permissions personnelles** à trois états (Refusée, Héritée, Accordée), réservées aux personnes ; un refus l'emporte sur les rôles | Retirer une permission précise à quelqu'un sans lui retirer son rôle, ou en donner une sans créer de rôle |
| Des permissions permettent de contourner la hiérarchie (par exemple gérer ses propres permissions, outrepasser la hiérarchie) | Certaines personnes de confiance doivent pouvoir agir sans être placées tout en haut |
| `staff_members` abandonnée sans reprise de données | Jules est le seul membre actuel ; il reste propriétaire via `TOWER_ADMIN_DISCORD_IDS` |
| On reprend les noms des permissions actuelles, en ajoutant ou modifiant le nécessaire | Continuité avec le code et la documentation existants |
| Cases en instruction visibles par défaut, par une permission du rôle de base que l'on peut décocher | Transparence, réglable sans code |
| Aucune permission codée en dur pour les personnes : même les plus banales viennent d'un rôle et se décochent (seuls les propriétaires et les acteurs non humains gardent des droits fixes) | Tout doit rester réglable depuis l'interface |
| Permissions de gestion des comptes (`users:manage` en plus de `users:read`, `users:restrict`, `users:ban`) | Demande de Jules |
| Permission développeur d'exécution de code à distance sur la base et les services (`ops:execute`), critique | Demande de Jules ; portée exacte à valider (voir les propositions) |
| Permissions critiques protégées par une **session sécurisée** : inaccessibles en connexion normale, ouverture par double authentification (clé de sécurité, code temporaire), expiration à la fermeture de la fenêtre | Une session volée ou laissée ouverte ne doit pas suffire à utiliser une permission critique |
| Modération de contenus X hors périmètre pour l'instant ; type de case `moderation` retiré | Concentration sur le fact-check |
| Inscription au choix parmi plusieurs méthodes, puis liaison d'autres méthodes (réseaux sociaux, services) au même compte | Liberté de l'utilisateur |
| `ops:execute` donne tous les droits (code et requêtes arbitraires sur la base et les services depuis l'application) | Choix de Jules, contre la recommandation d'une console limitée ; d'où la conception renforcée ci-dessous |
| Quatre verdicts : Exact, Trompeur, Faux, Invérifiable (« plutôt vrai » supprimé) | Choisi par Claude, Jules ayant délégué le choix : les fact-checkers s'accordent peu sur les catégories du milieu ; « Trompeur » encadré par une liste fermée de mécanismes |
| Le **contexte** est gardé en plus des verdicts | Demande de Jules ; un contenu exact peut tromper ou se comprendre mal sans information complémentaire |
| **Toutes les actions sont journalisées, même les plus petites** | Traçabilité complète, sécurité, responsabilité de chacun |
| L'anti-escalade (on ne donne que ce qu'on détient) ne se contourne pas, sauf par les propriétaires ; pas de permission « Administrateur » qui ignorerait les refus | Sinon `permissions:manage_self` + un contournement donnerait tout pouvoir à n'importe quel détenteur ; un refus doit rester fiable (proposition validée par Jules) |

### Proposé, à valider par Jules

| Proposition | Raison |
|---|---|
| Positionnement : la communauté instruit, l'équipe tranche selon une méthode publique et signe ; un verdict vaut pour toutes les reprises de l'affirmation | Différence nette avec les Community Notes : preuves plutôt que vote, responsabilité identifiée, unité = affirmation |
| Méthodologie de [methodologie.md](methodologie.md) (étapes, contrôle d'orientation en six tests, pratiques des professionnels de l'enquête, vocabulaire de l'incertitude) | Fondée sur des études et sur les pratiques des magistrats, enquêteurs, analystes et journalistes |
| Trois rôles (contributeur, vérificateur, éditeur), file unique triée par un score aveugle à l'auteur, quatre statuts de case | Remplace niveaux, profils et profondeurs |
| Retrait du juge systématique, du second avis, de l'objection, de l'escalade, de l'ordonnanceur, des signaux de coordination, des niveaux N0 à N4 et des profils de traitement | Conséquence de la décision sur l'IA ; réduit la complexité et la RAM |
| Simplification en deux temps : désactiver par configuration, puis supprimer le code en expand/contract | Compatible avec le code déployé ; réversible au début |
| MCP monté dans gate (`/mcp`), chargé seulement s'il est activé ; mêmes cas d'usage que l'API ; authentification OAuth partagée avec le site et l'extension | Pas de nouveau processus (RAM) ; mêmes permissions, audit et événements |
| Outils du MCP : lecture exacte du post, verdicts existants sur la même affirmation, Atlas, registre des sources, méthode guidée, contrôle des citations, envoi en contribution | Ce qu'un modèle seul n'a pas ; gain à mesurer par un banc d'essai avec et sans MCP |
| Quotas sur ce qui coûte (lectures X, contrôles de citations, Atlas, petit modèle hors cache, demandes et contributions) ; simple limite de débit sur les lectures en base | Coût maîtrisé sans gêner la consultation |
| Garde-fous du MCP : verdict Seat 12A et conclusion du modèle toujours distingués ; contribution rattachée à une personne ; contenu des posts balisé comme non fiable ; protections SSRF du contrôle des citations | Éviter qu'un modèle attribue ses conclusions à Seat 12A ; injection de prompt ; sécurité |
| Discussions : un fil par case ; messages typés (question, élément à charge, élément à décharge, objection de méthode, demande de correction, commentaire) ; un élément sourcé peut être versé au case ; ni vote ni score public ; réponse motivée obligatoire aux objections de méthode et demandes de correction ; droit de réponse de l'auteur du post (compte X lié et vérifié) ; règles publiées, sanctions graduées, quotas, mode lent ; forum Discord gardé comme espace interne | La discussion alimente l'instruction sans devenir un vote déguisé ; même refus de la popularité que pour les verdicts ; contre-pression |
| Calcul : (permissions des rôles ∪ « Accordée ») − « Refusée » ; rôle de base attribué à tout compte (comme `@everyone`) ; hiérarchie des rôles comme sur Discord, vérifiée par gate ; anti-escalade conservée ; administrateurs codés en dur devenus propriétaires intouchables ; option d'affichage public d'un rôle ; rôles Seat 12A non synchronisés avec ceux du serveur Discord ; suppression de `staff_members` en deux déploiements (plus lue, puis supprimée) | Fidèle au modèle Discord demandé ; gate reste la seule autorité ; pas de verrouillage possible ; compatible avec le code déployé |
| Catalogue des permissions de [strategie.md](strategie.md) (section 5) : nouvelles `cases:contribute`, `cases:respond`, `queue:manage`, `discussions:post`, `discussions:moderate`, `users:restrict`, `users:ban`, `roles:manage`, `hierarchy:bypass`, `quotas:manage` ; renommées `factcheck:request` → `factcheck:ai_request`, `staff:read` → `users:read` ; retirées `profiles:*`, `levels:override`, `staff:manage` ; anciens noms acceptés pendant la transition | Couvre les nouveaux besoins (participation, discussions, sanctions, rôles) ; les permissions liées aux niveaux et profils disparaissent avec eux |
| Permissions de contournement : `permissions:manage_self` (existante) et `hierarchy:bypass` (rangs égaux ou supérieurs, jamais les propriétaires) ; permissions sensibles signalées dans l'interface, chaque usage journalisé et notifié aux propriétaires | Contourner la hiérarchie reste exceptionnel et visible |
| Rôle « Visiteurs » modifiable pour les personnes non connectées, limité à la lecture (et aux demandes et signalements de badges) ; `cases:read_public`, `cases:read`, `discussions:read` (nouvelle), `registry:read`, `badges:read_public`, `badges:submit` attribuables et dans les rôles de départ ; bandeau « En instruction » et verdict proposé masqué avant validation | Applique « tout se décoche » aux anonymes sans rattacher d'écriture à une personne inconnue ; limite le risque de voir citer un travail en cours |
| Permissions critiques : `roles:manage`, `permissions:manage_others`, `permissions:manage_self`, `hierarchy:bypass`, `users:manage`, `users:ban`, `quotas:manage`, `ops:execute` ; liste fixée dans le code | Ce sont celles qui donnent du pouvoir sur les autres ou sur le système |
| Session sécurisée : WebAuthn (clé de sécurité, clé d'accès) ; TOTP accepté sauf pour `ops:execute` ; ni SMS ni e-mail ; second jeton côté serveur, cookie `HttpOnly`/`Secure`/`SameSite=Strict` ; signal de présence de la fenêtre (révocation après une à deux minutes sans signal), inactivité courte et durée maximale ; reconfirmation par clé pour `ops:execute`, `users:ban` et suppression de compte ; jamais par le MCP ni par le bot ; alertes aux propriétaires ; journal en ajout seul chaîné par empreintes ; propriétaires soumis aux mêmes règles | WebAuthn résiste au hameçonnage ; un cookie de session est restauré par les navigateurs, d'où le signal de présence ; un agent d'IA ne doit jamais tenir une permission critique |
| `ops:execute` : exécuteur séparé (service hangar `ops` sur un réplica dédié, seul détenteur des accès élevés) ; chaque commande signée par clé de sécurité (empreinte de la commande dans le défi WebAuthn, vérifiée par l'exécuteur lui-même) ; usage unique, validité d'environ une minute ; écritures d'abord en transaction annulée, puis seconde signature ; quatre yeux dès deux détenteurs ; journal et alerte | Même un gate compromis ne peut pas fabriquer une commande sans la clé physique ; les dégâts possibles restent concentrés sur un seul service |
| Méthodes de connexion de départ : X, Discord, Google, Apple, GitHub, e-mail vérifié, clé d'accès ; données minimales ; identités stockées par ID ; liaison avec connexion récente, une identité pour un seul compte, dernière méthode non retirable ; quotas progressifs selon l'ancienneté, les contributions acceptées et les méthodes liées ; limite d'inscriptions par IP ; e-mails jetables refusés | Laisser le choix facilite les comptes multiples : les quotas progressifs compensent |
| Journal unique des actions : toutes les écritures (personnes, services, système), toutes les actions en session sécurisée lectures comprises, les lectures de données personnelles, les tentatives refusées ; pas de journal par personne des consultations de pages publiques (compteurs agrégés) ; écrit dans la transaction de l'action ; rôle PostgreSQL limité à l'insertion, chaînage par empreintes des actions critiques ; consultation avec `audit:read` (critique), chacun voit ses propres actions ; partitionné par mois, durée de conservation à fixer ; reprend `case_events` et les historiques existants | Une entrée par action, infalsifiable par l'application ; minimisation des données (RGPD, règle 9) pour la navigation publique |
| Contexte : second axe indépendant (aucun, utile, nécessaire) avec les 15 types existants ; la liste des types sert aussi de liste des mécanismes du « Trompeur » ; cohérence : « Trompeur » toujours avec contexte nécessaire, « Exact » jamais ; une note de contexte porte sur l'affirmation, jamais sur l'autre versant du débat, et passe le contrôle d'orientation | Réutilise le système existant ; une seule liste fermée au lieu de deux ; le contexte est le principal point d'entrée du biais de la facette |
| Les trois rôles proposés (contributeur, vérificateur, éditeur) deviennent de simples rôles créés par défaut, modifiables | Cohérent avec les rôles libres |
| Ordre : méthodologie, simplification, comptes et OAuth, MCP, outils de participation | La connexion obligatoire fait des comptes un prérequis du MCP |

### Questions tranchées

Toutes les questions ouvertes ont reçu une réponse le 2026-12-03 (voir les lignes
ci-dessus). Les propositions sans objection de Jules sont adoptées et restent
modifiables.

## Session 1 de la refonte : simplification (2026-12-03)

| Décision | Raison |
|---|---|
| Le code retiré est **supprimé** directement (pas désactivé par configuration) ; les tables et colonnes ne sont plus écrites et partent en session 2 (contract) | Plan de refonte ; moins de code à adapter ensuite ; schéma compatible avec le code déployé |
| Seule la demande explicite de l'équipe (`factcheck.request`, `/factcheck`, `POST /v1/factcheck/requests`) lance une enquête ; l'extraction des comptes suivis et du flux de masse crée des groupes `dormant` (regroupement et réutilisation des verdicts conservés) | Grand modèle sur demande seulement |
| La colonne `level` reste comme **voie de traitement interne** (N1 flux de masse, N3 ciblé ou demande, N4 demande renforcée) pour les budgets et les clés d'idempotence ; plus de niveau visible, de forçage, de profil ni de promotion | Évite une migration lourde ; nettoyage avec le contract |
| Profil fixe `default_profile(settings)` ; plus de lecture de `processing_profiles` | Profils retirés |
| Une demande sur un contenu déjà rapproché garde les indications E3 (`outdated`, `external_factchecks`) dans les drapeaux de l'enquête | Ne pas perdre l'information de l'appariement |
| Cases `moderation` : création refusée (`TWR-DOS-009`), valeur conservée pour les lignes existantes ; contrainte `CHECK` inchangée jusqu'au contract | Modération hors périmètre |
| `profiles:read`, `profiles:manage`, `levels:override` : dépréciées, ni accordables ni dans les rôles | Fonctions retirées ; anciennes attributions toujours lisibles |

## Session 2 de la refonte : comptes, rôles, permissions, journal (2026-12-03)

| Décision | Raison |
|---|---|
| Contract de la session 1 (migration 0020) : tables `processing_profiles`, `level_overrides`, `router_models`, `confidence_models`, `scheduler_runs`, `narratives*` et colonnes `claim_groups.priority`, `level_changed_at`, `below_threshold_since`, `content_extractions.narrative_id` supprimées ; les cases `moderation` existants deviennent `fact_check` puis la valeur sort du `CHECK` | Session 1 déployée (confirmé par Jules) ; aucune ligne perdue |
| Un ID Discord inconnu qui agit par le bot reçoit un **compte au premier usage** (rôle de base) au lieu d'un refus | « Tout le monde a un compte » ; le bot reste un client de gate |
| Journal des actions branché sur `events.publish` (même transaction), plus les refus journalisés par gate ; pas d'ajout par cas d'usage | Mécanisme commun demandé par le plan ; règle n° 2 déjà respectée partout |
| `content.ingested`, `content.verified`, `claim.extracted` non journalisés quand aucune personne n'en est à l'origine | Le flux de masse doublerait chaque écriture d'ingestion ; déjà dans `events` |
| Insertion seule par **trigger** (refus de `UPDATE`/`DELETE`) plutôt que par rôle PostgreSQL ; chaînage des actions critiques ; rétention par suppression de partitions | Sur Railway l'application est propriétaire des tables : un `REVOKE` serait sans effet |
| `id` du journal par séquence, pas par colonne identité | Identité sur table partitionnée : PostgreSQL 17 seulement |
| Rétention unique de 24 mois (`TOWER_AUDIT_RETENTION_MONTHS`) ; IP non stockée | Rétention différenciée et IP réservées à la session 3 (actions critiques, refus du second facteur) |
| `cases:read` reste chez les relecteurs : ni dans le rôle de base ni dans Visiteurs avant la session 4 | Le verdict proposé n'est pas encore masqué avant validation ; dans le doute, ne pas exposer |
| `registry:read` dans Visiteurs dès maintenant | Registre public par transparence (catalogue adopté) |
| La publication des filtres de l'extension passe de `staff:manage` à `watchlist:write` | `staff:manage` disparaît ; ces filtres relèvent de la surveillance |
| Personnes privées de `events:read` (non attribuable) : un curseur d'événements n'est plus lisible au nom d'une personne par le bot | Permission propre aux services |
| `Actor.system` est propriétaire et au-dessus de tous les rôles | CLI et processus internes (création de comptes, attribution de rôles) |
| `staff:read` → `users:read`, `staff:manage` → `roles:manage`, `factcheck:request` → `factcheck:ai_request` : anciens noms acceptés ; `profiles:*` et `levels:override` retirées de l'énumération (ignorées) | Jetons de service stockés encore valides |

## Session 3 de la refonte : connexion, session sécurisée, OAuth, exécution à distance, quotas (2026-12-04)

| Décision | Raison |
|---|---|
| Les permissions critiques ne sont **jamais** utilisables par le bot ou un client OAuth, propriétaires compris ; seuls le site en session sécurisée, la CLI et le système les exercent (`TWR-AUTH-006`) | Plan de la session 3 ; un jeton volé ou un bot compromis ne doit rien pouvoir de critique |
| Identités X et Discord dans `account_links` (BIGINT, déjà utilisées par le bot) ; Google, Apple, GitHub et e-mail dans `account_identities` | Pas de migration des liens existants ; règle des ID en BIGINT |
| WebAuthn par la bibliothèque `webauthn` (import paresseux) ; TOTP en bibliothèque standard ; secrets TOTP chiffrés AES-GCM | Pas de vérification de signature maison ; RAM de gate inchangée au repos |
| Session sécurisée = session **enfant** de la session normale, une seule à la fois, cookie séparé `SameSite=Strict` sans durée, second jeton côté serveur | Révoquer la session normale coupe la session sécurisée ; fermeture du navigateur = fin |
| Lien de connexion par e-mail : page avec bouton POST | Les scanners de liens des messageries ne consomment pas le lien |
| Limite de créations de compte par empreinte d'IP à clé (jamais l'IP brute) ; échecs de second facteur comptés dans une transaction séparée ; quotas internes absents du catalogue | Le refus ne doit pas annuler le comptage ; pas de donnée personnelle superflue |
| CSRF : contrôle de l'en-tête `Origin` sur les écritures par cookie, contre `TOWER_WEB_URL` et `TOWER_CORS_ORIGINS` (pas de nouvelle variable) | Simple et suffisant avec `SameSite` |
| OAuth : documents de métadonnées de client (CIMD) **et** enregistrement dynamique (DCR, limité) ; portée unique `tower` ; l'API REST n'accepte que l'audience `TOWER_PUBLIC_URL`, le MCP aura `…/mcp` ; page de consentement servie par gate | Spécification MCP 2026-07-28 (CIMD recommandé, DCR encore utilisé) ; audiences séparées contre la réutilisation de jetons |
| Rafraîchissement OAuth avec rotation ; réutilisation d'un jeton = révocation de toute la famille ; un code d'autorisation échoué reste consommé | OAuth 2.1 pour les clients publics |
| Exécution à distance : clés de confiance authentifiées par HMAC de l'exécuteur `ops`, déclarées par CLI sur son réplica ; barrière de nonces en mémoire ; Python en sous-processus `-I` ; une instruction SQL par commande ; session sécurisée ouverte par clé exigée | Gate compromis ne peut ni ajouter de clé ni rejouer ; voir [ops.md](ops.md) |
| Bannissement : reconfirmation par clé (`POST /v1/auth/confirmations`) ; suppression de compte non implémentée | Hors besoin immédiat ; la permission existe déjà |
| Pas de `python-multipart` : formulaires lus par un analyseur borné (16 Ko) | Une dépendance de moins, RAM et surface réduites |
| Tests sur l'image Docker `pgvector/pgvector:0.8.1-pg16` | pgvector d'Ubuntu trop ancien (`TWR-FCK-035`) |
| Contract : `staff_members` supprimée (migration 0022) | Plus lue depuis la 0021 |

## Session 4 de la refonte : nouveau circuit des cases (2026-12-04)

| Décision | Raison |
|---|---|
| Statuts `requested`, `investigating`, `reviewing`, `published`, `closed` ; anciens statuts gardés dans le `CHECK` et lus comme leur équivalent (`normalize_status`), lignes converties par la migration 0023 ; `validated` devient `published` (lien X éventuellement absent) | Expand/contract ; « Publié » signifie désormais « validé par un éditeur », la publication sur X est un marqueur séparé |
| `reviewing` et `published` ne s'atteignent que par la soumission et la validation du verdict, jamais par `POST /transitions` | La méthode (tests d'orientation, preuves, relecture) ne peut pas être contournée |
| Quatre verdicts sur les valeurs existantes (`true`, `misleading`, `false`, `unverifiable`) ; `mostly_true` reste lisible sur les anciens verdicts seulement | Compatibilité de l'API publique et de l'extension |
| Le verdict du case vit dans `case_verdicts` (versions) ; à la validation, un verdict actif du pipeline est créé pour le groupe d'affirmations lié | L'API publique (`/v1/verdicts`, extension) et la réutilisation continuent de fonctionner sans changement |
| Score de file : `10·ln(1+demandes) + 4·log10(1+portée) + 25 si risque + ancienneté (≤ +12) + ajustement` ; une demande par personne ; un case ouvert par un service part de 0 demande | Critères publics, aveugles à l'auteur, lisibles composante par composante |
| Un contenu qui a déjà un case ouvert n'en reçoit pas d'autre : la demande le rejoint ; un brouillon du grand modèle sur ce contenu devient une note proposée `ai_assisted` | Pas de doublon dans la file ; le résultat du modèle est une contribution, jamais un verdict |
| Exigence de preuve vérifiée à la soumission pour `true` et `false` : une source primaire ou deux origines indépendantes, hors partie prenante et hors compétence | Méthodologie, étape 5 |
| Une approbation ne compte que pour la version soumise qu'elle a vue (renvoi puis nouvelle soumission : approbations annulées) ; ni le relecteur ni le valideur ne sont l'auteur | Quatre yeux réels |
| Corrections : `clarification`, `substantive`, `verdict_change`, publiées directement par `cases:decide` avec raison publique ; journal `GET /v1/corrections` | Méthodologie, section 10 ; pas de seconde relecture pour une correction |
| `cases:read` ajouté au rôle de base (migration 0023), pas encore au rôle « Visiteurs » | Le verdict proposé est masqué ; les réponses anonymes sont mises en cache et l'extension lit sans compte : ouverture aux anonymes à décider avec le site |
| Palier de quota lié aux contributions acceptées branché (preuves et notes acceptées) | Point ouvert de la session 3 |
| Tests de cette session écrits mais **non exécutés** sur PostgreSQL : pgvector ≥ 0.7 introuvable dans le conteneur (installation refusée) | Voir le résumé de session ; à exécuter avant déploiement |

## Session 5 de la refonte : discussions des cases (2026-12-04)

> **Remplacée** par « Discussions simplifiées » ci-dessous (messages typés, réponses obligatoires, droit de réponse, versement, signalements et mode lent retirés). Les décisions sur la restriction des comptes et le contract de la session 4 restent valables.

| Décision | Raison |
|---|---|
| Types de message en anglais dans l'API : `question`, `refutes` (à charge), `supports` (à décharge), `method_objection`, `correction_request`, `comment` | `refutes`/`supports` reprennent les côtés des éléments d'instruction : le versement au case est direct |
| Un seul niveau de fil (une réponse à une réponse est rattachée au message de départ) | Lisible, sans arbre de débat à modérer |
| Réponse de l'équipe portée par le message (`pending` / `accepted` / `rejected` + texte motivé obligatoire), révisable | Compteur « en attente / traitées » par une seule requête ; la révision reste au journal |
| Pas de modification ni de suppression d'un message par son auteur | Un débat sur les preuves doit rester vérifiable ; la modération masque avec un motif public |
| Message masqué : place, type et motif gardés, texte et lien retirés (modérateurs : tout) | Transparence de la modération |
| Fermeture temporaire : motif et fin obligatoires (30 jours au plus) ; les demandes de correction restent ouvertes ; les modérateurs écrivent toujours | Stratégie, section 6 |
| Mode lent par compte et par fil, sans effet sur l'équipe (`cases:respond`) et les modérateurs | L'équipe doit pouvoir répondre aux objections |
| Signalement : `discussions:read` et un compte, un par message et par compte ; maintenu = message masqué, tous les signalements du message traités ensemble | Un compte restreint peut encore signaler un abus |
| Versement au case : par l'auteur du message ou un vérificateur (`cases:review`), une seule fois, élément sourcé seulement, via `add_evidence` (mêmes règles, quota `contributions.submit`) | Passerelle vers les contributions sans circuit parallèle |
| Droit de réponse : compte X lié par OAuth = vérifié ; comparaison avec l'auteur du contenu du case | Pas de vérification manuelle à maintenir |
| Restriction d'un compte : `accounts.restricted_until` (au plus un an) ; retire `discussions:post`, `cases:contribute`, `cases:create` tant qu'elle court | « Suspendre temporairement l'écriture » (stratégie, section 5) |
| Notifications Discord : objections, demandes de correction et signalements seulement, dans le canal des cases ; aucun message recopié dans le forum | Bruit et modération (stratégie, section 6) |
| Contract de la session 4 dans la migration 0024 : `ck_cases_status` sur les cinq statuts | Le code déployé n'écrit plus les anciennes valeurs depuis la session 4 |
| Une source relevée par le juge (modèle) ne compte plus pour la corroboration (affichée, mais tier d'origine pour l'indépendance) | Le statut d'une source ne vient jamais d'un modèle ; test existant qui échouait |
| Une demande d'IA dédoublonnée ne consomme pas le quota `factcheck.ai_request` | Défaut trouvé en exécutant enfin les tests de la session 4 |

## Session 6 de la refonte : serveur MCP (2026-12-04)

| Décision | Raison |
|---|---|
| Serveur MCP écrit dans gate (`gate/mcp/`), sans le SDK Python officiel : JSON-RPC sur Streamable HTTP, réponses JSON uniques (pas de SSE) | Quelques centaines de lignes, aucune dépendance ni RAM en plus ; rien à diffuser en flux (outils courts) |
| « Double ère » : révision moderne `2026-07-28` (sans état, `_meta` par requête, en-têtes `MCP-Protocol-Version`/`Mcp-Method`/`Mcp-Name` vérifiés, `server/discover`) **et** révisions `2025-11-25`, `2025-06-18`, `2025-03-26` (`initialize`, servi sans état, aucun `Mcp-Session-Id`) | Spécification vérifiée le 2026-12-04 ; les clients du marché ne sont pas tous passés à la révision moderne |
| Connexion obligatoire, y compris pour `server/discover` et `initialize` : jeton OAuth d'audience `…/mcp` seulement ; 401 avec `WWW-Authenticate` (`resource_metadata`) | Un client découvre le serveur d'autorisation par ce 401 ; audiences séparées REST / MCP |
| Origine vérifiée : sans `Origin` admis (clients serveur) ; sinon origines du site et `TOWER_MCP_ALLOWED_ORIGINS`, 403 ailleurs | Exigence de la spécification (DNS rebinding) |
| Outils visibles et appelables selon les permissions effectives de la personne (jamais les critiques, déjà dormantes par OAuth) ; quota `mcp.calls` par appel d'outil (pas pour la liste ni la découverte) | Plan, session 6 |
| `read_post` lit la base de Tower seulement (aucun appel à l'API X, aucun scraping) ; un post inconnu renvoie vers `request_factcheck` | Coût de l'API X et règle « aucun scraping » |
| Aucun outil ne renvoie l'auteur d'un post (ni pseudo, ni identifiant) ni un niveau de traitement | Règle « les modèles ne reçoivent jamais l'auteur » |
| `atlas_lookup` n'interroge que l'Atlas local (index des actualités, miroir LEGI, faits de référence validés) | Aucun appel payant (recherche web, API) déclenché par un modèle tiers ; le modèle de la personne fait sa propre recherche |
| `check_citation` : `HttpFetcher` (SSRF, robots.txt, 2 Mo), page en cache `source_cache` (24 h ; échec 10 min), quota `citations.check` à la lecture réelle seulement ; correspondance normalisée (`found`, `close_match`, `partial`, `not_found`) ; PDF non lus | Protections existantes réutilisées ; une page déjà lue ne coûte rien |
| Garde-fous : texte tiers balisé `{"untrusted": …}`, verdict de Seat 12A seulement dans `seat12a_verdict`, consignes du serveur qui le rappellent ; contribution toujours marquée « préparée avec une IA » et rattachée à la personne | Injection de prompt ; ne pas attribuer à Seat 12A une conclusion du modèle |
| Banc d'essai `tower mcp bench` : boucle d'outils neutre vis-à-vis du fournisseur (une étape JSON : appeler un outil ou conclure), outils exécutés par le même code que `/mcp` ; notes : justesse, validité des citations (vérifiées par `check_citation` dans les deux bras), part de sources primaires ; modèle factice déterministe avec `TOWER_LLM_FAKE=1` | Les adaptateurs de modèles n'exposent que des sorties structurées ; la mesure réelle demande des clés |


## Discussions simplifiées (2026-12-04, demande de Jules)

| Décision | Raison |
|---|---|
| Discussions réduites à : messages simples, réponses, réactions, gestion des messages (`discussions:moderate`), fermeture de la discussion d'un case (`discussions:moderate`) ; retirés : types de message, réponse obligatoire de l'équipe, droit de réponse, versement au case, signalements, mode lent, notifications Discord | Demande de Jules : « beaucoup trop compliqué » |
| Retrait en expand/contract : la migration 0025 ajoute réactions et mentions et donne une valeur par défaut à `kind` ; les colonnes et la table retirées restent jusqu'à une migration contract, après déploiement | On ignore si la 0024 est déjà en production ; jamais de suppression en une étape |
| Codes `TWR-DSC-004`, `006` à `010` dépréciés, nouveaux `013` (réaction invalide) et `014` (trop de réactions) | Un code n'est jamais réutilisé |
| Texte en Markdown stocké tel quel, rendu et assaini par le client | Le serveur ne produit pas de HTML |
| Mentions `<@id_compte>` et `<#id_court>`, enregistrées seulement si elles existent (20 de chaque au plus) | Syntaxe sans ambiguïté avec le Markdown ; base des futures notifications |
| Réactions : un emoji ou un `:code:`, une par personne et par emoji, 20 emojis différents par message ; aucun effet sur l'ordre du fil ni sur un verdict | Les réactions ne doivent pas devenir un vote |
| Fermeture : jusqu'à réouverture ou jusqu'à une date (un an au plus), motif facultatif ; les modérateurs écrivent toujours | Plus simple que la fermeture temporaire obligatoire |
| Pas de modification ni de suppression par l'auteur | Non demandé ; à ajouter si le site en a besoin |


## Métadonnées client OAuth tolérantes (2026-12-05)

| Décision | Raison |
|---|---|
| Les `grant_types` inconnus d'un client OAuth sont ignorés au lieu d'être refusés ; `authorization_code` reste obligatoire | Le document client de Claude (`https://claude.ai/oauth/mcp-oauth-client-metadata`) déclare aussi `jwt-bearer` et la connexion échouait (« Unsupported grant_types ») ; `/oauth/token` n'accepte de toute façon que `authorization_code` et `refresh_token` |

## MCP : tout ce que la personne peut faire (2026-12-05, demande de Jules)

| Décision | Raison |
|---|---|
| Le MCP expose toute action de l'API permise à la personne, sauf les permissions critiques : deux outils génériques `list_actions` / `call_action` tirés du schéma OpenAPI, en plus des outils dédiés | Demande de Jules ; une liste de 130 outils coûterait du contexte à chaque requête et dégraderait le choix du modèle ; le catalogue suit l'API sans maintenance |
| Exécution dans le processus (transport ASGI) avec l'acteur déjà authentifié par `/mcp` dans une variable de contexte, jamais par un jeton REST | Mêmes validation, permissions, quotas, audit et événements que le site ; l'audience REST reste fermée aux jetons MCP |
| Verdict publié par le MCP : indiqué dans l'audit seulement, pas publiquement ; `ai_assisted` forcé dans les corps qui le prévoient | Choix de Jules : la personne qui publie reste responsable, comme sur le site |

## Enquêtes par grand modèle désactivées (Jules, 2026-12-05)

Constat : environ 6 € de crédit OpenAI consommés d'un coup le 2026-12-05. Des demandes de
test d'enquêtes, bloquées en file par des `429` OpenAI depuis le 2026-11-25 (crédit
épuisé, réessai sans fin), sont parties à la recharge : enquêtes N3 renforcées avec second
avis et objection (`gpt-5.6-sol`), puis brouillons ouverts en cases par `drain_quota`.

| Décision | Raison |
|---|---|
| Interrupteur `TOWER_FC_AI_INVESTIGATIONS`, `false` par défaut : aucune enquête par grand modèle ; une demande lit et extrait seulement | Demande de Jules (« déconnecter les enquêtes automatiques ») ; applique la stratégie « l'humain juge » sans attendre la suppression du code |
| Un job d'enquête encore en file termine l'enquête en `failed` sans appel de modèle | Vider le stock sans dépense, sans purge manuelle de la file |
| `drain_quota` n'ouvre plus de case pour les brouillons en attente quand l'interrupteur est coupé | Les anciens brouillons IA n'encombrent plus la file de relecture |
| Demande IA sur un case refusée avec `TWR-FCK-051` (409) | Réponse claire au lieu d'une demande acceptée qui ne produirait rien |

## Retour d'expérience du MCP sur une enquête (Jules, 2026-12-05)

Suggestions venues d'une enquête réelle par le MCP. Faits : 1 à 9, 11, 12 (citations
courtes et dates), 16 à 18. Reportés : voir le résumé de session.

| Décision | Raison |
|---|---|
| Valeurs fermées du verdict publiées en `enum` (schéma de `PUT /verdict`, outils MCP) et décrites dans `get_method` (`values`) | Une IA (ou un humain) ne devine plus les types de contexte |
| Toutes les erreurs d'un coup : `verdict_problems` pour la méthode, toutes les erreurs d'arguments pour les outils MCP (`details.problems`) | Un seul aller-retour au lieu de cinq |
| Outils dédiés `save_verdict_draft`, `check_verdict_readiness`, `submit_verdict` ; jamais de validation (`cases:decide`) par le MCP | Distinguer clairement verdict et proposition de note ; la publication reste humaine |
| Vérification à blanc aussi dans l'API (`POST /verdict/check`) | Même contrôle pour le site |
| Avertissements non bloquants : cadrage qui répète l'affirmation, trou chronologique (J-15 à J+3), éléments acceptés contraires | Conseils de méthode ; bloquer créerait des faux positifs |
| Historique des brouillons par révision et noms de champs, sans valeurs | La règle « l'historique ne porte jamais la véracité d'un brouillon » reste vraie |
| Citation courte (moins de 8 caractères) : correspondance exacte seulement | Une correspondance approchée sur un chiffre ne prouve rien |

## Retour d'expérience du MCP : la suite (Jules, 2026-12-05)

Points restants de la même liste (7, 10, 12, 13, 14, 15, 16, 19, 20, 21).

| Décision | Raison |
|---|---|
| Réponse écrite par test d'orientation (`orientation_notes`) : avertissement si un test est coché sans réponse, pas de blocage | Motiver sans bloquer un brouillon ; la relecture humaine tranche |
| L'auteur seul corrige ou retire sa contribution ; un retrait = `rejected` avec motif fixe (pas de suppression) ; un élément accepté corrigé par un autre que l'enquêteur repasse en relecture | Traçabilité ; une correction ne contourne pas la décision de l'enquêteur |
| PDF lus par pypdf (pur Python, importé seulement à la lecture d'un PDF), 80 pages au plus ; pas d'OCR | Rapports officiels souvent en PDF ; gate reste léger au repos |
| Liens t.co développés lus dans `entities.urls` de l'API X (déjà payée), `unwound_url` de préférence ; aucun appel supplémentaire | Savoir où pointe un lien sans scraping ni coût |
| Droit étranger par adaptateurs officiels gratuits déjà existants (Fedlex, Justice Laws, EUR-Lex) et nouveau BOE (Espagne, version en vigueur à la date demandée) | Sources primaires, en cache, sans clé |
| CENDOJ (jurisprudence espagnole) **écarté** | Aucune API publique : il faudrait scraper, ce qui est interdit (règle 9) |
| Filtre de dates de la presse locale : 366 jours au plus | Requête bornée sur l'index |
| Propositions de rang de source (`source_registry_proposals`) : rien n'entre au registre sans décision `registry:write` ; une proposition en attente par personne et domaine | Le registre reste humain ; le motif porte sur le processus éditorial, jamais sur l'orientation |
| Filtre `context_type` (un des types suffit) sur la recherche publique et le MCP | Retrouver des exemples publiés d'un même mécanisme |
| `add_evidence_batch` : 10 éléments, une transaction par élément | Une erreur sur un élément n'annule pas les autres |
| `lint_note` : erreurs seulement pour la longueur et les liens ; le reste en avertissements, en fr et en | Les listes de mots ne savent pas lire le contexte : elles conseillent, la relecture décide |

## Renvoi de relecture par `POST /transitions` (2026-12-05, accord de Jules)

| Décision | Raison |
|---|---|
| Quitter `reviewing` sans validation (vers `investigating` ou `closed`) remet le verdict `submitted` en `draft`, quel que soit le chemin (relecture ou `POST /transitions`) | Sinon le case restait bloqué : verdict ni modifiable, ni resoumis, ni relu (cas réel `36c64b55`) |
| Le renvoi par l'enquêteur lui-même via `POST /transitions` reste permis (retrait de sa soumission avant relecture) ; il ne vaut pas relecture | La règle « jamais son auteur » vise la relecture et la validation, pas le retrait ; le motif est obligatoire et tracé |
| Réparation des données existantes par une migration de données (0027), irréversible | Débloquer les cases déjà coincés sans intervention manuelle en base |

## Relecture allégée et dossier en un appel (2026-12-05, demande de Jules)

Constat de Jules : le circuit d'un case est trop long quand la plupart des dossiers sont
préparés par le MCP et vérifiés par des humains (environ 73 champs pour un case courant,
trois passages : enquêteur, relecteur, éditeur).

| Décision | Raison |
|---|---|
| Relecture et validation fusionnées pour un éditeur : `publish: true` sur une relecture `approve` (`cases:decide`) publie dans la même transaction, exactement comme `POST /validate` | Le troisième passage n'apportait rien quand le relecteur est déjà éditeur ; les quatre yeux restent (le relecteur n'est jamais l'auteur) |
| L'approbation d'un vérificateur sans `cases:decide` attend toujours un éditeur ; fusions « seuls les éditeurs relisent » et « toute relecture publie » **écartées** | La première réduit le nombre de relecteurs ; la seconde retire à l'équipe le contrôle de ce qui sort sous le nom de Seat 12A |
| `confirm_orientation` : les six tests confirmés d'un coup, à partir des cases cochées et des réponses écrites de l'auteur | La relecture vérifie les réponses au lieu de recocher six cases ; le test 6 reste écrit |
| Relecture à l'aveugle dans le MCP : `get_case` ne montre jamais le verdict proposé ; l'étape `review` de `get_method` fait former un avis avant `get_review_dossier` ; un verdict différent devient la meilleure objection | Second avis indépendant, déjà préféré à l'objection systématique (contradicteur) ; une IA ancrée sur le verdict trouve toujours une objection |
| L'objection peut être préparée par l'IA **du relecteur**, jamais par celle de l'auteur ; `review_verdict` demande l'accord de la personne avant l'envoi | La relecture reste un jugement humain, signé par la personne |
| `submit_dossier` : prise, cadrage, éléments, verdict et soumission en un appel, chaque étape par son cas d'usage et dans sa transaction, arrêt à la première étape en échec | Moins d'allers-retours d'outils (contexte et quotas de l'utilisateur) sans contourner aucune règle |
| Voie de relecture « express » selon le risque et le verdict, avec contrôle a posteriori par échantillon : **non retenue pour l'instant** | Les trois mesures ci-dessus retirent l'essentiel du travail de saisie sans baisser l'exigence ; une voie à deux vitesses ajouterait de la complexité. À rouvrir si la relecture reste le goulot |

