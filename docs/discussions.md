# Discussions des cases

Un fil de discussion par case, volontairement simple (décision de Jules du 2026-12-04) :
des messages, des réponses, des réactions, une modération et la possibilité de fermer la
discussion. La discussion ne change jamais un verdict : seules les preuves ajoutées au
case le font.

Code : `core/domain/discussions.py` (règles pures), `core/models/discussions.py`,
`core/usecases/discussions.py`, `gate/routes/discussions.py`. Tables :
[database.md](database.md#discussions-des-cases-migrations-0024-et-0025). Endpoints :
[api.md](api.md#discussions). Événements : [events.md](events.md) (`discussion.*`). Outils
MCP : [mcp.md](mcp.md).

## Ce qu'on peut faire

| Action | Permission |
|---|---|
| Lire le fil | `discussions:read` et la visibilité du case (`cases:read`, ou `cases:read_public` pour un case publié) |
| Envoyer un message, répondre à un message | `discussions:post` (compte connecté, quota `discussions.post`) |
| Réagir à un message (et retirer sa réaction) | `discussions:post` (compte connecté) |
| Gérer les messages : masquer avec un motif public, rétablir | `discussions:moderate` |
| Fermer ou rouvrir la discussion d'un case | `discussions:moderate` |

## Messages

- **Texte en Markdown** (4 000 caractères au plus), stocké tel quel : le rendu est fait
  par le site (et l'extension). Le serveur ne produit pas de HTML ; le client doit
  assainir le rendu (pas de HTML brut, liens sûrs).
- `lang` obligatoire (code à deux lettres : tout contenu porte sa langue).
- `ai_assisted` : « préparé avec une IA » (toujours vrai pour un message envoyé par le
  MCP).
- **Réponses** : `parent_id` ; un seul niveau de fil (une réponse à une réponse est
  rattachée au message de départ). On ne répond pas à un message masqué.
- Pas de modification ni de suppression par l'auteur pour l'instant.

## Mentions

Syntaxe dans le texte (inspirée de Discord, sans ambiguïté avec le Markdown) :

| Mention | Syntaxe | Exemple |
|---|---|---|
| Une personne | `<@id_du_compte>` | `<@42>` |
| Un case | `<#id_court>` (6 à 8 caractères hexadécimaux) | `<#a1b2c3d4>` |

Le site insère cette syntaxe (par exemple via une saisie semi-automatique après `@` ou
`#`) et l'affiche comme un lien vers le profil ou le case. À l'envoi, le serveur garde
dans `mentions` et `case_mentions` les comptes (non bannis) et les cases **qui
existent**, sans doublon, 20 de chaque au plus ; le texte reste tel qu'écrit.
L'événement `discussion.message_posted` porte ces listes, pour de futures notifications.
La visibilité d'un case mentionné est contrôlée quand le site le lit.

## Réactions

- Un emoji (un seul pictogramme, avec modificateurs ou séquence ZWJ, 16 points de code au
  plus) ou un code `:nom:` (`[a-z0-9_+-]`, 30 caractères au plus). Ni lettres ni texte.
- Une réaction par personne et par emoji (ajout et retrait idempotents) ; 20 emojis
  différents au plus par message (`TWR-DSC-014`).
- Le fil renvoie pour chaque message `reactions: [{emoji, count, mine}]`, dans l'ordre de
  première apparition. Les réactions ne changent ni l'ordre du fil (toujours
  chronologique) ni un verdict.
- Pas de réaction sur un message masqué ; ses réactions ne sont pas affichées.

## Modération

- **Masquer / rétablir** un message, avec un motif public. Un message masqué garde sa
  place et son motif, sans texte, mentions ni réactions (les modérateurs voient le texte).
- **Fermer la discussion** d'un case : jusqu'à réouverture, ou jusqu'à une date (un an au
  plus), motif facultatif. Seuls les modérateurs écrivent alors (`TWR-DSC-003` pour les
  autres). Lecture inchangée.
- **Restreindre un compte** (`users:restrict`, [auth.md](auth.md)) : retire l'écriture
  (messages, réactions, contributions, demandes) jusqu'à la date de fin.

## Erreurs

`TWR-DSC-001` à `TWR-DSC-014` : [errors.md](errors.md) (`004`, `006` à `010` dépréciés).
