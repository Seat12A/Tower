# Configuration

Source : `src/tower/core/config.py`. Préfixe `TOWER_`, sauf les variables injectées
par Railway. Un fichier `.env` est lu en local (voir `.env.example`).

## Général

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_ENV` | `dev` | `dev`, `test` ou `prod` (l'image Docker fixe `prod`) |
| `TOWER_PROCESS` | fixé par la CLI | Nom du processus, ajouté à chaque log |
| `TOWER_LOG_LEVEL` | `info` | `debug`, `info`, `warning`, `error` |
| `TOWER_LOG_FORMAT` | `console` en dev, `json` sinon | Rendu des logs |

## Base de données

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_DATABASE_URL` ou `DATABASE_URL` | `postgresql://postgres@localhost:5432/tower` | URL PostgreSQL. `postgres://` est accepté. `sslmode` est traduit pour asyncpg |
| `TOWER_DB_POOL_SIZE` | `5` | Connexions du pool par réplica |
| `TOWER_DB_MAX_OVERFLOW` | `0` | Connexions supplémentaires temporaires |
| `TOWER_DB_POOL_TIMEOUT` | `10` | Attente maximale d'une connexion (s) |
| `TOWER_DB_STATEMENT_TIMEOUT_MS` | `30000` | `statement_timeout` côté serveur |

## gate

| Variable | Défaut | Description |
|---|---|---|
| `PORT` / `TOWER_PORT` | `8000` | Port d'écoute (Railway injecte `PORT`) |
| `TOWER_HOST` | `::` | Écoute IPv4 et IPv6 (requis par le réseau privé Railway). En local sans IPv6 : `0.0.0.0` |
| `TOWER_AUTH_CACHE_TTL` | `15` | Durée du cache des tokens et rôles (s). Délai maximal d'une révocation |
| `TOWER_SSE_HEARTBEAT_SECONDS` | `15` | Intervalle des commentaires keepalive SSE |
| `TOWER_SSE_BATCH_SIZE` | `200` | Événements lus par requête SQL |
| `TOWER_CORS_ORIGINS` | vide | Origines autorisées pour le site (méthodes GET et POST ; en-têtes `Authorization`, `Content-Type`, `X-Installation-Token`), séparées par des virgules. Inutile pour l'extension, dont le service worker n'est pas soumis au CORS (voir [extension.md](extension.md)) |
| `TOWER_ADMIN_DISCORD_IDS` | vide | IDs Discord des **propriétaires**, séparés par des virgules : toutes les permissions attribuables, aucun refus possible, au-dessus de tout rôle, non modifiables par les autres (voir [auth.md](auth.md)) |

