# Méthodologie de Seat 12A

> **Statut : proposition du 2026-12-03, à valider par Jules.** Ce document fixe la
> méthode que tout fact-check suit, qu'il soit écrit par l'équipe, par un contributeur
> ou préparé avec une IA. Il complète [factcheck/objectivite.md](factcheck/objectivite.md)
> (faits établis, refus du faux équilibre) et [factcheck/biais.md](factcheck/biais.md)
> (biais des modèles). Les études citées sont listées à la fin, avec leurs limites.

## En bref

1. On vérifie des **affirmations**, jamais des personnes ni des intentions.
2. Le verdict suit les **preuves**, pas le consensus, pas le vote, pas l'équilibre.
3. On instruit **à charge et à décharge**, avec la même exigence de preuve pour
   confirmer et pour infirmer.
4. Ce qui la rendrait vraie ou fausse est **décidé avant** de chercher.
5. Chaque fact-check a un **verdict** et un **niveau de contexte** (aucun, utile,
   nécessaire), deux axes indépendants.
6. Une note juste peut quand même être **orientée** : elle passe un contrôle
   d'orientation avant publication (section 6).
7. Choisir quoi vérifier est le **premier biais** : les critères de sélection sont
   publics et aveugles à l'auteur.
8. Nos erreurs sont **corrigées publiquement**, avec l'historique.

La neutralité parfaite n'existe pas. On ne la promet pas ; on rend chaque choix
**visible et contestable** : critères, sources, raisonnement, relecteur, corrections.

---

## 1. Principes

### On juge l'affirmation, pas la personne

Le verdict porte sur ce qui est dit, pas sur qui le dit, ni sur pourquoi. On n'écrit
jamais « mensonge » : un mensonge suppose une intention, qu'on ne peut pas prouver.
On écrit « inexact », « faux », « trompeur ». La même affirmation reçoit le même verdict
quelle que soit sa source.

### Les preuves, pas l'équilibre

Donner le même poids à deux positions qui n'ont pas le même poids de preuves est une
distorsion, pas une neutralité. L'étude de référence sur le sujet (Boykoff et Boykoff,
2004) montre que la presse américaine, en « équilibrant » le débat sur le climat, a
donné une image fausse de l'état de la science. Le bon critère est celui du **poids
dû** (due weight) des règles d'impartialité britanniques : chaque élément reçoit une
place proportionnée à ses preuves, ni plus ni moins.

### Instruire à charge et à décharge

C'est l'obligation du juge d'instruction en France (article 81 du code de procédure
pénale) : chercher avec le même soin ce qui accuse et ce qui disculpe. On l'applique
tel quel. Le biais le plus discret n'est pas dans le verdict mais dans **l'effort** :
chercher plus fort quand on soupçonne déjà une affirmation d'être fausse, se contenter
d'une source quand elle confirme ce qu'on pense. Règles :

- le seuil de preuve pour « Exact » est le même que pour « Faux » ;
- le case contient **une instruction à charge et une instruction à décharge**, toutes
  deux écrites (section 3, étape 4). Un case sans éléments à décharge cherchés n'est
  pas relu, il est renvoyé.

Ce biais existe aussi chez les modèles d'IA, qui produisent plus volontiers des
recherches pour réfuter que pour confirmer ([factcheck/biais.md](factcheck/biais.md)).

### Le silence n'est pas une validation

Quand une partie seulement des contenus porte un avertissement, les contenus sans
avertissement paraissent **plus** crédibles (« effet de vérité implicite », Pennycook et
al., 2020). Deux conséquences :

- un post sans note de Seat 12A est affiché comme **« non vérifié »**, jamais comme
  rien ;
- on publie aussi des **« Exact »** : dans la même étude, marquer aussi des contenus
  vrais supprime l'effet.

### La transparence remplace la confiance

Personne n'a à nous croire sur parole : chaque fact-check montre ses sources (liens
directs vers les sources primaires), son raisonnement, qui l'a relu, et son historique
de modifications. C'est aussi ce qui permet la participation ouverte : chacun peut
vérifier le travail.

---

## 2. Ce qu'on vérifie, et ce qu'on ne vérifie pas

| On vérifie | On ne vérifie pas |
|---|---|
| Faits passés ou présents : chiffres, événements, citations, attributions, lois, décisions | Opinions et jugements de valeur (« cette réforme est injuste ») |
| La **prémisse factuelle** d'une opinion (« injuste car elle touche 80 % des retraités » : le 80 % se vérifie) | Prédictions (« le chômage va exploser ») ; seules leurs prémisses se vérifient |
| Images et vidéos sorties de leur contexte (date, lieu), quand c'est démontrable | Satire et humour manifestes |
| Ce qu'un lecteur raisonnable **comprend**, y compris l'implicite | Les intentions de l'auteur |

### Découper avant de juger

