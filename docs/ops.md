# Exécution à distance (`ops:execute`)

Sources : `core/usecases/ops.py` (côté gate), `gate/routes/ops.py`,
`services/ops/executor.py` (exécuteur), `core/admin.py` (`tower ops trust-key`).
Décision : `ops:execute` donne **tous les droits** (code et requêtes arbitraires),
choix de Jules du 2026-12-03 ; la conception ci-dessous rend une compromission aussi
difficile que possible et la cantonne à un seul endroit
([strategie.md](strategie.md#opsexecute--tous-les-droits-décidé-par-jules)).

## Principe

1. **Exécuteur séparé** : le service hangar `ops`, sur **un réplica dédié**
   (`TOWER_SERVICES=ops`, `TOWER_QUEUES=ops`), seul détenteur de
   `TOWER_OPS_SIGNING_KEY` et, s'il y en a une, de l'URL de base privilégiée
   `TOWER_OPS_DATABASE_URL`. Gate n'exécute rien : il enregistre la commande et les
   signatures, puis met un travail `ops.execute` dans la file `ops`.
2. **Clés de confiance** : une clé WebAuthn ne peut signer une commande que si
   l'exécuteur l'a authentifiée avec son propre secret (`webauthn_credentials.ops_mac`,
   HMAC-SHA256 du compte, de l'ID de la clé et de sa clé publique). Gate ne connaît pas
   ce secret : même entièrement compromis, il ne peut pas ajouter de clé de confiance.
   Une clé se déclare une fois, depuis le réplica `ops` :

   ```bash
   railway run --service <ops> tower ops trust-key <id de la clé>    # GET /v1/auth/factors
   railway run --service <ops> tower ops untrust-key <id de la clé>
   ```

3. **Signature de chaque commande** : le défi WebAuthn est l'empreinte de la commande
   exacte (`ops_challenge` : identifiant, étape, type, mode, empreinte du corps, nonce,
   expiration, et pour une validation l'empreinte de l'aperçu). L'exécuteur recalcule ce
   défi depuis la base et vérifie **lui-même** chaque signature, le compteur de la clé,
   la permission du signataire (propriétaire ou `ops:execute` effective) et l'heure.
   Vérification de présence et d'identité de l'utilisateur exigée (`UV`).
4. **Usage unique, validité courte** : `TOWER_OPS_COMMAND_TTL` (60 s) entre la création
   et l'exécution ; l'exécuteur garde en mémoire les nonces déjà exécutés (borné), ce qui
   empêche de rejouer une étape signée même si la ligne est réécrite en base.
5. **Écritures en deux temps** (SQL `write`) : l'étape `preview` s'exécute dans une
   transaction annulée et enregistre son effet (lignes, nombre) ; la commande passe en
   `previewed`, étape `commit`, nouveau nonce et nouvelle expiration ; la validation
   demande une **seconde signature**, qui couvre aussi l'aperçu.
6. **Quatre yeux** : dès que deux comptes détiennent une clé de confiance et la
   permission, deux signataires distincts sont exigés (recalculé par l'exécuteur).
7. **Journal et alerte** : `ops.command_created`, `ops.command_signed`,
   `ops.command_finished`, `ops.key_trusted`/`untrusted` sont des actions critiques
   (journal chaîné) et notifiées aux propriétaires.

## Utilisation (site, session sécurisée ouverte avec une clé)

| Route | Rôle |
|---|---|
| `POST /v1/ops/commands` `{kind, mode, body}` | Créer : `kind` `sql` ou `python`, `mode` `read` ou `write`, corps de 20 000 caractères au plus |
| `POST /v1/ops/commands/{id}/options` | Options WebAuthn dont le défi est lié à la commande et à l'étape |
| `POST /v1/ops/commands/{id}/signatures` `{credential}` | Joindre sa signature ; mise en file quand le nombre de signataires est atteint |
| `GET /v1/ops/commands`, `GET /v1/ops/commands/{id}` | Statut, aperçu, résultat (tronqué) |

Les routes exigent `ops:execute` (critique : site, session sécurisée) **et** une session
sécurisée ouverte avec une clé WebAuthn (pas de TOTP ni de code de secours) :
`TWR-AUTH-006` sinon.

Statuts (`ops_commands.status`) : `awaiting_signature` → `queued` → `running` →
`succeeded` / `failed`, ou `previewed` (attend la signature de validation), `rejected`
(vérification refusée par l'exécuteur, `TWR-OPS-003`), `expired`.

## Exécution

- **SQL** : une instruction par commande, sur `TOWER_OPS_DATABASE_URL` (sinon la base
  principale), `statement_timeout` = `TOWER_OPS_TIMEOUT` ; `read` en transaction
  `READ ONLY` ; 200 lignes et 500 caractères par cellule au plus dans le résultat.
- **Python** : `python -I -c <corps>` dans un sous-processus du réplica `ops`, avec son
  environnement (donc ses secrets : c'est le « tous les droits » décidé), délai
  `TOWER_OPS_TIMEOUT`, sorties tronquées à 20 000 caractères. Pas d'aperçu possible : une
  seule étape signée.
- Erreur de la commande elle-même : statut `failed`, message enregistré
  (`TWR-OPS-005`, simple avertissement).

## Limites honnêtes

- Sur Railway, tous les services partagent en général le même utilisateur PostgreSQL :
  la séparation des droits n'est réelle que si `TOWER_OPS_DATABASE_URL` est un
  utilisateur privilégié **distinct** et que les autres services reçoivent un
  utilisateur restreint. À configurer au déploiement.
- Si l'ordinateur du signataire est compromis au moment où il signe, l'attaquant peut lui
  faire signer autre chose que ce qu'il croit : le site doit afficher clairement la
  commande avant la signature.
- La mémoire des nonces est propre au réplica : il ne doit y avoir **qu'un** réplica
  `ops`.

## Codes d'erreur

`TWR-OPS-001` commande introuvable (404), `002` état incompatible (409), `003`
signature refusée par l'exécuteur, `004` commande expirée (409), `005` échec de la
commande, `006` exécuteur non configuré (503), `007` clé non déclarée de confiance (403).