## hangar

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_SERVICES` | `ping` | Services activés, séparés par des virgules |
| `TOWER_QUEUES` | vide | Files consommées ; vide = toutes celles des services activés |
| `TOWER_WORKER_CONCURRENCY` | `4` | Jobs simultanés par réplica |
| `TOWER_JOB_LEASE_SECONDS` | `300` | Bail d'un job réservé ; au-delà, le reaper le récupère |
| `TOWER_JOB_POLL_INTERVAL` | `5` | Polling de secours si une notification est perdue (s) |
| `TOWER_SHUTDOWN_GRACE_SECONDS` | `20` | Temps laissé aux jobs en cours après SIGTERM. Doit être < `drainingSeconds` Railway |

## Modèles (LLM)

Voir [llm.md](llm.md). Les clés sont des secrets : lues par la configuration
(`SecretStr`), jamais journalisées ni mises dans un contexte d'erreur.

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_OPENAI_API_KEY` | vide | Organisation OpenAI **sans** partage des données (routes `data_sharing_ok = false`). Facultative depuis le 2026-11-14 : aucune route de modèle par défaut n'est sans partage ; si elle est vide, les embeddings utilisent la clé avec partage |
| `TOWER_OPENAI_API_KEY_SHARED` | vide | Organisation OpenAI **avec** partage (allocation gratuite ; données publiques seulement) |
| `TOWER_ANTHROPIC_API_KEY` | vide | Clé Anthropic |
| `TOWER_OPENAI_USAGE_TIER` | `1` | Palier d'usage OpenAI (1 à 5) : fixe l'allocation gratuite quotidienne |
| `TOWER_LLM_FREE_MARGIN` | `0.10` | Marge appliquée à l'estimation avant d'utiliser l'allocation gratuite |
| `TOWER_LLM_MODEL_SUBSTITUTIONS` | modèles Anthropic → OpenAI | JSON `{"modèle": "remplaçant"}` appliqué par le routeur à toutes les routes ; `{}` désactive. Défaut temporaire : voir [llm.md](llm.md#substitution-temporaire-des-modèles-anthropic) |

## Ingestion et fact-check

Voir [ingestion.md](ingestion.md).

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_FC_LANGUAGES` | `fr,en` | Langues traitées par le fact-check (sous-étiquettes BCP 47) |
| `TOWER_INGEST_MAX_ITEMS` | `50` | Items au plus par lot d'ingestion |
| `TOWER_INGEST_DAILY_QUOTA` | `500` | Items acceptés par installation et par jour UTC |
| `TOWER_OEMBED_ENABLED` | `true` | Vérifie les contenus de l'extension par l'intégration publique d'X (oEmbed), voir [ingestion.md](ingestion.md#vérification-des-contenus) |
| `TOWER_OEMBED_URL` | `https://publish.x.com/oembed` | Point d'accès oEmbed |
| `TOWER_OEMBED_PER_MINUTE` | `30` | Requêtes oEmbed par minute, tous réplicas confondus (1 à 120) |
| `TOWER_OEMBED_DAILY_MAX` | `20000` | Requêtes oEmbed par jour UTC ; `0` coupe la vérification |
| `TOWER_OEMBED_CONCURRENCY` | `2` | Requêtes oEmbed simultanées dans un lot (1 à 8) |
| `TOWER_OEMBED_MAX_AGE_H` | `24` | Seuls les contenus vus depuis moins de N heures sont vérifiés |
| `TOWER_OEMBED_TIMEOUT_S` | `10` | Délai d'une requête oEmbed (secondes) |
| `TOWER_HTTP_USER_AGENT` | `Seat12A-Tower/0.1` | User-Agent des récupérations web ; y ajouter une URL de contact générique, jamais une adresse personnelle |

### Pipeline de fact-check (services `factcheck` et `investigate`)

Voir [fact-check.md](fact-check.md#réglages).

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_LLM_FAKE` | `false` | Fournisseur de modèles factice (développement, smoke test, démonstration de l'évaluation). **Refusé** quand `TOWER_ENV=prod` (`TWR-FCK-016`) |
| `TOWER_FC_DRAFT_DAILY_QUOTA` | `50` | Brouillons envoyés en relecture par jour UTC ; le surplus attend une place |
| `TOWER_FC_CAP_STANDARD_USD` | `0.10` | Plafond de coût d'une enquête standard : au-delà, pas d'escalade |
| `TOWER_FC_CAP_REINFORCED_USD` | `0.40` | Plafond d'une enquête renforcée (N3) |
| `TOWER_FC_CAP_N4_USD` | `0.60` | Plafond d'une enquête N4 |
| `TOWER_FC_AI_INVESTIGATIONS` | `false` | Enquêtes par grand modèle (cadrage, jugement, second avis, objection, rédaction). `false` : une demande lit le post et en extrait les affirmations (petits modèles), sans enquête ; `POST /v1/cases/{id}/ai-request` répond `TWR-FCK-051` ; un job d'enquête encore en file termine l'enquête en `failed` sans appel de modèle ; les brouillons en attente ne sont plus ouverts en cases |
| `TOWER_FC_REQUEST_LEVEL` | `N3` | Niveau d'un fact-check demandé par l'équipe (bot, `POST /v1/factcheck/requests`) : `N3` (profondeur standard, renforcée seulement en cas de doute, réutilisation permise) ou `N4` (toujours renforcée, modèles les plus forts, jamais de réutilisation) |
| `TOWER_FC_N4_REVALIDATE_HOURS` | `24` | Revalidation continue du N4 : un verdict N4 expire (et repart en enquête renforcée, sans réutilisation directe) au plus tard N heures après sa validation |
| `TOWER_FC_SEARCHES_STANDARD` | `4` | Recherches web d'une enquête standard |
| `TOWER_FC_SEARCHES_REINFORCED_EXTRA` | `4` | Recherches web supplémentaires en profondeur renforcée |
| `TOWER_FC_PASSAGES_STANDARD` | `30` | Passages donnés au juge (environ 160 tokens chacun) |
| `TOWER_FC_PASSAGES_REINFORCED` | `60` | Idem en profondeur renforcée |
| `TOWER_FC_PASSAGE_MIN_RELATIVE_SCORE` | `0.15` | Seuil de pertinence : un passage dont le score BM25 est sous cette fraction du meilleur score n'est pas donné au juge (`0` désactive). Ajouté après l'export du 2026-11-22 (articles de loi et actualités sans rapport cités dans les notes) |
| `TOWER_FC_PASSAGE_WORDS` | `120` | Taille cible d'un passage (mots) |
| `TOWER_FC_CONFIDENCE_COEFFICIENTS` | vide | Objet JSON qui remplace des coefficients de la confiance (noms de `Coefficients` dans `core/domain/factcheck/confidence.py`) |
| `TOWER_FC_CONFIDENCE_CAP` | `0.90` | Plafond de la confiance avant calibration |
| `TOWER_FC_CONFIDENCE_HIGH` | `0.80` | Seuil de la bande haute |
| `TOWER_FC_CONFIDENCE_MEDIUM` | `0.55` | Seuil de la bande moyenne |
| `TOWER_FC_ESCALATION_THRESHOLD` | `0.60` | Confiance provisoire sous laquelle une enquête passe en profondeur renforcée |
| `TOWER_FC_LOADED_TERMS_FILE` | vide | Lexique chargé (JSON, par langue) ; vide : `core/factcheck/loaded_terms.json` |
| `TOWER_FC_REFERENCE_LANGS` | `fr` | Langues de référence toujours rédigées en plus de la langue du post (l'anglais est ajouté pour un post en anglais) |
| `TOWER_FC_REVIEW_LOCALE_FALLBACK` | `fr` | Langue de relecture par défaut |

### Fact-check V1 (lot 4)

Voir [fact-check.md](fact-check.md#réglages-du-lot-4). Les réglages par niveau marqués
« profil » ne servent qu'au **profil par défaut** (version 0) : dès qu'un profil est
activé en base (`processing_profiles`), ce sont ses valeurs qui comptent.

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_FC_EMBED_BATCH_SIZE` | `2000` | Contenus par job `factcheck.embed_batch` (100 à 2 000 ; requêtes de 256 textes) |
| `TOWER_FC_EMBED_DEBOUNCE_SECONDS` | `30` | Délai avant le lot : les contenus d'une même minute partagent un lot |
| `TOWER_FC_EMBEDDING_RETENTION_DAYS` | `14` | Conservation des vecteurs de posts (partitions hebdomadaires) |
| `TOWER_FC_E1_SAMPLE_RATE` | `0.02` | Profil : part des contenus écartés gardés au hasard (faux négatifs) |
| `TOWER_FC_E1_THRESHOLDS` | `{"N1": 0.15, "N2": 0.15, "N3": 0.05, "N4": 0.0}` | Profil : seuils du classifieur E1 par niveau |
| `TOWER_FC_MATCH_CANDIDATES` | `5` | Groupes les plus proches comparés par E3 |
| `TOWER_FC_MATCH_SAME_THRESHOLD` | `0.92` | Profil : similarité au-delà de laquelle une paire de même langue à signature identique est rattachée sans arbitre (borne ≥ 0,85) |
| `TOWER_FC_MATCH_GREY_THRESHOLD` | `0.80` | Profil : bas de la zone grise (arbitre) ; en dessous, paire différente |
| `TOWER_FC_CURRENT_PERIOD_DAYS` | `31` | Sans fiche, deux affirmations « actuellement » partagent une période si leurs posts sont à moins de N jours |
| `TOWER_FC_BAND_TAU_RATIO` | `0.05` | Tolérance des bandes : τ = max(plancher, ratio × référence) |
| `TOWER_FC_BAND_FLOOR_RATE_POINTS` | `0.2` | Plancher de τ pour un taux (en points) |
| `TOWER_FC_BAND_FLOOR_DEFAULT` | `0` | Plancher de τ pour les autres unités |
| `TOWER_FC_VERDICT_TTL_DAYS` | vide | Objet JSON qui remplace la validité d'un verdict par type d'affirmation, en jours (défauts dans [fact-check.md](fact-check.md#péremption-et-revalidation)) |
| `TOWER_FC_LEVEL_BUDGETS_USD` | `{"N0": 1, "N1": 5, "N2": 10, "N3": 20, "N4": 15}` | Profil : plafonds mensuels des portées `level:N0..N4` (créées par `tower llm seed`) |
| `TOWER_FC_INSEE_INDICATORS` | vide | Liste JSON des indicateurs INSEE suivis, versés automatiquement en fiches à valider |
| `TOWER_FC_EXTERNAL_FACTCHECK_LOOKUP` | `true` | E3 cherche les fact-checks existants (Google Fact Check Tools) pour un nouveau groupe |

### Fact-check V2 (lot 5)

Voir [fact-check.md](fact-check.md#lot-5--v2--flux-de-masse-extraction-en-micro-lots).

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_FC_MASS_FLOW` | `true` | Flux de masse N1 : extraction en micro-lots (E2) et groupes dormants confiés à l'ordonnanceur. `false` : le composeur ne fait rien |
| `TOWER_FC_BATCH_SIZE` | `10` | Posts par micro-lot (1 à 12) |
| `TOWER_FC_BATCH_MAX_TOKENS` | `2500` | Taille maximale estimée d'un lot (un post plus long part seul) |
| `TOWER_FC_BATCH_MAX_WAIT_S` | `21600` | Attente maximale du plus ancien post avant l'envoi d'un lot incomplet |
| `TOWER_FC_BATCH_DISSIMILARITY` | `0.6` | Cosinus au-delà duquel deux posts ne partagent pas un lot |
| `TOWER_FC_CANARY_RATE` | `0.01` | Part des lots qui reçoivent un post canari (détection de contamination) |
| `TOWER_FC_SOLO_AUDIT_RATE` | `0.02` | Probabilité, par position, de rejouer un post seul pour audit |

### Sources de connaissance (Atlas)

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_GOOGLE_API_KEY` | — | Clé Google Fact Check Tools (`claims:search`) ; absente : source sautée |
| `TOWER_BRAVE_API_KEY` | — | Jeton Brave Search API ; absent : pas de recherche web |
| `TOWER_PISTE_CLIENT_ID` / `TOWER_PISTE_CLIENT_SECRET` | — | Légifrance via PISTE (OAuth2, identifiants client) ; absents : source sautée |
| `TOWER_PISTE_SANDBOX` | `false` | Utiliser les points d'accès bac à sable de PISTE |
| `TOWER_INSEE_API_KEY` | — | **Inutilisée** : l'adresse publique `bdm.insee.fr` ne demande ni compte ni clé. Ne pas s'inscrire sur le portail des API de l'INSEE |
| `TOWER_INSEE_SERIES` | vide | Objet JSON `{"mot-clé": "idbank"}` des séries BDM consultées. Une affirmation qui contient tous les mots d'un mot-clé (casse et accents ignorés) reçoit les dernières valeurs de la série, deux séries au plus, la plus précise d'abord. Vide : liste fournie (`core/adapters/knowledge/insee_series.json`, environ 200 mots-clés, 127 séries vérifiées) ; `{}` : source coupée |
| `TOWER_ATLAS_WIKIPEDIA_CONCURRENCY` | `3` | Requêtes Wikimedia simultanées par processus (limite Wikimedia : 3) |
| `TOWER_ATLAS_CACHE_TTL_S` | `604800` | Fraîcheur par défaut de `source_cache` (7 jours ; résultats de recherche : 1 jour) |
| `TOWER_ATLAS_HTTP_TIMEOUT_S` | `10` | Délai des appels aux sources |
| `TOWER_ATLAS_LEGI_BASE_URL` | `https://echanges.dila.gouv.fr/OPENDATA/LEGI/` | Répertoire open data de la DILA (dump global + différences quotidiennes) |
| `TOWER_ATLAS_LEGI_TEXTS` | vide | Identifiants LEGI miroités, séparés par des virgules ; vide = les 9 textes prioritaires (pénal, procédure pénale, civil, travail, CESEDA, électoral, santé publique, sécurité intérieure, Constitution) |
| `TOWER_ATLAS_LEGI_MAX_ARCHIVE_MB` | `2000` | Téléchargement refusé au-delà (le dump global fait environ 1,3 Go) |
| `TOWER_ATLAS_NEWS_POLL_S` | `900` | Période de relève des flux d'actualité (un job par créneau de 15 min) |
| `TOWER_ATLAS_NEWS_RETENTION_DAYS` | `90` | Rétention de `news_index` |
| `TOWER_ATLAS_NEWS_MAX_ITEMS` | `50` | Entrées lues par flux et par relève |
| `TOWER_ATLAS_NEWS_CONCURRENCY` | `4` | Flux lus en parallèle |
| `TOWER_ATLAS_STAT_INDICATORS` | vide | Liste JSON des indicateurs internationaux (Eurostat, Banque mondiale, OCDE, FMI) : sélecteur de l'Atlas et fiches de référence quotidiennes (format ci-dessous) |
| `TOWER_ATLAS_ON_DEMAND_LEGAL` | `eurlex,fedlex,canada_laws,boe` | Adaptateurs juridiques gratuits à la demande activés |
| `TOWER_ATLAS_GDELT_ENABLED` | `true` | GDELT DOC 2.0 (gratuit, sans clé, une requête toutes les 5 s au plus) |

Format de `TOWER_ATLAS_STAT_INDICATORS` (une entrée par indicateur suivi) :

```json
[{"indicator": "eu.unemployment_rate", "label": "Taux de chômage (Eurostat, 15-74 ans)",
  "source": "eurostat", "series": "une_rt_a",
  "filters": {"unit": "PC_ACT", "sex": "T", "age": "Y15-74"}, "unit": "%",
  "territories": ["FR", "DE", "EU"], "aliases": ["chômage", "unemployment"],
  "period": "year", "source_name": "Eurostat"}]
```

`source` vaut `eurostat`, `worldbank` (série = code d'indicateur), `oecd` (série =
`flux|clé`, `{geo3}` remplacé par le code ISO3) ou `imf` (série = indicateur DataMapper).
Une entrée invalide est ignorée (journalisée une fois).

## Budgets

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_BUDGET_RESERVATION_TTL_S` | `1800` | Une réservation de budget (ou d'allocation gratuite) non réglée après ce délai est libérée par la maintenance (voir [llm.md](llm.md#budgets)) |

## Radar (service hangar `radar`)

Voir [radar.md](radar.md). Le jeton est un secret (`SecretStr`), jamais journalisé.

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_X_BEARER_TOKEN` | vide | Jeton d'application (bearer) de l'API X ; absent : `TWR-RAD-007` |
| `TOWER_X_API_BASE` | `https://api.x.com` | URL de l'API X (faux serveur local pour les essais) |
| `TOWER_X_PRICE_POST_READ_USD` | `0.005` | Prix d'une lecture de post |
| `TOWER_X_PRICE_USER_READ_USD` | `0.010` | Prix d'une lecture d'utilisateur |
| `TOWER_X_MONTHLY_CAP_USD` | `20` | Plafond initial de la portée `provider:x` (créé par `tower llm seed` ou par le radar s'il manque), modifiable ensuite par `tower llm budget provider:x <usd>` |
| `TOWER_RADAR_MAX_RESULTS` | `20` | Posts demandés par page (bornes X : 5 à 100) |
| `TOWER_RADAR_MAX_PAGES` | `3` | Pages lues au plus par lecture d'un compte |
| `TOWER_RADAR_EXCLUDE` | `retweets` | Paramètre `exclude` : `retweets`, `replies`, les deux ou vide |
| `TOWER_RADAR_INTERVAL_HIGH_S` | `120` | Intervalle de base, priorité ≥ 50 |
| `TOWER_RADAR_INTERVAL_NORMAL_S` | `600` | Intervalle de base, priorité 0 à 49 |
| `TOWER_RADAR_INTERVAL_LOW_S` | `1800` | Intervalle de base, priorité < 0 |
| `TOWER_RADAR_INTERVAL_MIN_S` | `60` | Intervalle minimal |
| `TOWER_RADAR_INTERVAL_MAX_S` | `21600` | Intervalle maximal (6 h) |
| `TOWER_RADAR_EXPECTED_POSTS_PER_POLL` | `2` | Posts renvoyés en moyenne par lecture (une lecture vide ne coûte rien) : sert au plafond quotidien de lectures |
| `TOWER_RADAR_SCHEDULE_BATCH` | `100` | Lectures enfilées au plus par passage de la planification |

## Badges (service hangar `badges`, lookup de gate)

Voir [badges.md](badges.md). Les vérifications X (hangar) et la conversion d'un pseudo X
en ID (gate : mettre aussi `TOWER_X_BEARER_TOKEN` sur le service gate) réutilisent `TOWER_X_BEARER_TOKEN`,
`TOWER_X_API_BASE`, `TOWER_X_PRICE_USER_READ_USD` et le budget `provider:x`.

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_BADGES_WIKIDATA_SCOPES` | `Q142,Q31,Q39,Q16,Q32,Q235,intl` | Portées de l'import Wikidata : QID de pays (France, Belgique, Suisse, Canada, Luxembourg, Monaco ; nationalité P27 pour les personnes, pays P17 pour les organisations) et `intl` (organisations internationales). Vide : pas d'import automatique |
| `TOWER_BADGES_WIKIDATA_INTERVAL_S` | `604800` | Délai entre deux imports d'une portée (hebdomadaire) ; ≥ 3600 |
| `TOWER_BADGES_WIKIDATA_STALE_DAYS` | `30` | Un badge Wikidata absent des imports depuis ce délai est retiré (si l'import tourne) ; ≥ 7 |
| `TOWER_BADGES_WIKIDATA_ENDPOINT` | `https://query.wikidata.org/sparql` | Point SPARQL (faux serveur pour les essais) |
| `TOWER_BADGES_X_DAILY_CHECKS` | `500` | Comptes X vérifiés par jour UTC au plus (`verified_type`) ; `0` désactive |
| `TOWER_BADGES_X_RECHECK_DAYS` | `30` | Délai avant de revérifier un compte sur X (indices et badges `x_government`) |
| `TOWER_BADGES_LOOKUP_MAX_AGE_S` | `300` | `Cache-Control: max-age` du lookup public |
| `TOWER_PUBLIC_GATE_URL` | — | Origine publique https de gate, sans `/` final (ex. `https://tower.example.org`) : base du `logo_url` des icônes stockées par Tower. Sans elle, `tower badges seed` ne récupère aucune icône |

## intercom (bot Discord)

Voir [intercom.md](intercom.md). Le token Discord et le token de gate sont des secrets.

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_DISCORD_TOKEN` | vide | Token du bot Discord (obligatoire hors `--dry-run`) |
| `TOWER_DISCORD_GUILD_ID` | vide | Serveur où synchroniser les commandes (immédiat) ; vide : synchronisation globale |
| `TOWER_DISCORD_CHANNEL_INCIDENTS` | vide | Salon des incidents (`incident.opened`, `incident.reopened`) |
| `TOWER_DISCORD_CHANNEL_BUDGET` | vide | Salon du budget (`budget.threshold_reached`) |
| `TOWER_DISCORD_FORUM_CASES` | vide | Forum des cases : un post par case (voir [intercom.md](intercom.md#forum-des-cases)). Prioritaire sur le salon texte |
| `TOWER_DISCORD_CHANNEL_CASES` | vide | Repli sans forum : cartes des cases et brouillons dans un salon texte. L'ancien nom `TOWER_DISCORD_CHANNEL_DOSSIERS` reste lu (transition) |
| `TOWER_DISCORD_CHANNEL_ADMIN` | vide | Salon d'administration (`watchlist.changed`, `extension_filters.published`) |
| `TOWER_DISCORD_SECURITY_CHANNEL_ID` | vide | Salon d'alertes de sécurité des propriétaires (`ALERT_TOPICS`, IP incluse) ; vide = alertes désactivées |
| `TOWER_DISCORD_LOCALE` | `en` | **Dépréciée, ignorée** : les messages publics sont toujours en anglais (lecteurs inconnus) ; les réponses suivent la langue Discord de la personne. À retirer de Railway |
| `TOWER_GATE_URL` | `http://localhost:8000` | URL de gate (réseau privé Railway en production) |
| `TOWER_GATE_TOKEN` | vide | Token de service du bot |
| `TOWER_INTERCOM_CURSOR_NAME` | `intercom` | Nom du curseur SSE stocké côté gate |

## Connexion, session sécurisée, OAuth

Règles : [auth.md](auth.md#connexion). Les secrets restent dans les variables Railway.

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_PUBLIC_URL` | vide | URL publique de gate (`https://api…`) : retours des fournisseurs, émetteur et audience OAuth (`…/mcp` pour le serveur MCP) |
| `TOWER_WEB_URL` | vide | URL du site : redirections après connexion, origine de confiance (avec `TOWER_CORS_ORIGINS`) |
| `TOWER_AUTH_COOKIE_DOMAIN` | vide | Domaine des cookies (`.seat12a.fr` si site et API sont sur deux sous-domaines) |
| `TOWER_AUTH_COOKIE_SECURE` | `true` | Attribut `Secure` des cookies (`false` seulement en local sans HTTPS) |
| `TOWER_AUTH_SESSION_DAYS` | `30` | Durée d'une session normale (1 à 365) |
| `TOWER_AUTH_RECENT_LOGIN_SECONDS` | `600` | « Connexion récente » exigée pour lier ou retirer une méthode, ou enregistrer la première clé |
| `TOWER_AUTH_SECURE_PRESENCE_SECONDS` | `120` | Session sécurisée : délai maximal sans signal de présence (30 à 600) |
| `TOWER_AUTH_SECURE_IDLE_SECONDS` | `900` | Session sécurisée : inactivité maximale |
| `TOWER_AUTH_SECURE_MAX_SECONDS` | `3600` | Session sécurisée : durée maximale (300 à 43 200) |
| `TOWER_AUTH_ENCRYPTION_KEY` | vide | **Secret** : 32 octets en base64 (`openssl rand -base64 32`), chiffrement des secrets TOTP et clé des empreintes d'IP ; obligatoire pour TOTP |
| `TOWER_AUTH_SIGNUPS_PER_IP_PER_DAY` | `5` | Créations de compte par IP et par jour |
| `TOWER_AUTH_FACTOR_FAILURES_PER_DAY` | `10` | Échecs de second facteur par compte et par jour avant blocage (`TWR-AUTH-019`) |
| `TOWER_WEBAUTHN_RP_ID` | vide | Domaine WebAuthn (`seat12a.fr`) ; vide : clés désactivées |
| `TOWER_WEBAUTHN_RP_NAME` | `Seat 12A` | Nom affiché par le navigateur |
| `TOWER_WEBAUTHN_ORIGINS` | vide | Origines admises pour les clés (virgules) ; vide : origines de confiance (`TOWER_WEB_URL`, `TOWER_CORS_ORIGINS`) |
| `TOWER_AUTH_{X,DISCORD,GOOGLE,GITHUB}_CLIENT_ID` / `_CLIENT_SECRET` | vide | Application OAuth de chaque fournisseur (secret : **secret**) ; vide : fournisseur désactivé |
| `TOWER_AUTH_APPLE_CLIENT_ID`, `_TEAM_ID`, `_KEY_ID`, `_PRIVATE_KEY` | vide | Connexion Apple (Services ID, équipe, clé ES256 en PEM : **secret**) |
| `TOWER_SMTP_URL` | vide | **Secret** : `smtps://user:pass@hôte:465` (ou `smtp://` avec STARTTLS) ; vide : connexion par e-mail désactivée |
| `TOWER_SMTP_FROM` | vide | Expéditeur des liens de connexion |
| `TOWER_OAUTH_ACCESS_TTL` | `3600` | Durée d'un jeton d'accès OAuth (s) |
| `TOWER_OAUTH_REFRESH_DAYS` | `30` | Durée d'un jeton de rafraîchissement |

## Serveur MCP (gate, [mcp.md](mcp.md))

| Variable | Défaut | Rôle |
|---|---|---|
| `TOWER_MCP_ENABLED` | `false` | Monte `POST /mcp` dans gate ; sinon le code du MCP n'est pas chargé. Exige `TOWER_PUBLIC_URL` (audience `…/mcp`) |
| `TOWER_MCP_ALLOWED_ORIGINS` | vide | Origines de navigateur admises en plus de celles du site (virgules) ; une requête sans en-tête `Origin` est toujours admise |
| `TOWER_MCP_CITATION_CACHE_S` | `86400` | Durée de réutilisation d'une page lue par `check_citation` (s, 60 à 30 jours) |

## Exécution à distance (réplica `ops` seulement)

Voir [ops.md](ops.md).

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_OPS_SIGNING_KEY` | vide | **Secret**, sur le seul réplica `ops` : authentifie les clés de confiance ; vide : exécuteur désactivé (`TWR-OPS-006`) |
| `TOWER_OPS_DATABASE_URL` | vide | **Secret** : utilisateur PostgreSQL privilégié des commandes SQL ; vide : base principale |
| `TOWER_OPS_COMMAND_TTL` | `60` | Validité d'une commande ou d'une étape (15 à 600 s) |
| `TOWER_OPS_TIMEOUT` | `30` | Délai d'exécution d'une commande (s) |

## Rétention et erreurs

| Variable | Défaut | Description |
|---|---|---|
| `TOWER_JOB_RETENTION_DAYS` | `7` | Purge des jobs terminés |
| `TOWER_EVENT_RETENTION_DAYS` | `30` | Purge de l'outbox |
| `TOWER_ERROR_RETENTION_DAYS` | `90` | Purge des erreurs **résolues** |
| `TOWER_AUDIT_RETENTION_MONTHS` | `24` | Durée de conservation du journal des actions (`audit_log`) : les partitions mensuelles plus anciennes sont supprimées en entier (3 à 120) |
| `TOWER_ERROR_FLUSH_INTERVAL` | `5` | Vidage du tampon d'erreurs en base (s) |

## Lues telles quelles (Railway)

`RAILWAY_REPLICA_ID` (ajouté aux logs, sert d'identifiant de worker),
`RAILWAY_DEPLOYMENT_ID`.