Un post contient souvent plusieurs affirmations. Les traiter comme une seule est une
erreur classique des fact-checkers (critique d'Uscinski et Butler, 2013). On découpe,
on vérifie chaque affirmation, puis le verdict porte sur le **cœur** du message :
l'affirmation qui porte la conclusion du post.

- Un détail faux qui ne change rien à la conclusion ne rend pas le post « Faux » : c'est
  du pinaillage, et il se pratique facilement contre un seul camp.
- Inversement, un post fait de dix détails exacts au service d'une conclusion fausse est
  « Trompeur ».

### L'interprétation la plus raisonnable, pas la plus facile à réfuter

On vérifie le sens qu'un lecteur ordinaire retient, pas la lecture la plus littérale ni
la plus caricaturale. Si deux lectures raisonnables existent, on vérifie les deux et on
le dit. Réfuter une version déformée d'une affirmation (homme de paille) est une faute
de méthode, même si la réfutation est exacte.

---

## 3. Les étapes

Les mêmes pour tout le monde. Un contributeur peut s'arrêter à n'importe quelle étape
et transmettre son travail.

### Étape 1 : fixer l'affirmation

Réécrire l'affirmation en une phrase **neutre et fidèle** : sans le vocabulaire chargé
de l'original (ni celui du camp d'en face), sans en changer le sens. C'est le texte
qui sera jugé. Les modèles d'IA, comme les humains, changent de verdict selon qu'on
écrit « réforme » ou « casse » ; la reformulation neutre réduit cet effet.

### Étape 2 : écrire à l'avance ce qui la rendrait vraie ou fausse

Avant toute recherche : « elle est exacte si… », « elle est fausse si… », avec
l'indicateur, la période et la source attendue. C'est l'équivalent d'une
préinscription en science : on ne peut plus déplacer les poteaux après avoir vu les
résultats. Si ces conditions sont impossibles à écrire, l'affirmation n'est
probablement pas vérifiable (retour à la section 2).

Les étapes 1 et 2 se font **avant** de lire les réactions au post, les autres
fact-checks et les conclusions des contributeurs, pour ne pas s'y ancrer (démasquage
séquentiel, section 11). On peut changer d'avis ensuite, mais le changement est noté.

### Étape 3 : remonter à l'origine

Trouver la première apparition de l'affirmation et la **source primaire** : la série
statistique, le texte de loi, la vidéo complète, le rapport original, la déclaration
intégrale. Un article qui cite un rapport n'est pas le rapport.

### Étape 4 : instruire à charge et à décharge

1. **Lister les hypothèses**, pas seulement celle qu'on soupçonne : l'affirmation est
   exacte ; elle est fausse ; elle est exacte mais trompeuse ; elle repose sur une
   confusion de bonne foi (mauvais chiffre, mauvaise période, homonyme). C'est la méthode
   des hypothèses concurrentes des analystes du renseignement (section 11).
2. **Chercher à charge** (ce qui la rend fausse) et **à décharge** (ce qui la rend
   vraie), avec le même soin. Les deux séries de recherches et leurs résultats sont
   notées dans le case.
3. **Chercher les preuves qui départagent.** Un élément compatible avec toutes les
   hypothèses ne prouve rien, même s'il « va dans le sens » de notre intuition. Ce qui
   compte, c'est ce qui élimine une hypothèse.
4. **Noter son intuition de départ** en une ligne, avant de chercher. Si le verdict final
   est presque toujours l'intuition de départ, c'est un signal de vision tunnel, mesuré
   à l'échelle de l'équipe.

### Étape 5 : peser les sources

| Critère | Règle |
|---|---|
| Rang | Source primaire > source officielle ou revue scientifique > presse qui rapporte la source > le reste |
| Indépendance | Dix articles qui reprennent la même dépêche font **une** source. Deux sources indépendantes, c'est deux origines différentes |
| Compétence | Une source fait autorité dans son domaine, pas au-delà (une agence sanitaire en santé, pas en économie) |
| Intérêt | Une partie prenante de l'affirmation (le gouvernement sur son propre bilan, une entreprise sur son produit) n'est pas une source indépendante sur ce point ; elle reste utile pour savoir ce qu'elle affirme |
| Date | La valeur à la date du post, et la dernière disponible si elle diffère |

Exigence minimale pour « Exact » comme pour « Faux » : **une source primaire, ou deux
sources indépendantes**.

### Étape 6 : trancher

Comparer les preuves aux conditions écrites à l'étape 2, choisir le verdict (section 4).

### Étape 7 : rédiger, contrôler, faire relire

Rédiger la note (section 5), passer le contrôle d'orientation (section 6), puis
relecture contradictoire par une **deuxième personne** (section 8). Rien n'est publié
sans cette relecture. Le relecteur se fait d'abord son propre avis **sans voir le verdict
proposé** (cadrage, éléments, sources), puis il le compare au verdict de l'auteur : un
désaccord devient sa meilleure objection.

---

## 4. L'échelle des verdicts

Quatre verdicts (choisis le 2026-12-03, Jules ayant délégué le choix), chacun avec une
définition opérationnelle.

| Verdict | Définition | Exemple |
|---|---|---|
| **Exact** | L'affirmation est exacte et le sens qu'en retient un lecteur raisonnable aussi | Le chiffre cité est le bon, sur la bonne période |
| **Trompeur** | L'affirmation est exacte ou presque **au mot près**, mais conduit un lecteur raisonnable à une conclusion fausse | Un chiffre exact, sur une période choisie pour inverser la tendance |
| **Faux** | L'affirmation est fausse au mot près, sur son cœur | Le chiffre n'existe pas, ou la citation n'a jamais été prononcée |
| **Invérifiable** | Les preuves n'existent pas ou ne sont pas accessibles, **après** une recherche complète | Une conversation privée rapportée sans témoin |

