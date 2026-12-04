# Discussions des cases

Un fil de discussion par case, pour débattre de l'affirmation et des preuves. Principe
([strategie.md](strategie.md), section 6) : **la discussion alimente l'instruction, elle
ne la remplace pas**. Le verdict ne change que par des preuves versées au case et des
objections auxquelles l'équipe a répondu, jamais par le volume ou la tonalité des
messages. Ni vote ni score : ordre chronologique, filtre par type.

Code : `core/domain/discussions.py` (règles pures), `core/models/discussions.py`,
`core/usecases/discussions.py`, `gate/routes/discussions.py`. Tables :
[database.md](database.md#discussions-des-cases-migration-0024). Endpoints :
[api.md](api.md). Événements : [events.md](events.md) (`discussion.*`).

## Messages

| Type (`kind`) | Sens | Réponse de l'équipe |
|---|---|---|
| `question` | Question | — |
| `refutes` | Élément à charge (contre l'affirmation) | — (peut être versé au case) |
| `supports` | Élément à décharge (pour l'affirmation) | — (peut être versé au case) |
| `method_objection` | Objection de méthode | **obligatoire** |
| `correction_request` | Demande de correction | **obligatoire** |
| `comment` | Commentaire | — |

- Champs : `body` (4 000 caractères au plus), `lang` (code à deux lettres : tout contenu
  porte sa langue), `source_url` facultatif (`http(s)`), `ai_assisted` (« préparé avec une
  IA »), `parent_id` pour répondre.
- **Un niveau de fil** : une réponse à une réponse est rattachée au message de départ.
  On ne répond pas à un message masqué.
- **Lecture** : `discussions:read` et la visibilité du case (`cases:read`, ou
  `cases:read_public` pour un case publié). Un message masqué garde sa place, son type et
  son motif, sans texte ni lien (les modérateurs voient tout).
- **Écriture** : connexion obligatoire (un compte ; un service seul ne peut pas écrire,
  `TWR-DSC-012`), `discussions:post`, quota `discussions.post` (50 par jour par défaut,
  [quotas.md](quotas.md)).
- **Marques** calculées à l'écriture : `team` (l'auteur détient `cases:respond`) et
  `post_author`.

## Droit de réponse

Un message est marqué `post_author` quand son auteur a lié (par OAuth, donc vérifié) le
compte X qui a écrit le post du case. Le site le met en évidence à côté du verdict, pas
dedans.

## Réponse obligatoire

Chaque objection de méthode et chaque demande de correction naît `pending`. Un membre de
l'équipe (`cases:respond`) répond `accepted` (le case est corrigé, par le circuit des
corrections de [cases.md](cases.md)) ou `rejected`, avec un **texte motivé obligatoire**.
On ne répond pas à son propre message (`TWR-DSC-007`). Une réponse peut être révisée
(`revision` dans l'événement, journal des actions). Le fil affiche le compteur
« en attente / traitées » (`pending`, `handled`).

## Versement au case

Un élément `refutes` ou `supports` **sourcé** et visible peut être versé au case comme
élément d'instruction (`case_evidence`), une seule fois, par son auteur ou par un
vérificateur (`cases:review`). Il suit alors la méthode : accepté d'emblée s'il est versé
par l'enquêteur du case, sinon proposé (`cases:contribute`, quota
`contributions.submit`) ; la personne qui verse indique le rang de la source. Le case doit
être demandé ou en instruction.

## Modération et contre-pression

- **Masquer / rétablir** un message (`discussions:moderate`), avec un motif public.
- **Signalements** : toute personne connectée qui lit le fil peut signaler un message
  (une fois ; jamais le sien), avec un motif (`attack`, `off_topic`, `spam`, `camp_call`,
  `other`). Un modérateur maintient (le message est masqué, motif « report: … » par
  défaut) ou écarte ; tous les signalements ouverts du message reçoivent la même décision.
  Rien sur le signaleur dans les événements.
- **Mode lent** (`slow_mode_s`, 0 à 3 600 s) : un message par compte et par intervalle sur
  le fil (`TWR-DSC-004`, `429`, contexte `retry_after_s`). Modérateurs et équipe non
  ralentis.
- **Fermeture temporaire** : motif et date de fin obligatoires (30 jours au plus,
  renouvelable). Un fil fermé n'accepte plus que les **demandes de correction**
  (`TWR-DSC-003` sinon) ; les modérateurs peuvent toujours écrire.
- **Restriction d'un compte** (`users:restrict`) : voir [auth.md](auth.md) ; elle retire
  l'écriture (discussions, contributions, demandes) jusqu'à sa date de fin.

## Notifications

Les objections de méthode, les demandes de correction et les signalements sont notifiés à
l'équipe sur Discord (canal des cases, [intercom.md](intercom.md)). Le forum Discord des
cases reste l'espace interne : aucun message n'y est recopié.

## Erreurs

`TWR-DSC-001` à `TWR-DSC-012` : [errors.md](errors.md).
