# Cases

Un case porte sur un contenu (un post X le plus souvent). Seul le type `fact_check`
existe (le type `moderation` a été supprimé, migration 0020 ; `TWR-DOS-009` est déprécié).
Depuis la session 4 de la refonte, le case **est** la méthode
([methodologie.md](methodologie.md)) : instruction à charge et à décharge, contributions,
verdict à quatre valeurs plus le contexte, relecture contradictoire, validation par un
éditeur, corrections versionnées.

## Cycle de vie

```
requested ──▶ investigating ──▶ reviewing ──▶ published
 (Demandé)    (En instruction)  (En relecture)  (Publié)
    ▲   │            │  ▲            │
    │   ▼            ▼  └────────────┘ (renvoi pour modifications)
    └─ closed ◀──────┴───────────────┘
       (Classé)
```

| Transition | Permission | Raison | Par |
|---|---|---|---|
| requested → investigating | `cases:review` | — | `POST /transitions` : prendre le case (l'acteur devient l'enquêteur, `investigator_id`) |
| investigating → requested | `cases:review` (l'enquêteur) ou `queue:manage` | oui | `POST /transitions` : rendre le case |
| investigating → reviewing | `cases:review` (l'enquêteur) | — | `POST /verdict/submit` uniquement |
| reviewing → investigating | `cases:review` | oui | relecture « modifications demandées » ou `POST /transitions` ; dans les deux cas, le verdict soumis repasse en `draft` (pour `POST /transitions`, l'historique note `verdict_reverted_to_draft` avec sa version) |
| reviewing → published | `cases:decide` | — | `POST /validate`, ou relecture `approve` avec `publish` par un éditeur |
| requested → closed | `queue:manage` | oui | retirer de la file |
| investigating / reviewing → closed | `cases:decide` | oui | classer (depuis `reviewing`, le verdict soumis repasse en `draft`) |
| closed → requested | `queue:manage` | oui | rouvrir |

- Le graphe et les permissions sont définis dans `core/domain/cases.py` (`WORKFLOWS`,
  `transition_permission`, `REASON_REQUIRED`). Transition interdite : `TWR-DOS-002`
  (409) avec `details.allowed` ; raison manquante : `TWR-DOS-022`.
- `POST /v1/cases/{id}/transitions` refuse `reviewing` et `published` (`TWR-DOS-002`) :
  ces étapes passent par leurs cas d'usage, qui vérifient la méthode.
- **Anciens statuts** : `received`, `in_review`, `validated`, `rejected`. La migration
  0023 a converti les lignes (→ `requested`, `investigating`, `published`, `closed`) et la
  migration 0024 a resserré la contrainte `CHECK` sur les cinq statuts (contract). Le code
  traduit encore un ancien nom (`normalize_status`), par exemple comme filtre ou cible de
  transition envoyée par un ancien client.
- **Discussion** : chaque case a un fil de discussion, voir [discussions.md](discussions.md).
- Concurrence : la ligne est verrouillée pendant chaque écriture ; `expected_version`
  facultatif (`TWR-GEN-003`).
- Brouillons du pipeline (`review_draft`) : leur relecture à quatre yeux (avis favorable
  d'un vérificateur, puis validation d'un éditeur) fait avancer le case sans repasser
  par les contrôles du circuit (`apply_transition(check_permission=False)`).

## File unique

`GET /v1/cases/queue` (`cases:read`) liste les cases `requested` par score décroissant.
Le score est public et **aveugle à l'auteur** (`methodology.queue_score`, recopié en SQL
dans `usecases/case_queue.py`) ; chaque composante est renvoyée :

| Composante | Calcul |
|---|---|
| Demandes | `10 × ln(1 + demandeurs distincts)` |
| Portée | `4 × log10(1 + reach)` (vues ou abonnés, renseignés par `queue:manage`) |
| Risque | 25 si `health`, `safety`, `elections` ou `disaster`, 0 si `none` |
| Ancienneté | `+1` par 6 h d'attente, au plus `+12` (72 h) |
| Ajustement | `priority` (−100 à 100), fixé par `queue:manage` |

- **Demandes** : une personne compte une fois (`case_requests`). Un contenu qui a déjà un
  case ouvert n'en reçoit pas d'autre : `POST /v1/cases` rejoint le case existant
  (`case.requested`) ; `POST /v1/cases/{id}/requests` dit « moi aussi ». Un case ouvert
  par un service (radar, pipeline) part de 0 demande. L'ouverture d'un case consomme le
  quota `cases.create` ; `priority` à l'ouverture n'est retenue que pour `queue:manage`.
- `POST /v1/cases/{id}/queue` (`queue:manage`) : `{reason, adjustment?, risk?, reach?}`,
  raison obligatoire, avant/après dans l'historique (`kind = queue`) et `case.queue_changed`.

## Instruction et contributions

Code : `core/usecases/case_instruction.py`, routes `gate/routes/case_instruction.py`.

**Cadrage** (`case_instructions`, une ligne par case). L'enquêteur écrit d'abord
l'affirmation neutre, les conditions de vérité (`true_if`, `false_if`), l'intuition de
départ et les hypothèses concurrentes (2 au moins ; 4 par défaut si la liste est vide).
Le case doit être `investigating`. Avant la première preuve acceptée
(`research_started_at` vide), le cadrage se réécrit librement. Ensuite, toute
modification exige une raison (`TWR-DOS-012`) : `revisions` augmente et l'historique
(`case_events`, kind `framing`) garde `before` et `after`.

**Preuves** (`case_evidence`). Le case doit être `requested` ou `investigating`.
- Enquêteur : cadrage obligatoire (`TWR-DOS-010`), preuve `accepted` d'emblée ; la
  première fixe `research_started_at`.
- Autre personne : `cases:contribute` + quota `contributions.submit`, preuve `proposed`.
  L'enquêteur ou un titulaire de `cases:decide` accepte ou rejette (rejet : raison
  obligatoire, `TWR-DOS-022` ; déjà décidée : `TWR-DOS-025`). Accepter fixe aussi
  `research_started_at`.
- Champs : `side` (refutes/supports), `source_rank` (primary/official/press/other),
  `summary` (1 à 4000), `quote`, `url` http(s), `origin` (clé d'indépendance, par défaut
  l'hôte de l'URL), `competent`, `stakeholder`, `discriminating`, `source_date`,
  `ai_assisted`, `conflict_of_interest`.

**Notes proposées** (`case_note_proposals`). `cases:contribute` + quota, case ouvert
(requested/investigating/reviewing), texte de 1 à `NOTE_MAX_CHARS` (liens exclus), langue
sur 2 lettres, 10 liens http(s) au plus. Même décision que pour les preuves.

**Corriger ou retirer sa contribution.** L'auteur (même compte, ou même libellé pour une
contribution sans compte), et lui seul (`TWR-DOS-028`), corrige son élément
(`PATCH …/evidence/{id}`) ou sa note (`PATCH …/notes/{id}`), ou la retire
(`POST …/withdraw`, motif facultatif). Un élément accepté corrigé par quelqu'un d'autre que
l'enquêteur repasse `proposed`. Un retrait passe la contribution en `rejected`, motif
« Withdrawn by its contributor[: motif] ». Une contribution rejetée ou retirée ne change
plus. L'historique ne garde que les noms des champs modifiés (`step` = `edit` ou
`withdraw`). Événements `case.evidence_edited`, `case.note_edited`,
`case.evidence_withdrawn`, `case.note_withdrawn`.