### Règles de décision

- **Faux ou Trompeur ?** On regarde la lettre. La lettre est fausse : « Faux ». La lettre
  est vraie mais la conclusion est fausse : « Trompeur ».
- **« Trompeur » doit nommer son mécanisme**, choisi dans la liste fermée des types de
  contexte (ci-dessous) : période ou point de comparaison choisi, chiffre sans base,
  corrélation présentée comme une cause, citation tronquée, média recyclé, procédure en
  cours présentée comme achevée, etc. Un « Trompeur » qui ne nomme pas de mécanisme n'est
  pas publiable.
- **« Invérifiable » n'est pas un refuge.** Il ne veut pas dire « on n'a pas eu le
  temps » (c'est « non vérifié ») ni « c'est délicat » : sur un fait établi, l'abstention
  est interdite ([factcheck/objectivite.md](factcheck/objectivite.md)).
- **Le verdict seul ne suffit pas.** Il est toujours accompagné d'une note : une étiquette
  sans explication corrige moins bien (Walter et al., 2020 ; Amazeen et al., 2018).

### Le contexte : un second axe, indépendant du verdict

Un post n'est pas seulement vrai ou faux : beaucoup de contenus sont exacts mais se
comprennent mal sans une information de plus. Chaque fact-check porte donc, **en plus du
verdict**, un niveau de contexte (système déjà en place, détaillé dans
[factcheck/contexte.md](factcheck/contexte.md)) :

| Contexte | Question | Effet |
|---|---|---|
| **Aucun** | Le lecteur comprend correctement sans rien de plus | Pas de note de contexte |
| **Utile** | Le lecteur comprend correctement, mais une information l'aide à situer l'affirmation | Note de contexte facultative |
| **Nécessaire** | Sans information complémentaire, le lecteur serait induit en erreur | Note de contexte obligatoire |

Chaque note de contexte indique son **type**, dans une liste fermée (information
périmée, média recyclé ou retouché, période choisie, chiffre sans base, citation
tronquée, source déformée, corrélation et causalité, définition, autre territoire ou
population, procédure en cours, incertitude scientifique, satire, circonstances
manquantes, situation en cours). Cette même liste sert de liste des mécanismes du
« Trompeur ».

Règles de cohérence :

| Verdict | Contexte possible |
|---|---|
| Exact | Aucun ou Utile (s'il est « nécessaire », c'est que le post trompe : le verdict est « Trompeur ») |
| Trompeur | Toujours **Nécessaire**, avec au moins un type (son mécanisme) |
| Faux | Aucun, Utile ou Nécessaire (par exemple : pourquoi l'erreur circule) |
| Invérifiable | Utile ou Nécessaire : ce que l'on sait, ce qui manque |

Le contexte est l'endroit où le biais de la facette (section 6) s'introduit le plus
facilement : « ajouter du contexte » peut devenir une façon de répondre au post avec les
arguments du camp d'en face. D'où une règle stricte : une note de contexte porte sur
**l'affirmation elle-même** et sur ce qu'il faut savoir pour la comprendre, jamais sur
l'autre versant du débat. Le contexte « Utile » est le plus exposé : il passe le contrôle
d'orientation comme les autres notes, et dans le doute on ne l'ajoute pas.

### Pourquoi quatre et pas cinq ou six

Les fact-checkers s'accordent bien sur le clairement vrai et le clairement faux, et
beaucoup moins sur les catégories du milieu (Lim, 2018 ; Lee et al., 2023). Chaque
catégorie intermédiaire ajoute du désaccord entre vérificateurs, donc de l'arbitraire.
« Plutôt vrai » disparaît : soit l'écart change le sens (« Trompeur »), soit il ne le
change pas (« Exact », avec une précision dans la note). Le milieu restant
(« Trompeur ») est encadré par la liste fermée des mécanismes.

---

## 5. Les règles de la note

La note est souvent la seule chose que le public lit. Elle est courte (280 caractères hors liens),
avec une fiche détaillée facultative.

1. **Commencer par le fait correct**, pas par la reprise de l'affirmation fausse. Répéter
   une fausse information la rend plus familière, donc plus crédible ; les guides de
   référence (Debunking Handbook, 2020) recommandent : le fait, puis l'affirmation
   signalée comme fausse, puis pourquoi elle trompe, puis le fait à nouveau.
2. **Expliquer le mécanisme**, pas seulement le résultat. Une croyance fausse retirée
   sans explication de remplacement a tendance à revenir. « Le chiffre de 40 % compte
   aussi les temps partiels » vaut mieux que « Ce chiffre est faux ».
3. **Dire aussi ce qui est vrai.** Une note qui ne réfute qu'une partie d'un post sans
   le dire clairement est moins efficace (Walter et al., 2020) et paraît partiale.
4. **Être autonome** : compréhensible sans lire le post, sans cliquer sur les liens.
5. **Chiffres complets** : un chiffre vient avec sa base (sur combien), sa période, sa
   source, et un point de comparaison quand il en faut un pour le comprendre.
6. **Sources primaires en lien**, datées. Pas de lien vers un article qui résume la
   source quand la source elle-même est accessible.
7. **Aucun jugement sur les personnes** : ni « complotiste », ni « propagande », ni
   ironie, ni adjectif moral. Les qualifications juridiques ou historiques établies
   restent permises (« génocide » pour un génocide reconnu).
8. **Vocabulaire descriptif.** Quand un terme est lui-même disputé (chaque camp a le
   sien), utiliser le terme juridique ou officiel, ou décrire la chose.
9. **Datée** : la note dit à quelle date elle est vraie. Un chiffre peut changer.
10. **Dire l'incertitude honnêtement**, sans l'inventer non plus. « Les données
    disponibles s'arrêtent en 2024 » est une information ; « certains contestent » sans
    dire qui ni sur quelle base n'en est pas une.

---

## 6. Le problème de la facette

Le cas le plus difficile : une note **entièrement exacte** peut quand même être
orientée, parce qu'elle ne montre qu'une facette d'une question. Elle ne ment pas, elle
choisit. Le problème existe dans les deux sens : dans le post qu'on vérifie, et dans
notre propre note.

### Ce que dit la recherche

- **Tromper avec des vérités** a un nom : le *paltering* (Rogers et al., 2017). Ceux qui
  le pratiquent se sentent honnêtes puisque rien n'est faux ; ceux qui le découvrent le
  vivent comme un mensonge. Une note qui le pratique perdrait la confiance de la même
  façon.
- **Le cadrage**, selon la définition de référence (Entman, 1993), consiste à
  sélectionner certains aspects d'une réalité et à les rendre plus saillants, de façon à
  promouvoir une **définition du problème**, une **interprétation causale**, une
  **évaluation morale** ou une **recommandation**. Ces quatre fonctions donnent une grille
  concrète.
- **Le droit financier américain** distingue précisément la **demi-vérité** (ce qui est
  dit devient trompeur à cause de ce qui est omis) de l'**omission pure** (ne pas parler
  d'un sujet). Seule la première est fautive (Cour suprême, *Macquarie c. Moab*, 2024,
  sur la règle 10b-5). C'est exactement la frontière dont on a besoin.

### Côté post : quand une facette devient « Trompeur »

Un post qui ne montre qu'une facette n'est pas trompeur pour autant : tout le monde a le
droit de défendre un point de vue avec des faits exacts. Il devient « Trompeur »
seulement si c'est une **demi-vérité** :

> **Test de la demi-vérité** : existe-t-il un fait omis qui, ajouté, **change le sens de
> ce qui a été affirmé** pour un lecteur raisonnable ?

- Oui : « Trompeur », et la note ajoute ce fait. Exemple : « Les crimes ont augmenté de
  30 % » sur une période de deux mois choisie dans une tendance à la baisse sur dix ans.
- Non, le fait omis concerne seulement **un autre aspect du débat** : ce n'est pas notre
  rôle de le compléter. Ajouter les arguments du camp d'en face à un post exact, c'est
  faire de la contre-argumentation, pas du fact-check.

### Côté note : le contrôle d'orientation

Avant relecture, chaque note passe six tests. Le rédacteur les coche, le relecteur les
vérifie.

| Test | Question | Si la réponse est mauvaise |
|---|---|---|
| **1. Périmètre** | La note répond-elle à l'affirmation, et seulement à elle ? | Retirer ce qui déborde : un fait vrai mais hors sujet est un choix éditorial |
| **2. Demi-vérité inversée** | Notre note omet-elle un fait qui changerait le sens de **ce qu'elle dit** ? On s'applique le test qu'on applique aux autres | Ajouter le fait, ou revoir la conclusion |
| **3. Sensibilité** | Un autre choix **raisonnable** (période, indicateur, point de comparaison, source) changerait-il la conclusion ? | Le dire dans la note ; si la conclusion bascule, le verdict est probablement « Trompeur » pour le post, ou la note doit être plus prudente |
| **4. Quatre fonctions du cadrage** | La note définit-elle le problème, attribue-t-elle une cause, porte-t-elle un jugement moral ou recommande-t-elle quelque chose, au-delà de ce que les preuves établissent ? | Ramener la note aux faits. Une cause n'est énoncée que si elle est établie |
| **5. Miroir** | Avec les mêmes faits et les acteurs inversés (autre parti, autre pays, autre camp), écririons-nous le même verdict, avec le même ton et le même niveau de détail ? | Aligner sur la version la plus juste des deux |
| **6. Meilleure objection** | Quelle est l'objection la plus solide qu'une personne bien informée, en désaccord avec l'orientation apparente de la note, pourrait faire ? Est-elle fondée sur un fait exact et pertinent absent de la note ? | L'intégrer, ou écrire dans le case pourquoi elle ne change rien |

Le test 6 est le plus important, et il est **écrit** : le relecteur formule l'objection
noir sur blanc dans le case, il ne se contente pas de « je ne vois pas de
problème ». C'est le principe de l'avocat du diable, rendu obligatoire. Ce n'est pas un
détail de forme : demander explicitement d'examiner la possibilité inverse corrige
mieux les jugements biaisés que de demander d'« être juste et impartial » (Lord, Lepper
et Preston, 1984). Le relecteur peut faire préparer l'objection par sa propre IA, à
partir de sa lecture à l'aveugle (jamais par l'IA de l'auteur, ancrée sur le verdict) ; il
la relit, la reprend à son compte et en reste responsable.

