# Fact-check : implémentation

Cette page décrit ce qui est **implémenté** dans Tower pour le fact-check. Le plan
complet (raisons, recherches, lots suivants) est dans [factcheck/](factcheck/README.md) ;
en cas d'écart, cette page décrit le code, et l'écart est noté dans
[decisions.md](decisions.md).

Périmètre : les **comptes suivis** et les **demandes manuelles** de l'équipe, de bout en
bout jusqu'au brouillon relu dans Discord et au verdict publié en lecture publique ;
les embeddings, l'appariement E3 et les groupes, la réutilisation des verdicts, les
fiches de référence et les bandes, la péremption ; l'extraction de masse en micro-lots.

**Aucune enquête automatique.** Seule la demande explicite de l'équipe (`/factcheck`,
`POST /v1/factcheck/requests`, job `factcheck.request`) lance une enquête
(`promote_for_request`). Les comptes suivis sont extraits et regroupés, les verdicts
existants réutilisés, mais un nouveau groupe reste `dormant` tant que l'équipe ne le
demande pas. Il n'existe ni niveaux ou profils réglables, ni forçages, ni récits, ni
ordonnanceur, ni vérification légère, ni recalibrage ou distillation hors ligne :
voir [decisions.md](decisions.md). Le code `level` des tables (`N1`, `N3`, `N4`) reste une
simple **voie de traitement** interne (budgets, clés de dédoublonnage), pas une option.

État : **livré en développement, sans clé d'API**. Les modèles et les sources à clé n'ont
été appelés que par des doublures ; seules Wikipédia et Wikidata ont été appelées pour
de vrai au smoke test. La qualité des verdicts n'est **pas mesurée** : c'est l'objet de la
session de réglage (voir « Évaluation »).

## Flux

```
content.ingested ──(factcheck, compte suivi)──▶ factcheck.extract (E2)
                                              │  claims, groupes (dormants)
                                              ▼  claim.extracted
factcheck.request (équipe) ──▶ promote_for_request ─▶ investigation.requested
investigation.requested ──(investigate)──▶ investigate.frame (E6)
   ─▶ investigate.collect (E7) ─▶ investigate.judge (E8) ─▶ investigate.second_opinion
   ─▶ [investigate.objection si désaccord de fond] ─▶ investigate.escalate
   ─▶ [tour 2 : collect + seconde passe du juge] ─▶ investigate.draft (E9)
                                              │  verdict brouillon, citations, note
                                              ▼  investigation.completed
investigation.completed ──(factcheck)──▶ factcheck.assemble (E10)
                                              │  confiance, revérification, quota,
                                              ▼  case ouvert, draft.ready
draft.ready ──(bot)──▶ message Discord avec boutons ─▶ POST /v1/drafts/{id}/review (E11)
                                              │  draft.reviewed (+ verdict.published)
verdict.published ──(factcheck)──▶ factcheck.translate ─▶ lecture publique
```