**Visibilité.** Lecture : `cases:read`. Les contributions rejetées et l'identité des
contributeurs (`contributed_by`, `contributor_account_id`, `decided_by`) ne sont servies
qu'aux titulaires de `cases:review` (sinon `null`) ; les autres voient les contributions
acceptées et les leurs (`mine: true`).

**Demande IA.** Refusée (`TWR-FCK-051`) tant que `TOWER_FC_AI_INVESTIGATIONS` vaut `false` (défaut). `factcheck:ai_request` + quota ; case requested/investigating avec un
contenu (`content_id` ou `x_post_id`), sinon `TWR-DOS-027`. Même file que
`POST /v1/factcheck/requests` (dédoublonnée). Si le contenu a déjà un case ouvert,
le brouillon qui en résulte ne crée pas de case : il rattache le groupe d'affirmations,
fixe `verdict_id` s'il est vide et ajoute une note proposée `ai_assisted` (auteur
`contributor_account_id` nul). Le résultat du modèle est une contribution, jamais un verdict.

## Verdict, relecture, publication, corrections

Code : `core/usecases/case_verdicts.py`. Toute écriture publie son événement et ajoute une ligne d'historique (`verdict`, `review`, `correction`) dans la même transaction. Le verdict proposé reste masqué jusqu'à la validation : ni les événements ni l'historique ne portent la véracité d'un brouillon.