### Le poids dû, pas l'égalité

Le contrôle d'orientation ne demande pas de « donner la parole aux deux camps ». Si les
preuves vont toutes dans le même sens, la note le dit sans détour. La règle est la
proportion : chaque élément a la place que lui donnent ses preuves. Présenter une
question tranchée comme débattue est aussi une orientation, et c'est un mécanisme de
« Trompeur » à part entière.

---

## 7. La sélection : le biais qu'on ne voit pas

Un fact-checker peut être irréprochable sur chaque verdict et biaisé dans l'ensemble,
simplement par **ce qu'il choisit de vérifier**. Deux fact-checkers sérieux peuvent
ne presque jamais vérifier les mêmes affirmations (Lim, 2018) ou avoir des proportions
très différentes de verdicts « vrai » (Lee et al., 2023). C'est la critique la plus
solide adressée au fact-checking, et elle vaut pour nous.

Règles :

1. **Critères de priorité publics et aveugles à l'auteur** : nombre de demandes, portée,
   risque (santé, sécurité, élections, catastrophes), ancienneté. Jamais le camp.
2. **On vérifie aussi des affirmations exactes**, et on les publie (voir l'effet de
   vérité implicite, section 1).
3. **Bilan périodique publié** : ce qu'on a vérifié, par thème et par verdict, et ce qui
   attendait dans la file sans être traité.
