# Quotas quotidiens par compte

Mécanisme commun de limitation par compte et par jour (UTC). Code :
`core/domain/quotas.py` (pur : catalogue, paliers, calcul), `core/usecases/quotas.py`
(compteur, rôles, purge), `gate/routes/quotas.py`.

## Catalogue et limites par défaut

Limite d'un compte pleinement de confiance (facteur 1,0) sans surcharge de rôle.

| Quota | Défaut |
|---|---|
| `cases.create` | 10 |
| `factcheck.ai_request` | 3 |
| `discussions.post` | 50 |
| `contributions.submit` | 20 |
| `mcp.calls` | 500 (un par appel d'outil du [MCP](mcp.md)) |
| `citations.check` | 100 (une page réellement lue par `check_citation` ; lecture en cache gratuite) |
| `signups.ip` | 5 (par IP, via `consume_subject`) |

## Limite effective

1. Base = **maximum** des limites définies par les rôles du compte (rôle de base implicite
   et rôles attribués) ; sinon le défaut. `0` = quota désactivé.
2. Multipliée par le **facteur de palier** : compte de moins de 7 jours 0,25 ; moins de
   30 jours 0,5 ; ensuite 1,0. Un lien fort (compte X ou Discord lié) et 5 contributions
   acceptées font chacun monter d'un palier (plafond 1,0).
3. Résultat : `max(1, floor(base × facteur))` (sauf base 0 → 0).

Les propriétaires, l'acteur système et les acteurs sans compte ne sont pas limités
(`consume` renvoie `-1`).

## Utilisation

`consume(session, actor, Quota.X, amount=1)` renvoie le reste ; il lève `QuotaExceeded`
(`429`, `TWR-QTA-001`, contexte `quota`, `limit`, `resets_at`). L'incrément est atomique
(`INSERT … ON CONFLICT DO UPDATE … WHERE used + n <= limite`) : deux requêtes concurrentes
ne dépassent jamais la limite. Le premier insert respecte aussi la limite.
`consume_subject` fait de même pour un sujet hors compte (inscriptions par IP).
Branchements : `cases.create` (demandes de case), `contributions.submit` (éléments et notes proposés), `factcheck.ai_request` (une demande dédoublonnée ne coûte rien), `discussions.post` (messages des discussions, voir [discussions.md](discussions.md)).

## Limites par rôle

`PUT /v1/roles/{id}/quotas` (`quotas:manage`, permission critique) remplace la carte
`roles.quotas`. Même règle de hiérarchie que `update_role`. Événement `role.quotas_updated`
(journal d'audit).

## Stockage et purge

Table `quota_counters` (`subject`, `quota`, `day`, `used`). La maintenance quotidienne
(`tower:retention:purge`) supprime les lignes de plus de 7 jours.