**Brouillon** (`PUT /v1/cases/{id}/verdict`). L'enquêteur, sur un case `investigating` dont le cadrage existe (`TWR-DOS-010` sinon), écrit ou remplace l'unique ligne `draft` (version = 1 + dernière version du case). Règles de `parse_verdict` (quatre verdicts, cohérence véracité/contexte, note, « ce qui changerait », vocabulaire d'incertitude) ; langue de la note sur 2 lettres ; 10 liens http(s) au plus ; fiche ≤ 20 000 caractères. Les six tests d'orientation peuvent être partiels ; `orientation_notes` porte la réponse écrite à chaque test (1 000 caractères au plus, réservée à l'équipe), et la vérification à blanc avertit d'un test coché sans réponse. Une ligne `submitted` ne se modifie pas. Toutes les erreurs de méthode sont renvoyées d'un coup (`details.problems` : `field`, `message`, `allowed` pour une valeur fermée ; `verdict_problems` dans `core/domain/methodology.py`). Chaque enregistrement ajoute une ligne d'historique `verdict` avec `revision` (1, 2…, par version) et `changed` (noms des champs modifiés, jamais leurs valeurs).

**Vérification à blanc** (`POST /verdict/check`, `cases:review` ; MCP `check_verdict_readiness`). Rien n'est écrit (`core/usecases/case_readiness.py`). Sur les champs donnés ou le brouillon enregistré : rôle (seul l'enquêteur soumet), statut, cadrage, règles du verdict, six tests, preuve pour `true` / `false` → `blocking` (tous les points) et `ready`. Avertissements non bloquants : condition « vrai si » ou « faux si » qui répète l'affirmation (mots communs ≥ 70 %) ; trou chronologique (aucun élément daté dans les 3 jours avant le post : chercher de J-15 à J+3, date du post lue sur le contenu ou dans l'identifiant X) ; éléments acceptés qui vont dans l'autre sens que le verdict. La même liste de contrôle nourrit `you` dans l'outil MCP `get_case` (rôle, prochaine étape, étiquette de l'enquête automatique liée).

**Soumission** (`POST /verdict/submit`). Les six tests cochés (`TWR-DOS-016`) ; pour `true` et `false`, preuve suffisante sur les éléments **acceptés** : une source primaire ou deux sources indépendantes (`TWR-DOS-017`). La ligne passe à `submitted`, le case à `reviewing`.

**Relecture** (`POST /reviews`, `cases:review`). Jamais l'auteur du verdict (`TWR-DOS-018`). Dans les deux cas, la meilleure objection est écrite (test 6, `TWR-DOS-019`). `approve` : les six tests vérifiés et une réponse à l'objection ; `confirm_orientation: true` coche les six tests d'un coup (le relecteur confirme les cases cochées et les réponses écrites de l'auteur, `orientation` est alors ignoré). `request_changes` : commentaire obligatoire ; la ligne revient en `draft`, le case en `investigating`. Si le risque du case n'est pas `none`, `premortem_suggested` vaut `true` (texte du pré-mortem facultatif).