Demande manuelle : `/factcheck <url>` ou `POST /v1/factcheck/requests` → job
`factcheck.request` (lecture du post par `PlatformClient.get_item`, budget
`provider:x`, ingestion avec la source d'observation `manual`) → `factcheck.extract` en
N4. C'est le **seul** chemin qui ouvre une enquête.

Note manuelle (sans modèle) : `/note` ou `POST /v1/factcheck/manual` → brouillon écrit
par l'équipe, relu comme les autres (voir [Notes manuelles](#notes-manuelles-sans-ia)).

## Services, files et jobs

| Service | File | Jobs | Abonnements | Tâches périodiques |
|---|---|---|---|---|
| `factcheck` | `fc-fast` | `factcheck.extract`, `factcheck.assemble`, `factcheck.request`, `factcheck.manual`, `factcheck.translate` | `content.ingested`, `content.verified`, `investigation.completed`, `verdict.published` | `factcheck:drain_quota` (60 s), `factcheck:purge_source_cache` (1 h) |
| `investigate` | `fc-deep` | `investigate.frame`, `.collect`, `.judge`, `.second_opinion`, `.objection`, `.escalate`, `.draft` | `investigation.requested` | — |

`investigate` peut tourner sur un réplica dédié (`TOWER_SERVICES=investigate`,
`TOWER_QUEUES=fc-deep`). Les abonnements filtrent et enfilent seulement (aucun appel
réseau).

Idempotence (`dedupe_key`) :

| Job | Clé |
|---|---|
| `factcheck.extract` | `ext:<content_id>:<niveau>` |
| `investigate.<étape>` | `<étape>:<groupe>:<enquête>:<tour>` |
| `factcheck.assemble` | `asm:<enquête>` |
| `factcheck.request` | `req:<plateforme>:<id externe>` |
| `factcheck.manual` | `manual:<clé de la note>` |
| `factcheck.translate` | `tr:<verdict>:<version>` |

Chaque étape de l'enquête est un job : l'appel de modèle se fait **hors transaction**
(le cache de contenu `llm_calls` rend un rejeu gratuit), puis une seule transaction
enregistre la sortie, ajoute le coût, fait avancer `investigations.stage` et enfile
l'étape suivante. Un job dont l'étape est déjà passée ne fait rien.

## Déclenchement et extraction (E2)

> **Enquêtes désactivées par défaut (2026-12-05).** Tant que `TOWER_FC_AI_INVESTIGATIONS`
> vaut `false`, aucune enquête par grand modèle ne tourne : une demande (bot, API, MCP) lit
> le post et en extrait les affirmations, ses groupes restent `dormant` ; un job d'enquête
> encore en file termine l'enquête en `failed` (« ai investigations disabled ») sans appel
> de modèle ; `drain_quota` n'ouvre plus de case pour les brouillons en attente ; la
> demande IA sur un case est refusée (`TWR-FCK-051`). Le reste de cette page décrit le
> comportement quand l'interrupteur vaut `true`.

- Un `content.ingested` ou un `content.verified` déclenche l'extraction si la langue est
  dans `TOWER_FC_LANGUAGES`, si l'auteur est un compte suivi **actif**, si le contenu
  n'est pas une copie (`copy_of_id`) et s'il est **de confiance** (`verification` à
  `platform` ou `verified`, voir [ingestion.md](ingestion.md#vérification-des-contenus)) :
  ce que déclare l'extension ne suffit jamais à déclencher une extraction ciblée. Une copie exacte (même empreinte) d'un contenu déjà
  extrait est reliée aux mêmes affirmations, sans nouvelle extraction ; elle reçoit aussi sa
  ligne `content_extractions` (`extracted`), comme une extraction.
- Un post par appel (rôle `extract`). Le modèle reçoit le post datamarqué, mentions
  pseudonymisées (`@user`), et le texte du post parent ou cité tronqué à 280 caractères
  s'il est déjà en base ; jamais l'auteur.
- Contrôle de fidélité dans les deux sens (`core/domain/factcheck/fidelity.py`) :
  chiffre ou entité absent du post → affirmation rejetée ; post à chiffres sans
  affirmation chiffrée → rejeu. Un seul rejeu, avec une consigne ajoutée à l'entrée (donc
  hors cache) ; seules les affirmations fidèles sont gardées.
- Cas d'usage `record_extraction` : `claims`, `content_claims`, rattachement ou création
  d'un `claim_groups` par affirmation (E3), `claim_group_members` et l'événement
  `claim.extracted` dans la même transaction. Il **ne demande jamais d'enquête** : un
  nouveau groupe est créé `dormant`.
- Une demande N4 sur un contenu déjà extrait promeut ses groupes en N4 et ouvre une
  enquête N4 (profondeur renforcée) s'il n'en a pas.
- Une demande de l'équipe en N3 sur un contenu déjà extrait porte ses groupes en N3
  (jamais à la baisse) et ouvre une enquête standard, sauf si le groupe a déjà un
  verdict actif (réutilisé) ou une enquête N3 ou N4 non échouée
  (`promote_for_request`).

## Enquête (E6 à E9)

| Étape | Rôle | Ce qui est fait |
|---|---|---|
| Cadrage | `frame` (Sonnet) ou `frame_reinforced` (Opus) | Sens littéral, sous-entendus, lecture charitable, définitions, période résolue (date du jour et du post fournies ; l'affirmation est jugée **à la date du post**, jamais à la date de la vérification), document primaire d'abord pour une affirmation attribuée (programme, déclaration, communiqué, décision, publication de l'institut de sondage), conditions de vérité et de fausseté, pièges, sous-questions, décision « vérifiable ». Non vérifiable : en N3, l'enquête s'arrête sans brouillon ; en N4, un brouillon « Non vérifiable » est produit pour l'équipe |
| Collecte | `query_writer` puis Atlas | Requêtes symétriques « confirmerait » et « infirmerait » (une série vide est signalée), Atlas (voir plus bas), découpage en passages d'environ 120 mots, classement BM25 en Python, seuil de pertinence (un passage sous 15 % du meilleur score n'est pas gardé, `TOWER_FC_PASSAGE_MIN_RELATIVE_SCORE`), déduplication SimHash, sélection (30 passages en standard, 60 en renforcé, 4 par source au plus). Sans aucun passage, le juge n'est pas appelé : issue « Non vérifiable » |
| Jugement | `judge` ou `judge_reinforced` | Preuves seulement, citation exacte et identifiant de passage par assertion, origine de chaque passage, ce que les sources ne disent pas, points à vérifier, recherche supplémentaire ; pas de score de confiance |
| Second avis | `second_opinion` (OpenAI) | Mêmes entrées, passages en ordre inverse, sans le verdict. Comparaison : identique, écart de style, désaccord de fond |
| Objection | `objection` (OpenAI) | Seulement sur désaccord de fond : type fermé, passage, direction fermée |
| Escalade | code | Voir « Profondeur et escalade » |
| Rédaction | `writer`, `critic`, `translate` | Note dans la langue du post, en français (et en anglais si le post est en anglais), fiche courte ; contrôles déterministes ; critique de pontage (autre fournisseur) ; traduction française des passages cités qui ne sont ni en français ni en anglais |

Les modèles ne reçoivent jamais l'auteur, son bord, l'engagement ni le niveau
(`core/factcheck/inputs.py`, vérifié par `tests/test_factcheck_input_privacy.py`). Le
texte non fiable (post, passages) est datamarqué (`ˆ` entre les mots,
`core/domain/factcheck/datamark.py`) et placé dans le bloc `<input>` du routeur ; aucun
outil n'est donné aux modèles ; chaque sortie est validée par un schéma strict
(`core/factcheck/schemas.py`).

### Profondeur et escalade

- Profondeur initiale : standard (N3), renforcée (N4).
- Après le second avis, une confiance **provisoire** est calculée. Une enquête standard
  passe en profondeur renforcée sur désaccord de fond, sources contradictoires ou
  confiance < `TOWER_FC_ESCALATION_THRESHOLD` (0,6), si le coût déjà engagé est sous le
  plafond : tour 2 avec 4 recherches de plus et seconde passe du juge renforcé sur tous
  les passages en ordre inverse.
- Une enquête renforcée (N4, ou désaccord de fond) fait une seconde passe du juge sans
  nouvelle collecte. Le verdict final est celui de la seconde passe ; une divergence
  entre les deux passes devient un point à vérifier.
- Plafonds par enquête : `TOWER_FC_CAP_STANDARD_USD` (0,10 $),
  `TOWER_FC_CAP_REINFORCED_USD` (0,40 $), `TOWER_FC_CAP_N4_USD` (0,60 $). Au-delà, pas
  d'escalade (`flags.cap_reached`, `TWR-FCK-004`).

### Enquête bloquée

Une étape peut se terminer sans marquer son enquête en échec : délai dépassé à la
dernière tentative (le runner échoue le job sans que l'étape le voie), `PermanentError`
levée par une étape, job perdu. La tâche périodique `investigate:stalled` (toutes les
5 min, `services/investigate/stalled.py`) marque `failed` une enquête non finale,
inchangée depuis 30 min et sans job `queued` ni `running` : erreur
`stalled at <étape>: <dernière erreur du job>`, `TWR-FCK` d'étape échouée capturé,
`investigation.completed` (issue `failed`). Une nouvelle demande repart de zéro. Une
étape **reportée** (budget épuisé, fournisseur indisponible) a toujours un job en file :
elle n'est pas concernée, `/factchecks` affiche la raison et le prochain essai.

### Contrôles déterministes (E9)

| Contrôle | Effet |
|---|---|
| Citation mot pour mot dans le passage **original** (normalisation des espaces, guillemets, tirets, points de suspension ; jamais contre une traduction) | Citation invalide retirée de la justification, gardée en base (`citations.valid = false`), `TWR-FCK-014` |
| Indépendance : « Vrai » ou « Faux » exigent deux origines indépendantes, avec **une source primaire ou deux sources établies** (niveau primaire ou secondaire, ou presse, fact-checker, université, revue selon le registre ou la table d'identité, jamais selon le modèle ; même origine = une seule ; domaine en repli ; passages quasi identiques = une seule source ; sources `avoid` et parties prenantes exclues ; Wikipédia, blogs et sites inconnus ne sont pas « établis ») | Rétrogradation en « Non vérifiable », contexte au moins « utile » s'il existe des éléments partiels |
| Longueur de la note (≤ 280 caractères hors liens) | Signalée au relecteur |
| Lexique chargé (`core/factcheck/loaded_terms.json`, par langue ; qualifications juridiques et historiques établies autorisées) | Signalé au relecteur |
| Liens : chaque lien vient d'une source récupérée | Lien inconnu retiré et signalé |
| Dates : source postérieure au post, ou trop ancienne pour une situation en cours | Signalée |

### Conservation

À la fin de l'enquête, les passages cités sont marqués `kept` ; le texte des autres
passages est effacé (`text = NULL`). Les lignes `sources` (liens, titre, éditeur, dates,
empreinte, licence) restent toujours.

## Atlas minimal

Adaptateurs dans `core/adapters/knowledge/` (httpx importé paresseusement), derrière les
ports `KnowledgeSource` et `SearchClient`, chaque appel précédé d'une lecture de
`source_cache`. Ordre : fact-checks existants (Google Fact Check Tools), sources
structurées (Wikidata ; INSEE BDM pour une statistique française ; textes de loi
seulement pour une affirmation de type `legal_text`), Wikipédia (révision figée, contrôle
du risque d'annulation pour une révision de moins de 48 h, suivi des références vers les
sources primaires), index d'actualités (au moins deux mots de l'affirmation en commun),
puis recherche web (Brave ; 4 recherches en standard, 4 de plus en renforcé). Recherche
web (révisée le 2026-11-23 après l'export des cases) :
- **site officiel du sujet d'abord** : quand le QID du sujet donne un site officiel
  (personne, parti, entreprise, institution), la première requête est aussi lancée sur ce
  site (programme, déclaration, communiqué), puis les articles ; le site d'une partie
  prenante reste la preuve de sa propre position ;
- restriction aux domaines officiels de la juridiction **seulement** pour une
  statistique, un texte juridique ou une procédure (puis élargissement si moins de deux
  résultats, en gardant une recherche pour le premier côté pas encore cherché) ; un fait
  d'actualité, une citation, une conduite ou une accusation sont cherchés sur tout le
  web ;
- les sources structurées, Wikipédia et l'index d'actualités ne peuvent pas occuper les
  places réservées aux pages web (2 par recherche prévue, la moitié du plafond au plus). Une source indisponible
est capturée (`TWR-ATL-*`) et sautée. Ce qui a été vérifié dans la documentation
officielle de chaque API est consigné dans la docstring de chaque adaptateur.

**INSEE BDM** : adresse publique `bdm.insee.fr`, sans clé. La liste des séries consultées
est fournie (`core/adapters/knowledge/insee_series.json`, environ 200 mots-clés vers
127 séries, chacune vérifiée par un appel réel le 2026-11-15) : chômage et emploi, prix
(inflation par poste, carburants, baguette), PIB, dette et déficit publics, budget de
l'État, commerce extérieur, salaires et Smic, pauvreté et inégalités, démographie,
logement, entreprises, santé, sécurité et éducation (indicateurs ODD).
`TOWER_INSEE_SERIES` la remplace. L'adaptateur lit les 12 dernières observations et
garde les 4 dernières valeurs numériques : les séries annuelles annoncent souvent
l'année en cours en `NaN` avant de publier sa valeur.

Registre minimal `source_registry` (domaine → niveau, type, pays) amorcé par
`uv run tower factcheck seed-registry` avec une courte liste d'institutions primaires et
d'agences ; tout domaine absent est tertiaire. `controlled_by` et l'indépendance
statutaire arrivent au lot 6.

## Assemblage (E10)

1. **Confiance** : régression logistique à coefficients posés à la main
   (`core/domain/factcheck/confidence.py`, valeurs de [factcheck/pipeline.md](factcheck/pipeline.md)),
   sigmoïde plafonnée à 0,90 ; bandes haute (≥ 0,80), moyenne (≥ 0,55), basse.
   Coefficients modifiables par `TOWER_FC_CONFIDENCE_COEFFICIENTS` (JSON), seuils par
   `TOWER_FC_CONFIDENCE_*`. Signal non disponible au lot 3 : « statistique avec fiche »
   (lot 4), « couverture B » (profils pays).
2. **Revérification** du post représentatif (`get_item`, coût imputé à `provider:x`) :
   supprimé ou modifié → signalé dans le brouillon ; jamais bloquant.
3. **Quota** : `TOWER_FC_DRAFT_DAILY_QUOTA` (50) brouillons par jour UTC, sous verrou
   consultatif. Au-delà, le brouillon attend (`drafted_at` vide) ; la tâche
   `factcheck:drain_quota` ouvre les brouillons en attente dès qu'une place se libère,
   dans l'ordre : N4, cas de doute, issues « Faux » et « Trompeur », portée, ancienneté.
4. **Ouverture** : case `fact_check` (avec `content_id`), `case_claim_groups`,
   `verdicts.drafted_at`, événement `draft.ready`. Un brouillon dont le groupe a été
   fusionné pendant l'enquête n'est pas ouvert : il passe à `superseded` dès
   l'assemblage (le groupe cible porte les affirmations), au lieu d'être refusé plus tard
   à la revue (`TWR-FCK-021`).

## Revue (E11) et publication

Endpoint `POST /v1/drafts/{id}/review` (voir [api.md](api.md)), boutons du bot (voir
[intercom.md](intercom.md)) :

| Décision | Relecteur (`reviewer`) | Éditeur (`editor`) |
|---|---|---|
| `accept` | Avis favorable enregistré, case en revue (`endorsed`) | Verdict actif, case `validated`, `verdict.published` |
| `edit` (issue et/ou texte de la note) | Correction proposée enregistrée (`endorsed`) | Verdict actif avec les corrections, `verdict.published` |
| `reject` (motif obligatoire) | Refusé (permission) | Verdict rejeté, case `rejected` |

Chaque décision est une ligne `reviews` (issue finale, diff, étiquettes
d'apprentissage, temps de relecture). « Marquer comme publié » sur X reste manuel
(`POST /v1/cases/{id}/publish`).

## Notes manuelles (sans IA)

L'équipe peut écrire elle-même l'affirmation, le verdict et la note de contexte d'un
post, sans aucun appel de modèle. Domaine : `core/domain/factcheck/manual.py` ; cas
d'usage : `core/usecases/manual_notes.py`.

Entrées (`POST /v1/factcheck/manual`, commande `/note`) :

| Champ | Règle |
|---|---|
| `url` ou `platform` + `external_id` | Le post |
| `claim_text` | Affirmation vérifiée, **en français**, 300 caractères au plus |
| `claim_type` | Valeur de `ClaimType` (`statistic`, `quote`, `historical_fact`…) ; sert à la péremption |
| `veracity` | `true`, `mostly_true`, `misleading`, `false`, `unverifiable` |
| `context_need` | Facultatif ; par défaut `necessary` (trompeur, faux), `useful` (plutôt vrai, non vérifiable), `none` (vrai) |
| `context_types` | Facultatif, parmi les 15 types de contexte |
| `note_text` | Note publique, 280 caractères hors liens ; **obligatoire** dès que `context_need` n'est pas `none` (sauf `unverifiable`) |
| `note_lang` | `fr` (défaut) ou `en` |
| `links` | Sources, 10 URL http(s) au plus (exigent une note) |
| `fact_sheet` | Fiche détaillée facultative, 4 000 caractères au plus (exige une note) |

Erreur de saisie : `422 TWR-FCK-049`, `details.field` nomme le champ.

Traitement :

- **Post déjà en base** : dans la transaction de la requête, une affirmation
  (`prompt_version = manual`, langue `fr`), un groupe N4 (`investigating`), un verdict
  `draft` (`confidence` nulle, `flags = {manual, author, manual_key}`), la note
  (`regime = formulation`, statut `draft`) et sa version `human`, la ligne
  `content_extractions` (`extracted`), puis la case et `draft.ready` (comme E10). Réponse
  `status: drafted` avec `draft_id`.
- **Post absent** : job `factcheck.manual` (file `fc-fast`) : lecture du post par
  `PlatformClient.get_item` (budget `provider:x`, aucun modèle), ingestion source
  `manual`, puis le même brouillon, dans une seule transaction. Réponse `status: queued`.
  Post introuvable ou plateforme non configurée : échec définitif (erreur capturée).
- **Relecture inchangée** : le brouillon apparaît dans le salon des cases et suit E11.
  Un relecteur peut écrire une note ; seul un éditeur la publie (`accept`), ce qui
  publie `verdict.published`. Écrire une note ne publie jamais rien à soi seul.
- **Idempotence** : la clé `manual_key` (empreinte de l'auteur, du post et du contenu de
  la note) rend un double envoi sans effet (`duplicate: true`) ; le job a la même clé
  de déduplication.
- **Pas d'IA ensuite** : le contenu a des affirmations, donc l'extraction automatique
  l'ignore ; aucune enquête n'est créée. Seule exception : à la validation,
  `factcheck.translate` produit les versions **manquantes** de la note (fr/en/langue du
  post), marquées `machine` et signalées comme traduction automatique ; la version
  écrite par l'équipe reste `human`.
- **Limites** : le groupe n'a pas d'embedding, donc le verdict n'est pas réutilisé pour
  des variantes reformulées (les copies exactes du post héritent de ses affirmations).
  Le brouillon compte dans le quota quotidien de brouillons comme les autres.
- Permissions : `cases:review` et `cases:create` (relecteur ou éditeur).

## Langues

- Affirmations, passages et notes portent leur langue.
- Le rédacteur écrit la note dans la langue du post, en français (référence) et en
  anglais si le post est en anglais. Une langue indéterminée (`und`, `qme`, `zxx`…) n'est
  jamais une langue de note : seules les langues de référence sont écrites.
- La note parle des faits à la date du post, avec leurs dates ; elle ne porte jamais
  l'heure de la vérification (sauf situation en cours vérifiée dans les deux jours, au
  jour près), ne décrit jamais une source sans rapport avec l'affirmation et n'emploie
  pas le vocabulaire de l'enquête (« les sources fournies », « l'extrait consulté »).
- Les relecteurs voient le français, ou l'anglais selon leur langue Discord ; les
  passages ni français ni anglais reçoivent une traduction française (rôle `translate`).
  Les citations restent vérifiées sur l'original.
- Origine des versions (`context_note_translations.origin`) : `machine` pour tout texte
  de modèle non relu (y compris la version du rédacteur dans la langue du post),
  `original` pour une version du rédacteur validée telle quelle par un relecteur qui la
  lit (fr, en), `human` pour un texte corrigé par l'équipe.
- À la validation, `factcheck.translate` produit les versions fr, en et langue du post
  manquantes (ou périmées après correction), marquées `machine`. La lecture publique
  signale une traduction automatique (`machine_translated`).

## Budgets

Chaque appel réserve sur `global` et sur `level:N3` ou `level:N4` (portées sans compteur
non plafonnées, voir [llm.md](llm.md)). Budget épuisé : `RetryLater` jusqu'à la période
suivante ; au dernier essai, le brouillon part avec ce qui existe
(`flags.budget_incomplete`). Les recherches Brave ont un coût unitaire compté dans le coût
de l'enquête.

## Mode fournisseur factice

`TOWER_LLM_FAKE=1` remplace tous les fournisseurs par `FakeLLMProvider`
(`core/adapters/fake_llm.py`) : sorties valides et déterministes par rôle, citations
copiées des passages. Sert au smoke test et à la démonstration de l'évaluation sans clé.
Refusé quand `TOWER_ENV=prod` (`TWR-FCK-016`, au chargement de la configuration).

## Évaluation

`uv run tower factcheck eval --set <fichier.jsonl> [--limit N] [--report <fichier.md>]`
exécute E6 à E10 sur chaque cas du jeu (sans écrire d'enquête en base : seuls le cache
`llm_calls`, les budgets et `source_cache` sont utilisés, donc un rejeu ne repaie rien ;
la date de vérification montrée au rédacteur est fixée au jour de l'évaluation, pas à
l'heure courante, pour que le prompt reste identique d'un passage à l'autre),
puis calcule exactitude, taux de faux confiants, abstention, validité des citations, taux
d'escalade, coût moyen et latence. Format du jeu et métriques :
[factcheck/evaluation.md](factcheck/evaluation.md#format-du-jeu-et-commande). Cinq cas
d'exemple, qui **ne sont pas** le jeu de référence : `tests/fixtures/factcheck_eval_examples.jsonl`.

## Réglages

| Variable | Défaut | Rôle |
|---|---|---|
| `TOWER_FC_LANGUAGES` | `fr,en` | Langues traitées en N3 |
| `TOWER_FC_REFERENCE_LANGS` | `fr` | Langues de référence toujours rédigées |
| `TOWER_FC_DRAFT_DAILY_QUOTA` | `50` | Brouillons envoyés en relecture par jour |
| `TOWER_FC_CAP_STANDARD_USD` / `_REINFORCED_USD` / `_N4_USD` | `0.10` / `0.40` / `0.60` | Plafonds par enquête |
| `TOWER_FC_SEARCHES_STANDARD` / `_REINFORCED_EXTRA` | `4` / `4` | Recherches web |
| `TOWER_FC_PASSAGES_STANDARD` / `_REINFORCED` | `30` / `60` | Passages donnés au juge |
| `TOWER_FC_PASSAGE_WORDS` | `120` | Taille des passages |
| `TOWER_FC_CONFIDENCE_COEFFICIENTS` | vide | Surcharge JSON des coefficients |
| `TOWER_FC_CONFIDENCE_CAP` / `_HIGH` / `_MEDIUM` | `0.90` / `0.80` / `0.55` | Plafond et bandes |
| `TOWER_FC_ESCALATION_THRESHOLD` | `0.60` | Seuil d'escalade |
| `TOWER_FC_LOADED_TERMS_FILE` | vide | Lexique chargé (défaut : fichier livré) |
| `TOWER_LLM_FAKE` | `false` | Fournisseur factice (refusé en prod) |

Clés des sources et réglages de l'Atlas : [configuration.md](configuration.md).

## Lot 4 — V1 : embeddings, groupes, réutilisation

État : **livré en développement, sans clé d'API** (doublures `TOWER_LLM_FAKE=1`, y compris
pour les embeddings). La qualité du regroupement n'est pas mesurée sur un vrai corpus.

### Flux ajouté

```
content.ingested ──(factcheck, abonnement « embed »)──▶ factcheck.embed_batch (fc-bulk, E1)
                                         │  content_embeddings (N0/N1, score, échantillon)
factcheck.extract (E2) ─▶ E3 : embeddings des affirmations, groupes proches (HNSW),
   signatures, fiche et bande, arbitre ─▶ record_extraction
        ├─ rattachement à un groupe (signature identique) ─▶ verdict.reused ou rien
        ├─ nouveau groupe couvert par une bande validée ─▶ verdict hérité, verdict.reused
        └─ nouveau groupe ─▶ claim_group.created (dormant, sans enquête)
factcheck:expire (600 s) ─▶ verdict.expired ─▶ factcheck.revalidate (fc-bulk)
```

### E1 : embeddings

- L'abonnement `embed` sur `content.ingested` (langue traitée) enfile un job
  `factcheck.embed_batch` dédoublonné par minute (`emb:<AAAAMMJJHHMM>`), retardé de
  `TOWER_FC_EMBED_DEBOUNCE_SECONDS` : les contenus d'une même minute partagent un lot.
  Le job prend jusqu'à `TOWER_FC_EMBED_BATCH_SIZE` contenus sans vecteur (ni copie, ni
  plus vieux que la rétention), les vectorise (`text-embedding-3-small`, 512 dimensions,
  requêtes de 256 textes), puis enfile la suite s'il en reste.
- Service d'embeddings (`core/llm/embeddings.py`) : route `embed`, tarif de
  `llm_models`, réservation du budget sur `global` et sur le niveau du contenu (`N3` si
  l'auteur est suivi, sinon `N1`), un `llm_calls` par requête (sans sortie), cache mémoire
  borné par processus. En mode factice, `FakeEmbedder` : vecteurs déterministes par
  hachage des mots et des trigrammes (deux textes proches donnent des vecteurs proches).
- Pas de routage : le score « vérifiable » (classifieur appris hors ligne) n'existe plus ;
  tout contenu vectorisé reste éligible à l'extraction de masse.
- `content_embeddings` : partitions hebdomadaires créées (semaine courante et deux
  suivantes) et supprimées après 14 jours par la tâche `factcheck:embedding_partitions`
  (1 h). Aucun index vectoriel.

### E3 : appariement et groupes

Pour chaque affirmation extraite (service `factcheck`, dans le job `factcheck.extract`,
hors transaction) :

1. **Embeddings** du texte d'origine et, hors français, du texte pivot français ; un
   vecteur déjà calculé pour le même texte est réutilisé.
2. **Groupes proches** : les `TOWER_FC_MATCH_CANDIDATES` (5) plus proches par le vecteur
   pivot (`claim_groups.representative_embedding`, HNSW `halfvec_cosine_ops`,
   `hnsw.iterative_scan = relaxed_order`, groupes fusionnés exclus).
3. **Signatures normalisées** comparées de façon déterministe
   (`core/domain/factcheck/signatures.py`) : type, sujet (QID ou texte normalisé),
   intervalle de valeur après échelle, unité, monnaie, période résolue (« actuellement »
   = date du post), territoire, polarité, variante de définition, base de comparaison.
   Le prédicat, texte libre, n'entre pas dans l'identité.
4. **Décision** (`plan_match`) :

   | Situation | Décision |
   |---|---|
   | Signature identique, même langue, similarité des vecteurs d'origine ≥ seuil (0,92) | Rattachement sans arbitre |
   | Signature identique, paire interlingue (toujours) ou zone grise (0,80 à 0,92) | Arbitre `pair_arbiter` (2 appels au plus) ; rattachement seulement sur « même affirmation » |
   | Signature compatible (un champ absent d'un côté), similarité ≥ 0,80 | Un appel d'arbitre ; favorable avec une similarité ≥ seuil de rattachement (0,92) et hors statistique : **rattachement** (`compatible_signature:arbiter`, aucun champ contradictoire au recontrôle) ; sinon, même favorable : **nouveau groupe**, groupe proche suggéré (`related_group_id`) pour une fusion manuelle |
   | Différence de valeur, polarité, période, territoire, définition, unité… | Nouveau groupe, sans arbitre |
   | Similarité < 0,80 | Nouveau groupe |

   L'arbitre reçoit les deux **textes d'origine** (chacun dans sa langue, datamarqués) et
   la date de chaque post, jamais l'auteur ; raison fermée (`same_claim`,
   `different_value`, `different_period`, `different_territory`, `different_definition`,
   `opposite_polarity`, `different_subject`) ; « dans le doute : différent ». Un échec de
   l'arbitre vaut « différent » (`TWR-FCK-034`).
5. **Fiche de référence** pour une affirmation chiffrée (fiche validée seulement) et
   **bande** de valeurs ; `outdated` détecté sans modèle quand la valeur correspond à la
   fiche précédente.
6. **Fact-checks externes** (Google Fact Check Tools, par le cache de l'Atlas) pour un
   nouveau groupe : 3 liens au plus, dans les `flags` de l'enquête.

Un **groupe** réunit des affirmations qui disent la même chose et se vérifient par les
mêmes preuves : on n'y entre qu'à signature normalisée identique, et chaque membre est
couvert par le verdict du groupe. Les variantes chiffrées de valeurs différentes forment
des groupes distincts, reliés à la même fiche. Le vecteur représentatif est le vecteur
pivot de l'affirmation représentative (médoïde des membres après fusion ou scission).
Chaque création, rattachement, fusion, scission, changement de niveau ou de représentant
est journalisé dans `claim_group_events` (auteur, motif, règle, similarité).

**Fusion** (`merge_groups`) et **scission** (`split_group`), permission
`claim_groups:manage` (éditeur), depuis l'API ou Discord :
- fusion refusée si seule la source porte un verdict actif (`TWR-FCK-023`) ou si les
  deux verdicts diffèrent (`TWR-FCK-022`) ; source en état `merged`
  (`merged_into_id`) ; une fusion s'annule en scindant les affirmations déplacées
  (listées dans l'événement) ;
- scission : nouveau groupe **sans verdict** (`dormant`, pas de nouvelle enquête) ; le verdict du groupe
  d'origine n'est jamais propagé.

### Réutilisation des verdicts

| Règle | Quand | Effet |
|---|---|---|
| `identical_signature` | Rattachement à un groupe dont le verdict est actif et non périmé, hors N4 | `verdict.reused`, aucune enquête, aucune place dans le quota |
| `band` | Nouveau groupe chiffré dont la fiche est validée et dont la bande (fiche × bande × côté) a été validée par un relecteur, hors N4 | Nouveau verdict actif (`reuse_rule = band`, `reused_from_verdict_id`, issue de la bande, péremption = min(verdict d'origine, prochaine publication)), groupe `passive`, `verdict.reused`, hors quota et sans relecture |

- **N4 : jamais de réutilisation directe** : une enquête N4 renforcée est toujours
  ouverte (sources rechargées et rejugées).
- Un groupe dont l'enquête est en cours, ou dont le brouillon attend la relecture,
  accueille la variante sans seconde enquête.
- Notes (régimes de [factcheck/contexte.md](factcheck/contexte.md)) : une note
  provisoire n'est jamais héritée ; un verdict hérité par bande ne montre pas une note de
  régime « formulation » d'un autre groupe (issue seule, avec le lien vers le verdict
  d'origine).
- Chaque réutilisation est tracée (règle, verdict d'origine) et réversible par une
  scission.

### Fiches de référence et bandes

- `reference_facts` : indicateur, variante de définition, valeur, unité, période,
  territoire, source primaire, dates de publication, fiche précédente. Créées depuis un
  verdict validé (bouton « créer une fiche », `create_fact_from_verdict`), à la main
  (`reference_facts:write`, relecteur), ou par l'alimentation INSEE ; toujours
  `pending` jusqu'à la validation par un éditeur (`reference_facts:validate`,
  `reference_fact.validated`). La validation calcule la bande des groupes reliés.
- Correspondance affirmation → fiche, sans modèle : sujet (QID ou alias normalisé) ou
  prédicat = suffixe de l'indicateur, même unité, même territoire, même définition, et
  période contenue (ou fiche la plus récente publiée avant le post pour « actuellement »).
- Bandes (Q9) : intervalle tiré de la précision (« 7 % » = [6,5 ; 7,5[), tolérance
  τ = max(plancher, 5 % de la référence), plancher 0,2 point pour un taux ; bandes
  `contains`, `within_1_tau`, `within_3_tau`, `beyond`, avec le côté (`above`,
  `below`). Une bande se valide une fois (`validate_band`, depuis le brouillon, le bot ou
  l'API ; `verdict_band.validated`) et ne s'applique qu'aux **nouvelles** variantes.
- Alimentation INSEE : `TOWER_FC_INSEE_INDICATORS` (liste JSON) ; tâche
  `factcheck:reference_feed` (24 h) qui enfile un job `factcheck.insee_refresh` par
  indicateur ; la dernière observation de la série devient une fiche `pending`
  (idempotence par `external_key`).

### Péremption et revalidation

- À la validation, `expires_at` = validation + durée du type d'affirmation, plafonnée
  par la prochaine publication de la fiche et à 6 h si la note est provisoire. Durées par
  défaut (jours) : statistique 120, fait historique 3 650, citation 3 650, texte
  juridique 180, situation en cours 2, procédure 14, bilan 365, conduite 365,
  accusation 90, prédiction 30, opinion 30, causalité 365, autre 180
  (`TOWER_FC_VERDICT_TTL_DAYS` pour les changer).
- Tâche `factcheck:expire` (10 min) : verdict périmé → `expired`, groupe
  `to_revalidate` (`queued` pour un verdict hérité), notes expirées, `verdict.expired`,
  job `factcheck.revalidate` ; notes provisoires périmées → `expired`.
- `factcheck.revalidate` : pour une statistique, une fiche plus récente validée est
  reliée et la bande recalculée ; une bande validée couvre-t-elle la variante, elle
  hérite ; sinon le groupe reste `to_revalidate` **sans nouvelle enquête** : seule une demande
  explicite de l'équipe en rouvre une. Une note
  manuelle (verdict sans enquête) n'est jamais refaite par les modèles.

### Voies de traitement et profil fixe

- `claim_groups.level` et les colonnes `level` des enquêtes, extractions et budgets sont
  une **voie de traitement** interne : `N1` (flux de masse), `N3` (compte suivi, demande
  de l'équipe), `N4` (demande renforcée). Elle sert aux portées de budget `level:N1..N4`
  et aux clés de dédoublonnage ; personne ne la modifie (ni forçage, ni promotion).
- Le profil de traitement (seuils d'appariement, réutilisation directe, plafonds
  unitaires, quota de brouillons) est **fixe** : `default_profile(settings)` le construit
  à partir des réglages, sans lecture en base. Changer un seuil = changer une variable
  `TOWER_FC_*` et redéployer. Les tables `processing_profiles` et `level_overrides` ne
  sont plus écrites.
- Budgets : `tower llm seed` crée les portées `level:N1..N4`
  (`TOWER_FC_LEVEL_BUDGETS_USD`) ; les embeddings sont imputés à la voie du contenu,
  l'arbitre à celle de l'affirmation.

### Réglages du lot 4

Voir [configuration.md](configuration.md#fact-check-v1-lot-4).

### Mesures du lot 4

Voir le résumé de session [sessions/2026-11-12-lot-4-v1.md](sessions/2026-11-12-lot-4-v1.md)
(RSS, index HNSW, évaluation). Index HNSW des groupes, jeu synthétique de 50 000 groupes
à vecteurs aléatoires (cas défavorable) : 65 Mo d'index ; construction en 25 s avec
`maintenance_work_mem = 64MB` (le graphe déborde après 36 870 vecteurs) et en 12 s avec
128 Mo ; requête des 5 plus proches en 1,1 ms en moyenne (`ef_search = 40`). Pour
~135 000 groupes par an, prévoir environ 175 Mo d'index et `maintenance_work_mem`
≥ 256 Mo lors d'une reconstruction.

## Lot 5 — V2 : flux de masse (extraction en micro-lots)

État : **livré en développement, sans clé d'API** (doublures `TOWER_LLM_FAKE=1`).
Décisions : [decisions.md](decisions.md#lot-5). Les récits, vagues, signaux de
coordination, l'ordonnanceur (promotion N2, priorités) et la vérification légère E5 ont
été **supprimés** : seul le flux ci-dessous reste.

### Flux

```
content_embeddings sans content_extractions
  └─ factcheck:compose_batches (60 s)
       └─ factcheck.extract_batch (fc-bulk, E2 en micro-lots, rôle extract_batch)
            └─ E3 + record_extraction ─▶ groupes « dormants » (aucune enquête)
```

Un groupe dormant porte un verdict seulement par réutilisation (rattachement ou bande).
Les extractions des comptes suivis gardent la **voie rapide** : priorité 10 pour
l'extraction et les étapes d'une enquête demandée, devant les jobs de masse (priorité 0)
quand un même worker sert plusieurs files. `TOWER_FC_MASS_FLOW=false` coupe le composeur.

### E2 en micro-lots

- Un contenu est **en attente** quand sa langue est traitée, que ce n'est pas une copie,
  que son auteur n'est pas un compte suivi actif (ceux-là sont extraits tout de suite) et
  qu'il n'a pas de ligne `content_extractions`. Le composeur prend les 500 plus anciens et
  ignore ceux déjà présents dans un job `factcheck.extract_batch` en attente.
- Composition (pure, `core/domain/factcheck/batching.py`) : les plus anciens d'abord ;
  jamais deux posts de cosinus > `TOWER_FC_BATCH_DISSIMILARITY` dans un lot ; au plus
  `TOWER_FC_BATCH_SIZE` posts (plafond dur 12) et `TOWER_FC_BATCH_MAX_TOKENS` ; un post
  qui contient un marqueur d'injection de prompt (anglais et français) part **seul**. Un
  lot part quand il est plein ou quand son plus ancien post a attendu
  `TOWER_FC_BATCH_MAX_WAIT_S`.
- Job `factcheck.extract_batch` : rôle `extract_batch`, voie N1, portée `level:N1`
  (`BudgetExhausted` ⇒ relance plus tard). Un post absent de la réponse
  (`TWR-FCK-039`) ou une affirmation infidèle au texte est rejoué seul (rôle `extract`).
  **Deux échecs de fidélité dans un lot, ou un canari contaminé** (`TWR-FCK-040`) : tout le
  lot est rejoué post par post (`replayed_solo`). Les affirmations du canari ne sont jamais
  enregistrées.
- Audit : chaque position a la probabilité `TOWER_FC_SOLO_AUDIT_RATE` d'être rejouée
  seule (`extraction_audits`, `discordant`).
- Enregistrement post par post : E3 puis `record_extraction` : nouveaux groupes
  **dormants**, rattachement et réutilisation inchangés. Toute extraction écrit
  `content_extractions` (`extracted`, `no_claim`).

### Réglages

Voir [configuration.md](configuration.md).

## Lot 6 — V3 : Atlas complet et qualité

Le lot 6 complète l'Atlas (statistiques internationales, droit de plusieurs juridictions,
actualité, registre de fiabilité éditable, registres par pays) et pose l'outillage de
qualité (évaluation étendue). Le recalibrage de la confiance et la distillation E1 livrés
à l'origine ont été supprimés.

### Ordre de résolution et sélection par juridiction

`core/adapters/knowledge/atlas.py` suit l'ordre de
[factcheck/connaissances.md](factcheck/connaissances.md) : fact-checks existants →
sources structurées → Wikipédia (et ses références) → **actualité** → recherche web
payante (en dernier). Les sources structurées sont choisies par la juridiction de
l'affirmation, pays par pays, à partir de `jurisdiction_sources` (lignes actives à
adaptateur) ; un pays sans ligne prend les valeurs par défaut
(`DEFAULT_COUNTRY_ADAPTERS`) :

| Type d'affirmation | Adaptateurs |
|---|---|
| `statistic` | adaptateurs `statistics` du pays (FR : `insee` ; EU : `eurostat`), puis toujours `eurostat`, `worldbank`, `oecd`, `imf` (ils ne répondent que pour un indicateur configuré du territoire : un échec de correspondance ne coûte aucun appel) |
| `legal_text`, `procedure` | adaptateurs `law` du pays : FR `legi_mirror` puis `legifrance` (API PISTE, seulement si le miroir n'a rien trouvé), EU `eurlex`, CH `fedlex`, CA `canada_laws` |
| tous (hors vérification légère E5) | `news_index` après l'encyclopédie ; `gdelt` en plus pour une `ongoing_situation` |

La recherche web est restreinte d'abord aux domaines primaires du registre **et** aux
domaines officiels du pays (`jurisdiction_sources.domain` de niveau primaire) : c'est le
repli d'un pays sans adaptateur dédié. Chaque source passe par `source_cache` (ou par
PostgreSQL pour les miroirs locaux) ; les sources gratuites restent avant la recherche
payante.

### Statistiques (Eurostat, Banque mondiale, OCDE, FMI)

`stat_common.py` + un adaptateur par API (`eurostat.py`, `worldbank.py`, `oecd.py`,
`imf.py`), chacun avec sa section « Verified » (documentation officielle et appels réels
du 2026-11-14). Ils renvoient une **valeur structurée** : `Evidence.extra` porte
`indicator`, `definition_variant`, `value`, `unit`, `period` (`2025`, `2025-Q3`,
`2025-07`), `territory`, `series_key`, et le texte n'est qu'une ligne déterministe. Les
indicateurs suivis viennent de `TOWER_ATLAS_STAT_INDICATORS` (format dans
[configuration.md](configuration.md)) : mots-clés (`aliases`), territoires, filtres.

- Eurostat : API Statistics JSON-stat 2.0 (`GR` → `EL`, `EU` → `EU27_2020`) ; `as_of`
  pris en compte pour les séries annuelles.
- Banque mondiale : API v2 (`[meta, lignes]`, valeurs nulles sautées) ; `EU` → `EUU`.
- OCDE : SDMX REST `format=jsondata`, gabarit de clé `{geo3}` ; `as_of` ignoré (signalé
  dans `extra["as_of"]`).
- FMI : DataMapper ; les projections (année future) sont exclues. **Non vérifié en
  réel** : l'API a répondu 403 (Akamai) depuis le bac à sable ; un 403 donne
  `TWR-ATL-005` et la source est sautée.

Le job `atlas.stat_refresh` (quotidien, un par indicateur et territoire) crée une **fiche
de référence en attente** (`origin = statistics`, clé
`<source>:<série>:<territoire>:<période>`, idempotent) : un relecteur la valide avant
qu'elle serve, comme pour l'INSEE.

### Droit

- **Miroir LEGI** (`legi_sync.py`) : listing de la DILA, plan (dump global puis
  différences quotidiennes après la dernière archive appliquée, `atlas_sync_state`),
  décompression gzip et lecture du format tar **en flux** (en-têtes analysés à la main,
  noms longs GNU et pax), seuls les articles des textes choisis sont lus (2 Mo au plus
  par membre), analysés par `safe_xml`, écrits par lots de 500
  (`ON CONFLICT … DO UPDATE` seulement si le contenu ou les dates changent) ; la liste
  de suppression de chaque différence est appliquée ; l'état est enregistré après chaque
  archive (reprise). Textes : `TOWER_ATLAS_LEGI_TEXTS`, par défaut les 9 textes
  prioritaires. Le **dump global** (1,3 Go) ne tient pas dans un bail de job : il
  s'importe une fois par `tower atlas legi-sync` ; le job quotidien `atlas.legi_sync`
  n'applique que des différences (10 au plus par passe) et journalise
  `atlas.legi_needs_bootstrap` tant que l'import initial manque. **Ajouter un texte** :
  l'ajouter à `TOWER_ATLAS_LEGI_TEXTS`, supprimer la ligne `legi` de `atlas_sync_state`
  et relancer `tower atlas legi-sync` (le dump est relu pour ce texte).
- **Mesure réelle (2026-11-14)** : dump du 2026-11-08 et 6 différences, 1,28 Go lus en
  flux, 2,83 millions de membres parcourus, **136 450 versions d'articles** des 8 codes
  (dont environ 42 500 en vigueur ; santé publique 48 052, travail 41 947, procédure
  pénale 19 137, sécurité intérieure 6 971, CESEDA 6 640, civil 6 358, pénal 3 791,
  électoral 3 530), 1 107 membres ignorés, **16,6 min**, RSS de pointe **118 Mo**.
  Table : **342 Mo** (195 Mo de données, 55 Mo d'index). La Constitution est rangée sous
  son identifiant JORF (`JORFTEXT000000571356`) dans le dump : identifiant corrigé et
  vérifié sur une différence réelle ; son chargement complet reste à faire (le dump a
  été coupé deux fois dans le bac à sable, voir le résumé de session).
- **`legi_mirror`** : référence exacte (« article 432-13 du code pénal », « art. L.
  1234-5 », « 49.3 » de la Constitution) puis recherche plein texte
  (`websearch_to_tsquery('french')`, `ts_rank`). La version retenue est celle **en
  vigueur à la date de l'affirmation** (`as_of`, sinon aujourd'hui) ; à défaut, la plus
  récente avec son état. Le texte transmis au juge **commence par les dates de
  vigueur** (« en vigueur du … au … ; état ABROGE »).
- **EUR-Lex** (SPARQL CELLAR : numéro CELEX, « règlement (UE) 2016/679 », mots du
  titre), **Fedlex** (SPARQL, numéro RS/SR ou titre en fr/de/it, ELI), **Lois du
  Canada** (index `Legis.xml` réduit et mis en cache 7 jours, puis lecture en flux de la
  loi jusqu'à l'article demandé) : métadonnées et passages seulement, jamais l'acte
  complet ; cache 7 jours.
- Non retenus : Justel, Legilux, LégisQuébec (accès automatisé non confirmé : portails
  `unverified` dans `legal_portals`, recherche restreinte à leur domaine).

### Actualité

- `news_feeds` amorcés par `tower atlas seed` (`core/atlas_seed_feeds.py`, 29 flux
  vérifiés un par un) : service public (franceinfo, France Inter, RFI, France 24, RTBF,
  RTS, Radio-Canada), presse nationale de sensibilités diverses (Le Monde, Le Figaro,
  Libération, L'Humanité, Valeurs actuelles, 20 Minutes, L'Express, Mediapart, Le JDD,
  Reporterre, La Libre Belgique), presse régionale (Ouest-France, La Dépêche du Midi, Sud
  Ouest, Le Progrès, DNA, Midi Libre), international (BBC, DW, Euronews, ONU Info,
  Commission européenne). Aucune agence : AFP et Reuters n'ont pas de flux gratuit
  officiel. Flux écartés faute de réponse valide le jour de l'amorçage : Les Échos, La
  Croix, Marianne, Le Télégramme, Le Soir, Le Point, L'Opinion, Le Parisien, La Voix du
  Nord. Tous les flux sont traités de la même façon : aucune règle ne dépend de leur
  orientation. Liste à relire par l'équipe.
- Job `atlas.news_poll` (créneau de 15 min, dédoublonné : une relève lente n'est jamais
  doublée) : lecture parallèle bornée (`TOWER_ATLAS_NEWS_CONCURRENCY`), GET
  conditionnel (ETag, Last-Modified), 2 Mo au plus par flux, analyse RSS 2.0, RSS 1.0 et
  Atom par `safe_xml`. Stockés : titre, chapeau (≤ 600 caractères, HTML retiré), date,
  URL, éditeur ; **jamais l'article**. Un flux en échec n'interrompt pas la relève
  (`failures`, `TWR-ATL-009` au 1er puis tous les 10 échecs). Purge horaire au-delà de
  90 jours.
- Reprises : SimHash du titre et du chapeau, distance ≤ 3 sur 72 h → même `cluster_id`.
  `news_index` (source de l'Atlas) renvoie **une seule preuve par grappe** (l'article le
  plus ancien), avec `cluster_size` informatif : une dépêche reprise par dix titres
  compte pour une seule source. Fenêtre : 30 jours avant `as_of`.
- **GDELT DOC 2.0** (`gdelt.py`, sans clé) : mode `artlist`, JSON, 5 s au moins entre deux
  appels du processus, cache 1 h, 429 → `TWR-ATL-002`. Titre, domaine et date seulement.

### Registre de fiabilité éditable

`core/usecases/registry.py` : création, modification (verrouillage optimiste sur
`version`), désactivation, historique (`source_registry_versions`), export publié,
toujours avec permission (`registry:read`, `registry:write`), instantané de version et
événement `source_registry.changed` dans la même transaction. API : voir
[api.md](api.md#lot-6--registre-de-fiabilité-et-registres-par-pays) ; bot :
`/registry` ([intercom.md](intercom.md)).

- Le niveau dépend du **processus éditorial**, jamais de l'orientation politique : un
  motif est exigé pour toute création, tout changement de niveau et toute
  désactivation.
- `controlled_by` est amorcé par le job `atlas.control_seed` (Wikidata, propriétés P749
  « organisation mère » puis P127 « propriétaire », relation terminée ignorée, libellés
  fr/en en alias) et **jamais réécrit** après une correction de l'équipe
  (`control_origin = team`). Une entrée sans QID n'est pas amorcée.
- `statutory_independence` exige un critère externe (`imf_sdds`, `imf_sdds_plus`,
  `ess_peer_review`, `statute`).

**Règle partie prenante (E7)** : `core/domain/factcheck/atlas.py`, `is_stakeholder`. Une
source est partie prenante quand l'affirmation est un bilan (`record`), une conduite ou
une accusation **et** que son éditeur, ou l'entité qui le contrôle selon le registre
(`controlled_by` et alias), figure parmi les entités de l'affirmation avec le rôle
`actor`, `accuser` ou `accused`. Jointure sur noms normalisés (accents, casse, formes
juridiques retirés), symétrique, sans modèle. Le passage ne compte alors ni comme origine
indépendante ni comme source primaire (`flags.stakeholder_passages` du brouillon).

### Registres par pays

`jurisdiction_sources`, `legal_portals`, `election_calendar` : amorcés par
`tower atlas seed` (`core/atlas_seed_registries.py` : FR, EU, CH, CA, BE, INT ; portails
FR, EU, CH, CA, BE, LU, CA-QC), éditables par l'API (`country_registry.changed`), jamais
écrasés après une modification humaine. **Aucun scrutin amorcé** : aucune date n'a pu
être confirmée sur une source officielle pendant la session (pages officielles en
erreur) ; à saisir par l'équipe. Ajouter un pays = remplir ces lignes ; passer un pays
en couverture A ou activer une langue exige d'abord un sous-ensemble de référence
étiqueté par l'équipe (procédure : [factcheck/international.md](factcheck/international.md)) :
rien n'est activé dans ce lot.

### Qualité : confiance

La confiance garde des **coefficients statiques** tirés des réglages
(`TOWER_FC_CONFIDENCE_COEFFICIENTS`) ; le recalibrage appris sur les revues et la
distillation du classifieur E1 ont été supprimés.

### Évaluation étendue

`tower factcheck eval` ajoute : part des affirmations **tranchées** (issue décisive) sans
recherche web payante (cible ≥ 70 %) et écart de calibration (ECE de la confiance contre
l'exactitude des issues décisives, cible < 0,1). Sous doublures, ces chiffres ne mesurent
rien de réel : seuls les outils sont livrés.

### Tâches périodiques au démarrage (correctif)

Les tâches périodiques s'exécutent désormais **une fois au démarrage** de chaque
processus hangar. Avant, l'origine 0 de l'horloge monotone (temps depuis le démarrage de
la machine) retardait les tâches quotidiennes d'un conteneur démarré depuis moins d'un
jour : un réplica redéployé plus souvent que tous les jours ne lançait jamais
l'alimentation INSEE ni les synchronisations. Les tâches sont des singletons et leurs
jobs sont dédoublonnés : une exécution par démarrage est sans effet de bord.

### N4 complet

Déjà en place avant le lot 6 : profondeur renforcée d'office, jamais de réutilisation
directe, plafond unitaire 0,60 $, budget `level:N4` (15 $) avec alertes de seuil,
quota. Ajouté : **expiration rapide** — un verdict N4 expire au plus tard
`TOWER_FC_N4_REVALIDATE_HOURS` (24 h) après sa validation ; il n'est plus réinvestigué
automatiquement (nouvelle demande de l'équipe nécessaire).

### RAM

Les synchronisations tournent dans le service hangar `atlas` (réplica dédié) : 79 Mo au
repos (8 s), 95 Mo après une relève réelle des 29 flux ; synchronisation LEGI complète :
118 Mo de pointe. Gate +1 Mo, hangar +1 Mo, intercom +0 Mo par rapport au lot 5. Gate ne
charge aucun adaptateur ; un hangar sans `atlas` ne charge ni `legi_sync`, ni `rss`, ni
`safe_xml`, ni les amorces (tests d'isolation). Aucun corpus en mémoire : recherche
plein texte dans PostgreSQL.

## Données

Tables du lot 3 : [database.md](database.md#fact-check-lot-3) ; du lot 4 :
[database.md](database.md#fact-check-v1-lot-4) ; du lot 5 :
[database.md](database.md#fact-check-v2-lot-5) ; du lot 6 :
[database.md](database.md#atlas-complet-lot-6). Événements :
[events.md](events.md). Codes : `TWR-FCK-*` et `TWR-ATL-*` dans [errors.md](errors.md).