4. **Audit par échantillon** : chaque mois, quelques affirmations tirées au hasard dans
   la file sont traitées, pour mesurer ce que la sélection aurait laissé de côté.

### Les plaintes ne sont pas une mesure

Des partisans opposés jugent souvent la **même** couverture biaisée contre leur propre
camp (« effet du média hostile », Vallone et al., 1985 ; résultat répliqué mais pas
universel). Donc « on se fait critiquer par les deux camps » ne prouve pas qu'on est
équilibré, et « on se fait critiquer par un camp » ne prouve pas qu'on est biaisé. On
mesure le **processus** (mêmes critères, même exigence, même profondeur), pas le
ressenti.

---

## 8. Participation ouverte

La méthode est la même pour tous. Ce qui change avec l'ouverture :

- **Une contribution vaut par ses preuves**, pas par le nombre de personnes qui la
  soutiennent. Il n'y a pas de vote sur la vérité : c'est ce qui nous distingue des
  Community Notes, où une note ne s'affiche que si des contributeurs d'avis opposés la
  jugent utile. Ce mécanisme rend les notes lentes (environ 24 heures en moyenne selon
  une étude récente, en prépublication) et bloque précisément les sujets les plus
  clivants. Il rend aussi le brigadage inutile chez nous : cent soutiens n'ajoutent
  aucune preuve.