**Approuver et publier en une action** (`publish: true`, avec `approve` seulement, sinon `TWR-DOS-019` ; `cases:decide`, sinon `TWR-AUTH-005`, vérifiés avant toute écriture). Le relecteur éditeur est aussi le valideur : dans la même transaction, la relecture est enregistrée (`case.reviewed`), puis le verdict est publié exactement comme par `POST /validate` (ligne `published`, passerelle, historique `verdict` étape `validate`, transition vers `published` ; `reason` facultative). Les quatre yeux restent réels : le relecteur n'est jamais l'auteur. Une relecture par un vérificateur sans `cases:decide` attend toujours la validation d'un éditeur.

**Validation** (`POST /validate`, `cases:decide`). Nécessaire seulement quand la relecture n'a pas publié (relecteur sans `cases:decide`). Exige une relecture `approve` de la version soumise, par un compte autre que l'auteur ; le valideur n'est pas l'auteur (`TWR-DOS-020`/`018`). Une approbation antérieure à un renvoi puis une nouvelle soumission ne compte plus. La ligne passe à `published`, la précédente à `superseded`, le case à `published`. **Passerelle vers l'API publique** : si le case est lié à un groupe d'affirmations (`case_claim_groups`, ou `cases.verdict_id` → groupe), un `Verdict` actif est créé pour ce groupe comme à la validation d'un brouillon (précédent remplacé, groupe `verified`, note validée avec sa traduction, `verdict.published`), et son id est conservé dans `case_verdicts.verdict_id`. Sans groupe, pas de passerelle : le verdict reste public via les routes du case. « Exact » est publié comme les autres.

**Corrections** (`POST /corrections`, `cases:decide`). Dossier publié, raison obligatoire (`TWR-DOS-022`), `kind` ∈ `clarification | substantive | verdict_change` ; `verdict_change` exige une véracité différente, les autres la même (`TWR-DOS-026`). Nouvelle ligne `published` (version + 1, `correction_of_id`), précédente `superseded`, passerelle rejouée. Journal public : `GET /v1/corrections`.

**Lecture** (`GET /verdict`). Tout lecteur du case voit la ligne publiée. Les détenteurs de `cases:review` voient aussi la ligne ouverte (brouillon ou soumise), ses relectures et l'identité des auteurs ; les autres ne voient jamais le verdict proposé, seulement `under_investigation` (demandé, en instruction ou en relecture).

**État de vérification d'un contenu** (`GET /v1/factcheck/status`) : `unverified` (aucun case, ou contenu inconnu), `in_progress` (case ouvert), `verified` (case publié, avec la véracité). Le `short_id` du case n'est donné que si `verified` ou si l'appelant a `cases:read`.

## Visibilité

| Lecteur | Voit |
|---|---|
| `cases:read_public` seul | Cases publiés, verdicts validés |
| `cases:read` (rôle de base depuis la migration 0023, décochable ; pas les visiteurs anonymes, dont les réponses sont mises en cache) | Cases de tous statuts avec le bandeau `under_investigation` (« En instruction, pas un verdict »), statut, cadrage, contributions acceptées ; **jamais** le verdict proposé avant validation |
| `cases:review` | Tout : brouillons, verdict proposé, relectures, acteurs, champs internes |

Un case non visible renvoie 404 (`TWR-DOS-001`), pour ne pas révéler son existence.

## Publication sur X

Aucune publication automatique. Une fois le case `published`, l'équipe publie elle-même
sur X puis colle le lien : `POST /v1/cases/{id}/publish` (`cases:publish`, `{url}`),
validé (`https://x.com/<compte>/status/<id>`, `TWR-DOS-003`), refusé avant la validation
du verdict (`TWR-DOS-002`). Événement `case.x_published`.

## Historique, journal et événements

Chaque écriture ajoute une ligne à `case_events` (`kind` : `transition`, `framing`,
`evidence`, `note`, `verdict`, `review`, `correction`, `queue`, `request`, `ai_request` ;
`from_status = to_status` hors transitions) et publie son événement dans la même
transaction, ce qui écrit aussi l'entrée du journal des actions. La charge utile contient
l'état du case (IDs en chaînes, statut normalisé, `request_count`, `risk`,
`investigator_id`), jamais le texte d'une preuve ou d'une note, ni le verdict proposé.
Topics : [events.md](events.md).