- **Conflits d'intérêts déclarés** : un contributeur dit s'il est partie prenante
  (employé de l'organisation concernée, militant du parti visé, auteur du post).
  Ce n'est pas disqualifiant ; le cacher l'est.
- **Relecture à quatre yeux** : celui qui rédige ne valide jamais seul. Le relecteur
  écrit la meilleure objection (test 6). Quand le relecteur est éditeur, relire et
  publier sont un seul geste : il n'y a pas de troisième passage. L'approbation d'un
  vérificateur attend la validation d'un éditeur, qui engage Seat 12A.
- **Désaccord** entre vérificateur et éditeur : il se tranche par les preuves, et il est
  consigné dans le case. Un désaccord persistant sur un point du milieu de l'échelle
  est un signal pour « Invérifiable » ou pour une note plus prudente, pas pour un vote.
- **Discussions** : chaque case a un fil où l'on peut débattre. Un message ne change
  rien à lui seul ; un élément sourcé peut être versé au case et suit alors la méthode.
  Chaque objection de méthode ou demande de correction reçoit une réponse motivée. Ni
  vote ni score de popularité (détails : [strategie.md](strategie.md), section 6).
- **Contributions préparées avec une IA** : acceptées, marquées comme telles, soumises
  exactement aux mêmes règles. La personne qui les envoie en est responsable.

---

## 9. Trois zones : établi, débattu, valeurs

| Zone | Exemple | Traitement |
|---|---|---|
| **Établi** (critères fermés de [objectivite.md](factcheck/objectivite.md) : justice, consensus scientifique, consensus historiographique) | Réalité de la Shoah, origine humaine du réchauffement | Le nier est « Faux ». Pas d'abstention, pas de « certains disent » |
| **Débattu entre experts** (les preuves divergent réellement) | Effet d'une mesure économique précise sur l'emploi | La note décrit l'état des preuves, avec leur poids respectif. Présenter la question comme tranchée, dans un sens ou dans l'autre, est « Trompeur » |
| **Valeurs** (aucune preuve ne peut trancher) | « Il faut réduire l'immigration » | Hors fact-check. Seules les prémisses factuelles se vérifient |

La frontière entre « établi » et « débattu » est la décision la plus lourde de la
méthode. Elle ne se prend jamais au cas par cas dans une note : elle passe par le
registre public des faits établis, avec ses critères et ses sources.

---

## 10. Erreurs et corrections

- **Tout le monde peut demander une correction**, avec ses preuves.
- Une correction modifie le fact-check **en gardant l'historique visible** : ce qui a
  changé, quand, pourquoi.
- **Journal public des corrections**, y compris les verdicts inversés.
- Une erreur de méthode répétée (même mécanisme, même type de source) entraîne une
  révision de la méthode, pas seulement de la note.

---

## 11. Ce que font les professionnels de l'enquête

Magistrats, enquêteurs, analystes du renseignement, experts de police scientifique et
journalistes d'enquête ont tous le même problème que nous : arriver à une conclusion
juste malgré leurs propres biais. Leur leçon commune est contre-intuitive : **la bonne
volonté ne suffit pas.** Savoir qu'on a des biais ne les corrige pas ; seules des
procédures **extérieures et écrites** le font (c'est la conclusion des travaux de Dror
sur l'expertise judiciaire, reprise en psychiatrie légale en 2025). D'où le parti pris de
ce document : des étapes obligatoires et des tests écrits, plutôt qu'un appel à
l'impartialité.

| Métier | Pratique | Ce qu'on en reprend |
|---|---|---|
| **Juge d'instruction** | Instruire à charge et à décharge (art. 81 du code de procédure pénale) | Deux instructions écrites dans chaque case (étape 4) |
| **Justice après Outreau** | La commission d'enquête parlementaire de 2006 a fait de la solitude du juge d'instruction une cause centrale du fiasco, et a proposé la **collégialité** et une meilleure **motivation** des décisions | Personne ne publie seul ; chaque verdict est motivé (raisonnement visible dans la fiche) |
| **Enquêteurs (police britannique)** | Règle « ABC » du College of Policing : *Assume nothing, Believe nothing, Challenge everything* (ne rien supposer, ne rien croire, tout remettre en question), et recherche systématique d'explications alternatives | Liste d'hypothèses obligatoire, y compris l'erreur de bonne foi |
| **Erreurs judiciaires** | La **vision tunnel** (se fixer sur une hypothèse et filtrer les preuves en conséquence) se retrouve dans presque toutes les condamnations d'innocents étudiées, et l'institution l'aggrave souvent au lieu de la freiner (Findley et Scott, 2006) | Intuition de départ notée et mesurée ; relecteur différent du rédacteur ; un case ne se « défend » pas, il se réexamine |
| **Analystes du renseignement** | **Hypothèses concurrentes** (Heuer, CIA) : tester toutes les hypothèses contre toutes les preuves, chercher à éliminer plutôt qu'à confirmer, privilégier les preuves qui départagent | Étape 4, points 1 et 3 |
| **Renseignement américain (ICD 203)** | Distinguer les faits, les hypothèses de travail et les jugements ; exprimer l'incertitude avec un **vocabulaire constant** ; dire quels **indicateurs** changeraient l'évaluation | Dans la fiche : « ce qui est établi », « ce que nous en concluons », et **« ce qui changerait ce verdict »** ; vocabulaire d'incertitude fixe (ci-dessous) |
| **Police scientifique** | **Démasquage séquentiel** (Dror) : l'expert analyse d'abord la trace seule, et ne voit qu'ensuite les informations de contexte qui pourraient l'influencer ; ses changements d'avis après coup sont tracés | Fixer l'affirmation et les conditions de vérité (étapes 1 et 2) **avant** de lire les réactions, les autres fact-checks et les conclusions des contributeurs ; si possible, présenter l'affirmation neutre avant le post et son auteur ; changements d'avis consignés |
| **Journalisme** | La « discipline de vérification » (Kovach et Rosenstiel) : ne rien ajouter qui n'y était pas, ne jamais tromper le public, être transparent sur ses méthodes et ses motivations, s'appuyer sur son propre travail, rester humble. La Charte de Munich (1971) demande de ne publier que des informations dont l'origine est connue, ou de les assortir de réserves | Règles des notes (section 5), sources primaires, transparence du case |
| **Enquête en sources ouvertes (Bellingcat)** | Méthodes publiées et **reproductibles** : un autre chercheur doit pouvoir refaire le chemin et arriver au même résultat | Test de la fiche : quelqu'un d'extérieur, avec nos liens, peut-il refaire la vérification ? |
| **Gestion de projet et décision** | **Pré-mortem** (Klein, 2007) : supposer que le projet a déjà échoué et chercher pourquoi ; cela fait remonter des objections que personne n'osait formuler | Avant publication d'un case sensible : « dans un mois, cette note est démontée publiquement. Pourquoi ? » |

### Vocabulaire de l'incertitude

Les mêmes mots veulent toujours dire la même chose, dans toutes les notes :

| Terme | Sens |
|---|---|
| **établi** | Preuves concordantes et solides, aucune preuve sérieuse contraire |
| **très probable** | Preuves solides, quelques zones d'ombre qui ne changent pas la conclusion |
| **probable** | Les preuves penchent nettement d'un côté, sans le trancher |
| **incertain** | Les preuves sont insuffisantes ou se contredisent |

Jamais de « il semblerait », « selon certains », « des doutes existent » sans dire qui,
sur quelle base, et avec quel poids.

---

## Ce que la recherche nous apprend (synthèse)

| Étude | Ce qu'elle montre | Ce qu'on en tire |
|---|---|---|
| Uscinski et Butler, 2013 ; réponse d'Amazeen, 2015 | Critique des fact-checkers : sélection opaque, affirmations composites jugées d'un bloc, prédictions notées. Amazeen répond que les fact-checkers sont en fait cohérents entre eux | Découper les affirmations, ne pas noter les prédictions, critères de sélection publics |
| Lim, 2018 | Deux grands fact-checkers américains vérifient rarement les mêmes affirmations, et s'accordent moins sur les cas ambigus du milieu de l'échelle | Peu de verdicts, « Trompeur » encadré par une liste de mécanismes |
| Lee et al., 2023 | Accord élevé entre Snopes et PolitiFact sur les affirmations communes, mais sélections très différentes | La cohérence des verdicts ne garantit pas une sélection équilibrée |
| Pennycook et al., 2020 | Marquer une partie des contenus faux rend les autres plus crédibles ; marquer aussi des contenus vrais supprime l'effet | Afficher « non vérifié », publier des « Exact » |
| Walter et al., 2020 (méta-analyse) | Effet positif mais modeste des fact-checks ; affaibli par les échelles de vérité, les réfutations partielles et les sujets de campagne ; fortement réduit par les convictions préalables | Toujours une note explicative ; dire clairement ce qui est vrai et faux |
| Amazeen et al., 2018 | Les échelles de vérité aident pour les sujets non politiques, sans provoquer plus de rejet partisan | Garder un verdict visible, mais jamais seul |
| Boykoff et Boykoff, 2004 | L'« équilibre » journalistique a déformé la couverture du climat | Poids dû, pas égalité de parole |
| Rogers et al., 2017 | Tromper avec des faits exacts est courant, et perçu comme un mensonge par ceux qui le découvrent | Le « Trompeur » et le contrôle d'orientation de nos propres notes |
| Entman, 1993 | Le cadrage = sélection + saillance, au service de quatre fonctions | Test 4 du contrôle d'orientation |
| Vallone et al., 1985 | Des partisans opposés voient la même couverture comme hostile à leur camp | Mesurer le processus, pas les plaintes |
| Debunking Handbook, 2020 ; Ecker et al., 2022 | Consensus de chercheurs sur la façon de corriger ; l'« effet retour » (une correction qui renforce la croyance) est rare | Commencer par le fait, expliquer le mécanisme ; ne pas renoncer à corriger par peur de l'effet retour |
| Études sur les Community Notes (2025-2026, souvent en prépublication) | Notes lentes, une part des notes affichées perd ensuite son statut, contributeurs concentrés | Validation par les preuves et un éditeur responsable, verdicts stables avec corrections versionnées |
| Lord, Lepper et Preston, 1984 | Demander d'examiner la possibilité inverse corrige mieux les biais que demander d'être impartial | Test de la meilleure objection, écrit et obligatoire |
| Findley et Scott, 2006 | La vision tunnel est au cœur des erreurs judiciaires, et les institutions l'aggravent souvent | Intuition de départ mesurée, relecteur distinct |
| Dror et al., 2015 ; Dror et Kukucka, 2021 | L'ordre dans lequel on reçoit l'information influence la conclusion ; la conscience de ses biais ne suffit pas à les corriger | Fixer l'affirmation avant de lire les avis ; procédures écrites plutôt qu'appel à l'impartialité |
| Klein, 2007 | Le pré-mortem fait émerger les objections tues | Pré-mortem sur les cases sensibles |
| Code de l'IFCN | Standards du métier : non-partisanerie, transparence des sources, du financement, de la méthode, politique de corrections | Socle minimal ; viser à terme la conformité |

### Limites de cette synthèse

- Plusieurs chiffres viennent de résumés ou de prépublications, pas des articles
  complets (notamment le délai moyen des Community Notes et les accords chiffrés de
  Lim) : ils indiquent une tendance, pas une valeur à citer publiquement.
- La plupart des études portent sur les États-Unis et sur l'anglais. Rien ne garantit
  que les effets soient les mêmes en français ni sur X en 2026.
- L'application de la distinction demi-vérité / omission pure au fact-checking est notre
  transposition, pas un résultat de recherche. Il en va de même pour les pratiques de la
  section 11 : elles ont fait leurs preuves dans leur métier, pas encore dans le nôtre.
- Le gain chiffré du pré-mortem (environ 30 % de raisons identifiées en plus) vient d'un
  article de vulgarisation de son auteur ; l'étude d'origine n'a pas été lue.
- La formulation de la Charte de Munich sur l'origine des informations est citée de
  mémoire et doit être vérifiée sur le texte officiel avant toute publication.

### Sources

- Uscinski et Butler, « The Epistemology of Fact Checking », *Critical Review*, 2013 ;
  Amazeen, « [Revisiting the Epistemology of Fact-Checking](https://open.bu.edu/items/1cd88925-7a52-4337-9756-648d272a5f98) », 2015
- Lim, « Checking how fact-checkers check », *Research & Politics*, 2018
  ([notice](https://doaj.org/article/1bbf739b92544595b33db6f907f8a1ba))
- Lee et al., « [“Fact-checking” fact checkers: A data-driven approach](https://misinforeview.hks.harvard.edu/article/fact-checking-fact-checkers-a-data-driven-approach) », *HKS Misinformation Review*, 2023
- Pennycook, Bear, Collins et Rand, « The Implied Truth Effect », *Management Science*,
  2020 ([MIT](https://dspace.mit.edu/handle/1721.1/130380))
- Walter, Cohen, Holbert et Morag, « [Fact-Checking: A Meta-Analysis of What Works and for Whom](https://cris.haifa.ac.il/en/publications/fact-checking-a-meta-analysis-of-what-works-and-for-whom/) », *Political Communication*, 2020
- Amazeen, Thorson, Muddiman et Graves, « [Correcting Political and Consumer Misperceptions](https://open.bu.edu/items/0b267731-d9f9-4092-9a52-981b86e622e4) », *JMCQ*, 2018
- Boykoff et Boykoff, « [Balance as bias](https://experts.colorado.edu/display/pubid_94928) », *Global Environmental Change*, 2004
- Rogers, Zeckhauser, Gino, Norton et Schweitzer, « [Artful Paltering](https://www.hks.harvard.edu/publications/artful-paltering-risks-and-rewards-using-truthful-statements-mislead-others) », *JPSP*, 2017
- Entman, « Framing: Toward Clarification of a Fractured Paradigm », *Journal of
  Communication*, 1993 ([extrait](https://people.willamette.edu/~ccollins/framing/allenm/selectionandsalience.htm))
- Vallone, Ross et Lepper, 1985 ([synthèse](https://en.wikipedia.org/wiki/Hostile_media_effect))
- Lewandowsky, Cook, Ecker et al., [Debunking Handbook 2020](https://sciencelearning.umd.edu/files/2020/10/DebunkingHandbook2020.pdf) ;
  Swire-Thompson et al., 2020, sur l'effet retour ([PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC7462781))
- Ecker et al., « The psychological drivers of misinformation belief and its resistance
  to correction », *Nature Reviews Psychology*, 2022
- Community Notes : [Timeliness, Consensus, and Composition of the Crowd](https://arxiv.org/html/2510.12559v2) (2025) ;
  [prépublication sur la stabilité du consensus](https://arxiv.org/pdf/2601.14002) (2026)
- Cour suprême des États-Unis, [*Macquarie Infrastructure Corp. v. Moab Partners*](https://www.law.cornell.edu/supremecourt/text/22-1165), 2024 ;
  texte de la [règle 10b-5](https://www.law.cornell.edu/cfr/text/17/240.10b-5)
- Ofcom, [Broadcasting Code, section 5 (due impartiality)](https://www.ofcom.org.uk/tv-radio-and-on-demand/broadcast-codes/broadcast-code/section-five-due-impartiality-accuracy)
- IFCN, [Code of Principles](https://ifcncodeofprinciples.poynter.org/the-commitments)
- Code de procédure pénale, article 81 ([Légifrance](https://www.legifrance.gouv.fr/codes/id/LEGIARTI000048442090/2024-09-30)) ;
  une ordonnance du 19 novembre 2025 réécrit le code, avec une entrée en vigueur prévue
  en 2029 : la numérotation pourra changer
- Assemblée nationale, [rapport de la commission d'enquête sur l'affaire d'Outreau](https://www.assemblee-nationale.fr/12/pdf/rap-enq/r3125-t1.pdf) (n° 3125), 2006
- College of Policing, [Conducting effective investigations](https://www.app.college.police.uk/guidance/conducting-effective-investigations/understanding-process-your-role-and-obligations)
- Findley et Scott, « [The Multiple Dimensions of Tunnel Vision in Criminal Cases](https://papers.ssrn.com/abstract=911240) », *Wisconsin Law Review*, 2006
- Heuer, [*Psychology of Intelligence Analysis*](https://www.cia.gov/resources/csi/static/Pyschology-of-Intelligence-Analysis.pdf), chapitre 8, CIA, 1999
- ODNI, [Intelligence Community Directive 203](https://irp.fas.org/dni/icd/icd-203.pdf), 2015
- Dror et al., *Journal of Forensic Sciences*, 2015 ([notice](https://www.ojp.gov/ncjrs/virtual-library/abstracts/letter-editor-context-management-toolbox-linear-sequential)) ;
  Dror et Kukucka, LSU-E, 2021 ([PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC8385162)) ;
  application à la psychiatrie légale ([JAAPL, 2025](https://jaapl.org/content/53/2/172))
- Lord, Lepper et Preston, « [Considering the opposite](https://causeweb.org/cause/node/7638) », *JPSP*, 1984
- Kovach et Rosenstiel, *The Elements of Journalism* ([extrait](https://niemanreports.org/?p=4261))
- Déclaration des devoirs et des droits des journalistes, Munich, 1971 ([RSF](https://resources.rsf.org/appendix-iii-declaration-of-rights-and-obligations-of-journalists/))
- Bellingcat, [Editorial Standards & Practices](https://bellingcat.com/about/editorial-standards-practices)
- Klein, « Performing a Project Premortem », *Harvard Business Review*, 2007 ([synthèse](https://www.Wikipedia.org/wiki/Premortem))
