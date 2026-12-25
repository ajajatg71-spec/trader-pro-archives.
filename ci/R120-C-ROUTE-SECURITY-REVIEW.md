# R120-C — Route authentication boundary review

Date: 2026-11-30
Branch: ci/r120-saas-readiness
Reviewed source: reconstructed source package emitted by successful R120 run #114
Inventory: 67 route candidates, 15 router mounts, 285 source files, 0 parse errors.

## Scope and method

This is a first-pass manual classification of the 67 statically discovered FastAPI route candidates. It is not a penetration test and does not certify every route handler, injected service, reverse-proxy rule, or deployment host. The inventory labels are intentionally retained as MANUAL_REVIEW_REQUIRED.

## Route classes observed

| Route class | Routes | Observed boundary | Decision |
|---|---:|---|---|
| Customer data API v1 | 7 | Persisted customer session dependency, server-derived owner/account context, transaction-local RLS context, separate least-privilege PostgreSQL pool; account resolver narrows to Alpaca Paper | Suitable for isolated preproduction only; feature flag remains off by default |
| Customer authentication | 5 | Dedicated customer login/session endpoints; exact HTTPS Origin, secure cookies, CSRF, persistent throttling and session revocation | Keep separate from legacy app login; validate reverse proxy and cookie scope before public exposure |
| Operator safety | 2 | Separate Basic credential + TOTP, persistent atomic throttling and replay counter; unavailable if PostgreSQL/operator secrets are absent | Operator-only; never expose through customer-facing host |
| Legacy authenticated API/UI | 42 | Shared installation APP_PASSWORD signed cookie; HTTPS required; non-GET requests require x-trader anti-CSRF header | Not a tenant identity boundary; do not treat as customer SaaS API |
| Public/static/entry pages | 11 | Includes health, login entry, Portfolio Lab public demo pages and static PWA assets | Confirm each endpoint exposes no account/customer data; expected public surface only |

Counts are a coarse route classification from the discovered paths and source wiring; they do not imply all endpoints in a class have identical response sensitivity.

## Positive controls confirmed in source

- Legacy application guard checks HTTPS, a signed session cookie, APP_PASSWORD availability and a request header for non-GET requests.
- Operator controls use an independent identity and TOTP replay protection, not the ordinary application password.
- Customer API routes use a separate authenticated principal and data-session factory; the data pool is checked at startup for the exact non-owner runtime role, FORCE RLS, required policies and denied table/column grants.
- Customer-facing account resolution explicitly requires broker=alpaca and environment=paper.
- The customer API route allowlist is covered by the R120 HTTP smoke test; the seven allowed path/method pairs contain no order placement, cancellation or operator transition route.
- Public Portfolio Lab routes are distinct from the authenticated trading dashboard routes.

## Required deployment constraints / findings

1. **Do not expose the legacy installation API as the customer tenant API.** Its APP_PASSWORD cookie authenticates an installation-wide user, not a per-customer principal. Keep legacy routes on an operator-only host/network or add an explicit deployment mode that does not mount them on the customer host.
2. Keep the operator router off the customer-facing host. The code has a separate operator identity, but network exposure should also be restricted at the deployment boundary.
3. Keep TRADER_CUSTOMER_API_ENABLED false until the customer host, trusted proxy CIDRs, cookie domain/path, HTTPS termination, origin policy, CORS and rate-limit persistence are reviewed in a real isolated deployment.
4. The 317 external sink candidates, 23 SQLAlchemy model candidates and 67 route candidates still require a deeper file-by-file review. Static candidate counts are not vulnerability counts.
5. The standalone two-tenant HTTP probe now passes in R120 run #121: each synthetic user sees its own account and private research family, while foreign account and order identifiers return 404. The B2-F integration contract additionally exercises scoped orders, positions and equity history, RLS pool reuse, private research and CSRF. This validates the customer API allowlist, not every one of the 67 application routes or all 317 external-sink candidates.

## Release gate

R120 run #121 is green: full Alembic chain to `6f120b3a2026`, the runtime and deployment preflights, the two-tenant HTTP probe and 114 targeted tests passed (one non-blocking Starlette/httpx deprecation warning). The source inventory still marks 67 route candidates, 23 model candidates and 317 external-sink candidates for manual review; zero AST parse errors is not a security certification. The two-tenant proof applies to the dedicated customer API scope, not to the legacy shared-password surface.

This review does **not** authorize production deployment, public signup, customer API activation, Neon changes, or any broker order. Remaining gates are account lifecycle (verification/recovery/export/deletion), deployed observability and secret rotation, a real hosted reverse-proxy/cookie/origin test, independent review of routes/models/sinks, privacy/legal review and rollback approval. Keep the feature flag off by default.


## R120 #160 — actualisation de l'inventaire et revue ciblée du code

Date : 30 novembre 2026  
Source : artefact PG16 reconstruit par [R120 #160](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46531914394). Les comptes historiques ci-dessus (67 routes, 15 montages, 23 modèles candidats et 317 sorties candidates) décrivent le périmètre du run #121 ; ils ne décrivent plus le paquet R120 courant.

### Inventaire courant

- **73 routes candidates**, 17 montages de routeur ;
- **26 candidats de modèles SQLAlchemy** (classes candidates, dont la classe déclarative de base ; ce chiffre ne signifie pas 26 tables persistantes supplémentaires) ;
- **423 points de sortie externes candidats** ;
- zéro erreur de parsing AST.
  
La classification de premier niveau, d'après les fichiers, décorateurs et chemins statiques, est :

| Périmètre | Routes | Frontière constatée dans le code |
|---|---:|---|
| API SaaS client v1 | 7 | 6 GET de comptes/ordres/positions/historique/recherche et 1 POST de pré-enregistrement de recherche |
| Authentification client | 5 | Connexion, session courante, CSRF, logout et révocation globale |
| Cycle de vie client | 5 | Inscription, vérification email, demande de récupération et changement de mot de passe |
| Opérateur | 2 | Lecture et transition de l'état de sécurité système |
| Public, health et assets | 11 | Health/readiness, page de connexion, Portfolio Lab public et assets PWA |
| API historique / recherche / dashboard | 43 | Endpoints de l'installation existante, à ne pas considérer comme API SaaS tenant |

Ces groupes totalisent les 73 entrées inventoriées ; ils constituent une classification de triage, pas une validation route par route.

### Contrôles vérifiés dans la source reconstruite

**API SaaS client v1 — 7 routes**

- Les routes sont sous `/api/customer/v1` et le routeur n'est monté qu'après opt-in `TRADER_CUSTOMER_API_ENABLED` et validation de la configuration de données client.
- La dépendance récupère une session persistée ; les sessions d'authentification utilisent la fabrique de contrôle distincte de la fabrique de données.
- La limite persistante est double : bucket réseau et bucket par utilisateur ; l'indisponibilité du limiteur bloque l'accès.
- La résolution de compte impose le propriétaire, l'état actif, `broker=alpaca` et `environment=paper` avant d'installer le contexte RLS transactionnel.
- Les réponses ordres/positions/historique utilisent des colonnes et payloads allowlistés ; les identifiants fournisseur et payloads broker opaques ne sont pas sérialisés.
- Les seuls endpoints de mutation de cette API concernent le pré-enregistrement de recherche, protégé par CSRF lié à la session ; aucun endpoint de placement, approbation, annulation ou modification d'ordre n'est exposé par cet allowlist.

**Authentification et cycle de vie client**

- L'authentification client utilise des sessions persistées, cookies Secure/HttpOnly/SameSite strict et chemins de cookies distincts ; les requêtes mutantes exigent l'origine HTTPS canonique et un jeton CSRF lié à la session.
- La connexion utilise des quotas persistants IP, compte et paire IP/compte ; les échecs de connexion ne doivent pas distinguer l'existence d'un compte.
- Les routes lifecycle ne sont montées qu'avec `TRADER_CUSTOMER_LIFECYCLE_ENABLED`, une origine canonique HTTPS, des keyrings HMAC/AES-GCM valides, une limitation persistante et un drapeau explicite de livraison email.
- Les demandes d'inscription et de récupération utilisent une réponse générique ; les jetons d'action sont à usage unique et l'outbox stocke un payload chiffré.
- **Corrigé dans le lot R162 :** les réponses de vérification email et de finalisation de récupération renvoient maintenant uniquement `{ok:true}` ; l'UUID interne n'est plus exposé au client. Les 8 tests D3-D5 sont verts sur PostgreSQL 16 et 18 dans [R120 #162](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46533645699).
- Aucun fournisseur email réel n'est raccordé par cette validation et ces routes restent désactivées par défaut.

**Surface historique et publique**

- Les routes historiques partagent une identité d'installation fondée sur `APP_PASSWORD` ; elle n'est pas une identité utilisateur/tenant et ne doit pas servir de barrière SaaS.
- Ne pas exposer les 43 routes historiques sur le même hôte public que l'API SaaS sans séparation réseau ou mode de déploiement qui ne les monte pas.
- Les deux probes publiques `/health` et `/ready` renvoient seulement un âge de heartbeat/état binaire ; elles ne renvoient pas de détails de base de données.
- Les deux routes opérateur restent un périmètre distinct ; elles ne doivent pas être accessibles depuis le réseau client.

### Résultat de validation et limites

Le run #160 teste l'isolation tenant du périmètre customer API, le rôle PostgreSQL restreint, FORCE RLS et le refus de lecture des tables de contrôle. Les tests de contrat frontend ne remplacent pas une revue des réponses et autorisations de chacune des 73 routes.

Les **423 sorties externes candidates** incluent des usages hétérogènes (appels broker, opérations fichiers, traitements DB et autres appels). Elles ne sont pas 423 vulnérabilités ; chacune doit être classée par flux, entrée, trust boundary, donnée et contrôle. Les 26 classes de modèle candidates nécessitent de même une revue des relations, ownership et chemins de lecture/écriture.

Le scan AST n'est ni une analyse taint complète ni un test d'intrusion. Les 73 routes, les 26 candidats de modèles et les 423 sorties restent `MANUAL_REVIEW_REQUIRED`.

### Portes de sortie impératives

1. Vérifier que le déploiement client n'expose pas les routes historiques partagées ni les routes opérateur ; séparer les hôtes ou réduire les routes montées.
2. Tester sur reverse proxy réel le TLS, `X-Forwarded-Proto`, CIDR de confiance, cookies, origine, CORS et CSRF.
3. Vérifier chaque route historique et chaque réponse publique pour l'authentification, les données retournées, les erreurs, les limites et l'accès indirect.
4. Classer les 423 sorties par sensibilité et source d'entrée ; vérifier secrets/logs, SSRF, fichiers, commandes, broker et effets persistants.
5. Compléter la revue des modèles d'identité, trading, audit, research et contrôle avec des tests tenant négatifs.
6. Maintenir le contrat de réponse lifecycle minimal `{ok:true}` et faire valider le flux complet par la revue sécurité/confidentialité avant activation.

Cette actualisation **ne lève pas** le blocage de revue manuelle et n'autorise ni ouverture SaaS, ni migration Neon, ni action de trading.


## R162 — minimisation des réponses lifecycle

Le contrôle de revue sur les réponses de succès D3 a été corrigé : les routes `POST /api/customer-lifecycle/email/verify` et `POST /api/customer-lifecycle/password-recovery/complete` renvoient désormais uniquement `{"ok":true}`. L'UUID interne consommé par le service de jetons n'est plus renvoyé au navigateur ; la consommation du jeton, l'activation du compte et la rotation de credential version restent inchangées.

Preuves :
- [R120 #162](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46533645699) : PostgreSQL 16 et 18 SUCCESS ; **8 tests lifecycle D3-D5** réussis dans chaque job.
- Suite R120 intégrée : 154 tests réussis par version, 1 avertissement non bloquant.
- Sauvegarde/restauration complète du schéma toujours verte sur PG16 et PG18.

Cette correction réduit l'exposition d'identifiants internes, mais ne remplace pas l'audit manuel restant, la revue du reverse proxy/TLS réel, ni les approbations avant ouverture SaaS.


## R164 — mise à jour des preuves de worker et lifecycle

- [R120 #164](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46534185764) est vert sur PostgreSQL 16 et 18.
- Les réponses lifecycle sans UUID interne restent testées ; la suite D3-D5 fait partie de la suite globale.
- Le worker email pulse désormais le heartbeat toutes les 30 secondes pendant un appel fournisseur bloquant. Les 8 tests E3 sont verts par version ; la suite R120 globale est à 155 tests réussis par version.
- Le heartbeat ne remplace pas un superviseur de processus, un identifiant d'instance orchestré, des métriques persistantes, un dashboard ou des alertes.
- Le finding UUID lifecycle reste fermé. Les autres portes de revue des 73 routes, 26 candidats de modèles et 423 sorties externes restent ouvertes et exigent une revue manuelle.


## Mise à jour R167 — vérification de la frontière hôte client (1 décembre 2026)

Le run précédent #275 a correctement échoué : le test AST ajouté vérifiait le montage réel dans `app.py` et démontrait que le routeur d'authentification client restait monté sous la seule condition `DB_SESSION_FACTORY is not None`. Le patch initial ne modifiait pas la condition malgré une application partielle réussie. La correction a été isolée dans `r120-customer-host-mount-fix.patch`, avec des tests dédiés, puis validée par [R120 #279](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46551422417) : **SUCCESS PG16 et PG18**.

Contrôles désormais validés dans le code reconstruit :

- Le routeur `customer-auth` est monté uniquement lorsque la factory PostgreSQL existe **et** que `TRADER_CUSTOMER_HOST_MODE=isolated`.
- Si `TRADER_CUSTOMER_LIFECYCLE_ENABLED=true` sur un hôte partagé, l'application échoue au démarrage avec une erreur explicite ; les routes lifecycle ne peuvent pas être montées sur l'hôte partagé.
- La middleware d'hôte isolé conserve sa liste blanche de chemins client, health et assets ; les routes legacy, opérateur, trading et dashboard restent refusées sur l'hôte client.
- Le service Compose client reste séparé, avec `BROKER=sim`, son profil dédié et des drapeaux client/lifecycle/email désactivés par défaut.
- Le lot de tests hôte/prévol est à **31 réussis par version PostgreSQL** ; le smoke test runtime client et le test HTTP à deux tenants réussissent également dans chaque matrice.

L'inventaire R279 remplace les anciennes valeurs de cet audit : **73 routes candidates, 27 modèles SQLAlchemy candidats, 426 points de sortie externes candidats, 17 montages de routeur, 314 fichiers Python analysés et zéro erreur de parsing AST**. Les 17 montages incluent deux appels de scripts de smoke/isolation ; les préfixes des routes doivent encore être revus dans le contexte de leur montage effectif.

**Statut de sécurité : finding de montage client sur hôte partagé fermé au niveau du code et des tests. La revue manuelle générale reste ouverte.** Le scan AST n'est ni une analyse taint complète ni un test d'intrusion. Les 73 routes, 27 modèles et 426 sorties restent `MANUAL_REVIEW_REQUIRED` tant que les autorisations, les données retournées, les chemins d'accès indirects et les frontières réseau ne sont pas examinés individuellement.

Restent obligatoires avant toute ouverture SaaS : essai du reverse proxy réel (TLS, `X-Forwarded-Proto`, CIDR de confiance, cookies, Origin, CORS et CSRF), tests d'abus/charge/rollback, classification des sorties externes, revue des modèles et validation sécurité/confidentialité. Aucun déploiement, aucune migration Neon et aucune action de trading ne sont autorisés par ce résultat CI.


## R169 — revue manuelle ciblée du worker email (1 décembre 2026)

### Finding : délai d'appel fournisseur non borné par le contrat

Dans la source R280, `process_customer_email_batch()` appelait `provider.send()` sans paramètre de timeout. Le bail outbox par défaut est de 120 secondes. Le pulse E3 rafraîchit le heartbeat du processus, mais ne renouvelle pas le bail du message. Un adaptateur fournisseur bloquant pouvait donc dépasser le bail ; un second worker pouvait reprendre le message. L'idempotency key était fournie, mais l'entrypoint ne vérifiait pas que l'adaptateur déclarait cette capacité.

### Correction de code proposée et tests locaux

- `CustomerEmailProvider` exige maintenant une déclaration `supports_idempotency=True` et un paramètre `timeout_seconds` explicite.
- L'entrypoint refuse les adaptateurs asynchrones, sans idempotence déclarée ou sans paramètre de timeout.
- Le worker transmet un timeout de 60 secondes par défaut et valide qu'il reste inférieur au bail (120 secondes par défaut).
- Tests négatifs ajoutés pour les deux types d'adaptateur incompatibles et pour un timeout égal au bail.
- Sur l'artefact complet R280, compilation et **41 tests ciblés** entrypoint/D3-D5/E3/E5 réussis.

Commits de la correction : patch `6d030d9d080dfee26a0b2934bc5e70ad55501e07`, workflow `61df084c14cb066a8b28703c340c5614fe21e10a`. La CI PG16/PG18 de ce correctif n'est pas encore confirmée. L'attestation `supports_idempotency` et le paramètre de timeout ne prouvent pas à eux seuls le comportement réel du fournisseur : l'adaptateur concret devra démontrer qu'il applique réellement ces deux garanties. Ne pas activer le worker tant que cette revue fournisseur n'est pas faite.

### Portée

Ce finding concerne le worker email et la fiabilité des messages lifecycle ; il ne modifie pas les conclusions précédentes sur l'isolation tenant des routes. La revue manuelle globale des routes, modèles et sorties, ainsi que les tests hébergés proxy/TLS/CORS/CSRF, restent ouverts.


## Addendum R170 — première revue manuelle des routes et HTTPS login (1 décembre 2026)

### Portée vérifiée

- Relecture du point de composition FastAPI app.py et des routeurs routers/*.py reconstruits depuis l'artefact complet R280.
- Inventaire indépendant : **68 déclarations HTTP explicites** dans app.py et les routeurs (41 GET, 27 POST). Ce décompte est distinct des 73 candidats AST de l'inventaire R279, qui couvre un périmètre plus large.
- Les routes métier legacy (ordres, planification, stratégie, configuration, portefeuille, risque, historique, réconciliation, recherche et diagnostics DB) sont reliées au garde guard ou à une dépendance injectée équivalente. Les routes opérateur exigent HTTPS, Basic + mot de passe opérateur, TOTP, limitation persistante et anti-rejeu pour les mutations.
- Les routes client sont montées derrière des drapeaux opt-in ; l'authentification client utilise des sessions PostgreSQL persistées, cookies Secure/HttpOnly/SameSite=Strict, origine HTTPS canonique, limitation persistante, contexte RLS et sélecteurs de colonnes/DTO en liste blanche. La mutation de pré-enregistrement vérifie le CSRF lié à la session.
- Les routes lifecycle publiques vérifient HTTPS, origine exacte, Content-Type JSON et quotas persistants. /health et /ready ne révèlent que des états booléens ; les pages Portfolio Lab publiques servent des fichiers statiques fixes.

### Finding fermé : transport de la connexion legacy

La route POST /api/login vérifiait l'en-tête X-Trader et appliquait le throttling, mais ne vérifiait pas HTTPS avant de recevoir le mot de passe. Le cookie de session était Secure, mais cela ne protégeait pas le mot de passe envoyé sur une requête HTTP.

- Correction : routers/authentication.py appelle désormais security.is_https(request) en premier et rejette HTTP avec 400 avant le throttle ou la comparaison du mot de passe.
- Régression ajoutée : test_login_rejects_plaintext_http_before_rate_limit_or_password_check vérifie le rejet et l'absence de réservation du quota.
- Patch : ci/patches/r120-legacy-login-https.patch ; commit bed400806702d2db1d641009f7fc3ba917e98c34.
- Workflow : étape dédiée qui applique le patch et exécute tests/test_auth_router.py ; commit fbaf8d9ad92187938f5c89134daca6f943acbe03.
- Tests locaux : **9 tests auth** et **75 tests ciblés de sécurité/authentification/client/opérateur/frontend** réussis. Le workflow PG16/PG18 n'est pas encore confirmé par un run lisible.

### Risques et vérifications encore ouverts

1. Le reverse proxy/TLS réel n'a pas été testé. TRUSTED_PROXY_IPS doit contenir uniquement les pairs ingress immédiats ; le proxy doit écraser X-Forwarded-Proto. Le code ignore volontairement X-Forwarded-For pour l'identité de limitation, donc la configuration des quotas derrière proxy partagé doit être testée.
2. La CSP globale conserve unsafe-inline pour scripts/styles ; passer à des nonces ou hashes reste un durcissement à planifier avec le frontend.
3. L'absence actuelle de middleware CORS est restrictive par défaut ; toute future activation devra utiliser une allowlist d'origines exacte et être testée avec les cookies.
4. Le contrat email exige désormais une déclaration d'idempotence et un timeout, mais aucun adaptateur fournisseur réel n'est présent/configuré dans la source inspectée. Cette déclaration seule ne prouve pas l'application effective du timeout ou de la clé d'idempotence.
5. Cette passe est une revue de premier niveau des routes déclarées, pas une certification complète : tests d'abus multi-tenant, reverse proxy, charge, journaux, rotation de secrets, restauration hébergée et approbations indépendantes restent nécessaires.

### Garde-fous

Aucun changement sur main, aucune fusion PR, aucune migration Neon, aucun déploiement, aucun fournisseur email réel, aucune clé Alpaca et aucun ordre Paper/Live.


## Addendum R173 — endpoint de santé worker réservé à l'opérateur (1 décembre 2026)

- Ajout de GET /api/operator/workers, protégé par le même domaine opérateur que /api/operator/system-safety : HTTPS, Basic opérateur, TOTP, limitation persistante et contrôle anti-rejeu pour les mutations (la nouvelle route est en lecture seule et ne consomme pas le compteur TOTP).
- Le snapshot est PII-free : nombre de workers, statut, âge du heartbeat, drapeaux stale, compteurs du dernier lot et codes d'erreur allowlistés. Aucun email, contenu de message, secret ou exception brute n'est retourné.
- Sans lecteur configuré ou si PostgreSQL échoue, l'endpoint répond 503 générique.
- Patch ci/patches/r120-operator-worker-health.patch ; commit 77261291e0a480e6b25b9a61a66298c2ff7e17e6. Workflow mis à jour pour appliquer le patch et tester auth/opérateur : commit 96e3c9e910a194d351e4174a228851b1e0d76a09.
- L'inventaire de première passe passe à **69 routes HTTP explicites** après ajout de cette route (les 68 précédentes restent inchangées). Tests locaux combinés : **119 passed** ; compilation Python réussie. La CI PG16/18 reste à confirmer.
- L'endpoint est préparé dans le code ; il n'existe pas encore de déploiement, de dashboard graphique ni d'alerting hébergé. L'accès reste réservé à l'identité opérateur hors bande.


## Addendum R175 — isolement du endpoint opérateur sur le host client

- Le nouvel endpoint GET /api/operator/workers a été ajouté explicitement à la liste des routes interdites sur l'hôte client isolé. Le garde customer_host_path_allowed n'autorise que customer-auth, lifecycle, customer API, santé et ressources statiques ; le monitoring opérateur reste hors de ce périmètre.
- Régression : test_r120_customer_host_blocks_legacy_dashboard_trading_and_operator_surfaces couvre maintenant /api/operator/workers. Le patch opérateur a été étendu et le workflow exécute aussi test_r120_customer_host_boundary.py.
- Patch étendu : ci/patches/r120-operator-worker-health.patch, commit 25476958804b00b435f81ea2f424cf961afd580f. Workflow : commit a30b66f2ed7426f884541e788a1b05c34a8dd320.
- Rejeu local exact des quatre patches (timeout/idempotence, claims séquentiels, HTTPS login, monitoring opérateur) : **124 tests réussis** ; compilation Python réussie. Aucun run CI PG16/18 lisible à ce stade.


## Addendum R176 — métriques agrégées de l'outbox email

- GET /api/operator/workers retourne maintenant deux sections : heartbeats workers et métriques agrégées de l'outbox email. Les métriques sont uniquement des compteurs : pending, in_progress, sent, dead_letter, messages dus, leases expirés et âge du plus ancien pending.
- Aucun email, identifiant utilisateur, contenu chiffré, jeton, clé, exception brute ou réponse fournisseur n'est inclus.
- Nouveau helper get_customer_email_outbox_health et test d'absence de PII + détection de lease expiré. Patch ci/patches/r120-email-outbox-health.patch ; commit 00292802ec811282b251ce2ea552466cfa510f15. Workflow : commit c15826f401557b2aefaf74b76307603d449e8199.
- Rejeu local exact des patches : **125 tests ciblés réussis** ; compilation Python réussie. La CI PG16/18 post-R280 reste à récupérer.


## R186 — revue ciblée de GET /api/operator/workers (1 décembre 2026)

Le nouvel endpoint de supervision est un **GET en lecture seule** ajouté au routeur opérateur existant :

- Dépendance `require_operator` obligatoire : PostgreSQL disponible, secret opérateur de longueur minimale, HTTPS, quota persistant atomique, Basic username `operator`, comparaison constante du mot de passe, TOTP vérifié et en-tête anti-CSRF `X-Trader: 1`.
- Comme il s'agit d'un GET, il ne consomme pas le compteur TOTP monotone ; les mutations opérateur continuent de consommer ce compteur et de refuser le rejeu. Les lectures restent limitées par quota.
- Le lecteur n'est pas configuré : l'endpoint retourne 503 générique et échoue fermé. Une exception du service est elle aussi remplacée par une réponse générique 503.
- Les compteurs de l'outbox sont agrégés par statut et temps ; le service E2 ne sélectionne aucun utilisateur, identifiant de message, destinataire ou payload email. Les alertes ne contiennent que des codes fixes.
- Le panneau frontend est monté dans la vue Santé système, transmet les identifiants uniquement en HTTPS same-origin, utilise `cache: no-store`, efface le mot de passe et le TOTP après la requête et ne conserve rien dans localStorage/sessionStorage.
- Le chemin `/api/operator/workers` est explicitement refusé par la liste blanche de l'hôte client isolé ; le test `test_customer_host_blocks_legacy_dashboard_trading_and_operator_surfaces` couvre ce chemin.
- Les tests opérateur couvrent l'authentification obligatoire, la réponse en lecture seule, le comportement fail-closed sans lecteur et l'absence de consommation du compteur TOTP sur GET. R317/R320/R321/R325 exécutent ces tests via le patch UI et les tests frontend/backend associés ; les builds React/PWA sont verts dans ces matrices.

**Limite de portée :** cette revue ferme le triage de ce nouvel endpoint, pas l'audit général. L'inventaire R279 comptait 426 points de sortie externes ; l'artefact complet R280 en compte 427. Pour l'artefact R280, les 73 routes candidates, les 27 candidats SQLAlchemy et les 427 sorties externes restent à examiner individuellement. Ce sont des candidats statiques, non des vulnérabilités confirmées. Aucun test de pénétration indépendant ni test de reverse proxy hébergé n'est revendiqué. La route ne doit jamais être exposée sur l'hôte client ou publiquement sans réseau opérateur séparé.


## R188 — réduction de fuite d'exception sur le suivi 13F (2 décembre 2026)

### Finding confirmé sur la source R280

Dans `routers/dashboard.py`, le handler POST `/api/follow` réutilisait le texte brut de l'exception de `thirteen_f_module.latest_two()` à deux endroits : dans la réponse HTTP 502 et dans l'historique persistant. Une exception fournisseur peut contenir une URL d'appel, un extrait de réponse ou un paramètre sensible. Le fait que la route soit protégée par l'authentification legacy ne justifie pas de conserver ou de renvoyer ces détails.

### Correction et preuve locale

- Réponse client remplacée par le message générique `Récupération 13F impossible` ; aucun texte fournisseur ni CIK n'est copié dans l'historique.
- Historique : événement fixe `Échec de récupération 13F` et nom de classe d'exception uniquement.
- Régression `test_follow_hides_provider_exception_details_from_client_and_history` injectant une exception contenant une URL et `api_key=TOP-SECRET` ; le test vérifie l'absence de cette valeur dans la réponse et l'historique.
- Patch : `ci/patches/r120-dashboard-provider-error-redaction.patch`, commit `76f5fde312f2a2abbd90f34fc9f2a03ceb24770e`.
- Workflow : application du patch pendant la reconstruction et exécution dédiée de `python -m py_compile` + `pytest tests/test_dashboard_router.py` ; commit `09b327a6ae72acaabe738540b53b71aea97ca4e4`.
- Validation locale sur une copie propre de la source R280, après `patch --dry-run` puis application : **3 tests passés** ; compilation Python réussie.

### Statut de validation et portée

Le push du workflow doit déclencher la matrice R120, mais son résultat GitHub Actions n'est pas encore lisible via les données disponibles ; cette correction n'est donc **pas déclarée CI-validée**. Le correctif cible uniquement la surface legacy 13F. L'audit global reste ouvert : les 73 routes, 27 candidats SQLAlchemy et 427 sorties externes candidates de l'artefact R280 ne sont pas tous revus. Aucun test proxy/TLS hébergé, pentest indépendant ou feu vert de mise en production n'est revendiqué.


## R189 — suppression du contexte d'exception fournisseur (2 décembre 2026)

Le correctif R188 a été renforcé après revue : l'exception HTTP 502 est maintenant levée avec `from None`, afin de supprimer également le contexte d'exception du fournisseur côté serveur. Le champ `error_type` conservé dans l'historique est uniquement le nom de classe ; le texte brut de l'exception, l'URL et les paramètres de requête restent exclus.

- Commit correctif : `87be33e4b693369b2e6dda3d1978e5396c78ba2b`.
- Validation locale sur l'archive complète R280 dont le SHA-256 a été vérifié : patch appliqué après `patch --dry-run`, `py_compile` réussi, **3 tests du module dashboard réussis** (Python local 3.13.5).
- Le workflow R120 applique le patch avant le test dédié `tests/test_dashboard_router.py`. Le résultat CI après ce push n'est pas encore confirmable avec les réponses Actions disponibles ; la preuve locale ne remplace pas la matrice CI Python 3.12 / PostgreSQL 16 et 18.


## R191 — triage complémentaire des exceptions API et erreurs internes (2 décembre 2026)

Une recherche ciblée des retours d'exception dans la source R280 a été suivie d'une lecture des classes et appels concernés (pas seulement d'une recherche textuelle).

- `MarketDataError` expose seulement le nom du fournisseur et le type de l'exception ; les messages bruts des adapters sont volontairement exclus par `services/market_data.py`.
- `CandleAnalysisError` et `ResearchInputError` sont des erreurs de validation internes ; les chemins inspectés ne réinjectent pas l'exception brute du fournisseur.
- `ReconciliationError` et `OrderRepositoryError` utilisent des messages de domaine ou la classe de l'exception seulement pour les échecs courtier/DB ; pas de texte brut fournisseur/SQL.
- `HypothesisRegistryError` renvoie des messages fixes de validation/intégrité ; les exceptions SQLAlchemy inattendues ne sont pas converties en texte public dans le chemin de pré-enregistrement.
- Les exceptions stratégie brutes étaient un finding distinct ; le patch R120 `r120-strategy-error-redaction.patch` les remplace par des catégories internes et réponses génériques dans l'orchestration et le pipeline.
- Le seul retour brut fournisseur confirmé dans cette passe était le handler 13F `POST /api/follow`, corrigé en R188/R189.

Cette passe est un triage manuel ciblé des chemins d'exception observés, pas une revue exhaustive de toutes les routes, sorties et dépendances. Les 73 routes, 27 modèles et 427 points de sortie candidats R280 restent en `MANUAL_REVIEW_REQUIRED` ; proxy/TLS hébergé, cookies, Origin/CSRF, charge/abus, rollback et approbations restent bloquants.


## R193 — revue ciblée supplémentaire des surfaces client et opérateur (2 décembre 2026)

### Portée réellement inspectée

Lecture directe de l'archive source R280 reconstruite et de l'inventaire associé (pas une simple recherche de mots) :

- `routers/customer_api_v1.py` : les routes compte, ordres, positions, historique de capital et registre de recherche utilisent un principal de session persistant ; l'identité vient de la session, le contexte RLS est posé dans la session DB, le compte est résolu après contrôle de propriété, les requêtes restent bornées et les réponses utilisent des projections explicites. Le POST de pré-enregistrement vérifie Origin/CSRF via la fabrique de session d'authentification séparée.
- `routers/customer_auth.py` : vérification transport HTTPS et Origin au login, limitations persistantes IP/compte, cookies de session Secure/HttpOnly/SameSite Strict, endpoints de session et CSRF, révocation sur logout/logout-all.
- `customer_lifecycle.py` : routeur non monté par défaut ; exige une origine HTTPS canonique, une configuration explicite d'envoi, des keyrings HMAC/chiffrement valides ; réponses génériques sur inscription et récupération ; jetons d'action à usage limité et limitations persistantes.
- `routers/operator.py` : identité séparée du mot de passe applicatif, HTTPS, mot de passe + TOTP, limitation atomique, rejeu TOTP refusé pour les écritures. L'accès opérateur doit rester sur un domaine/réseau séparé ; les routes opérateur sont refusées par l'allowlist de l'hôte client isolé.
- `routers/health.py` : liveness et readiness ne renvoient pas de détails DB ; readiness échoue fermé si le probe manque ou lève une exception.
- Les routes historiques/applicatives dépendant du garde partagé ne sont pas un substitut à l'authentification client par session ; ne pas les monter sur l'hôte client.

### Finding et correction — adresse IP dans l'audit opérateur

Le chemin d'échec du TOTP enregistrait l'adresse IP brute dans l'événement d'historique `operator_auth`. La limite persistante utilise déjà un hash de la clé IP ; conserver en plus l'adresse brute dans l'historique n'est pas nécessaire. Le correctif remplace ce message par l'événement fixe `Accès opérateur refusé`, sans IP ni donnée d'identification réseau.

- Patch : `ci/patches/r120-operator-audit-ip-redaction.patch`.
- Régression : `ci/tests/test_operator_router_privacy.py` vérifie le refus 401 et que l'adresse IP de test n'apparaît pas dans l'historique.
- Validation locale sur la source R280 : patch dry-run/application, compilation et **13 tests opérateur réussis** (12 existants + nouveau test de confidentialité).
- Le workflow applique le patch après le patch de monitoring opérateur et exécute la nouvelle régression. Le résultat CI de ce nouveau patch reste en attente du run post-commit ; la preuve locale ne le remplace pas.

### Limites inchangées

Cette passe inspecte ces surfaces prioritaires, mais **ne clôt pas** les 73 routes candidates, les 27 candidats SQLAlchemy et les 427 points de sortie externes de l'inventaire R280. Les tests hébergés reverse-proxy/TLS, cookies, Origin/CSRF derrière proxy réel, abus/charge, restauration/rollback, pentest indépendant et revue confidentialité formelle restent nécessaires. Statut global : `MANUAL_REVIEW_REQUIRED` pour l'inventaire restant.


## R194 — validation CI du correctif de confidentialité opérateur (2 décembre 2026)

Le résultat post-commit est confirmé par [R120 #349](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46821383919) :
- le patch `r120-operator-audit-ip-redaction.patch` s'applique après le patch de monitoring opérateur, sans conflit ;
- la nouvelle régression est exécutée avec les tests auth, opérateur et frontière client ;
- **30 tests réussis, 1 avertissement non bloquant**, sous Python 3.12.16 ; compilation réussie ;
- le test confirme que l'événement d'échec d'authentification n'enregistre plus l'IP brute ; les routes opérateur restent bloquées sur l'hôte client.

Cette preuve valide uniquement les surfaces et tests listés ; elle ne clôt pas la revue R120-F complète.


## R217/R214/R211 — actualisation de la revue sécurité et des limites de déploiement (15 décembre 2026)

Cette section remplace les anciens chiffres d'inventaire pour l'artefact source courant examiné. Les constats des sections précédentes restent des preuves historiques limitées à leur version ; ils ne constituent pas une revue exhaustive de la tête actuelle.

### Source et CI courantes

- Source reconstruite examinée : artefact PG18 de [R120 #506](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49396114307), construit depuis le commit code `ecfe71c49a7957fbdda095cfacfc664aa685d76e`.
- Cinq jobs terminés avec succès : PostgreSQL 16, PostgreSQL 18, PostgreSQL 19 canari, isolation synthétique du holdout et namespace de montage Linux.
- Inventaire de l'artefact : 604 fichiers dans l'archive, 350 fichiers source, 74 routes candidates, 17 montages de routeur, 27 candidats SQLAlchemy, 509 sorties externes candidates, zéro erreur AST.
- Les 509 sorties externes restent des candidats de triage statique ; elles ne sont pas 509 vulnérabilités confirmées. Elles n'ont pas toutes été auditées manuellement.
- L'étape Neon en ligne a été **skipped** ; la CI #506 ne prouve aucune migration ou écriture Neon.

### API client et périmètre Paper R217

La relecture du code actuel confirme que `routers/customer_api_v1.py` expose sept routes : comptes, ordres, positions, equity history et registre de recherche (lectures + pré-enregistrement CSRF). Les réponses de données de compte restent filtrées par propriétaire, compte Alpaca Paper et projections allowlistées.

Les modules `customer_broker_credentials.py` et `customer_paper_sync.py` sont présents et leurs contrats isolés passent dans la CI, mais ils ne sont pas importés/raccordés par `app.py` et ne sont pas appelés par les routes de l'API client. L'interface `customer_frontend` consomme les routes de lecture et affiche les snapshots persistés ; elle ne propose pas encore le provisionnement d'identifiants ni le déclenchement de synchronisation.

Le service d'identifiants requiert un `EnvelopeKeyManager` injecté. Le paquet définit un protocole, pas un adaptateur KMS concret ; sans gestionnaire de clés, le provisionnement échoue fermé. Le sync indique lui-même `reconciliation_complete=false`. Les tests R217-A/B1/B2/B3 réussis valident des composants et leurs invariants ciblés, pas un parcours utilisateur complet, un KMS réel ou une réconciliation financière complète.

Référence détaillée : [revue d'intégration Paper R217 du 15 décembre 2026](R217-PAPER-RUNTIME-INTEGRATION-REVIEW-2026-12-15.md).

### R211 — portée exacte des preuves d'isolation

Les artefacts holdout et namespace du run #506 ont été téléchargés et vérifiés. Ils prouvent, sur un runner Docker temporaire avec données synthétiques, la lecture read-only par UID 21001, l'absence de montage et le refus d'accès pour UID 21002, ainsi qu'un namespace de montage Linux privé.

Ces artefacts excluent explicitement toute attestation de l'hôte de production et tout accès au vrai holdout. Le `compose.yaml` courant ne déclare pas de service évaluateur ni de volume dédié au holdout ; il déclare seulement les volumes PostgreSQL et état applicatif. La configuration du Dockerfile donne UID/GID 10001:10001 aux services applicatifs construits depuis cette image, mais l'UID/GID des processus, les montages et permissions de l'hôte réel restent à relever sur le déploiement effectif.

Référence détaillée : [revue UID/GID et montages R211 du 15 décembre 2026](R211-PRODUCTION-UID-GID-AND-MOUNT-REVIEW-2026-12-15.md).

### R214 — fournisseurs de marché

Massive est opt-in et désactivé par défaut dans `app.py`. L'adaptateur Massive du paquet consomme des historiques journaliers, pas un flux NBBO/BBO. Twelve Data ne fournit ici qu'une série temporelle journalière. Les droits d'affichage/redistribution SaaS doivent être prouvés par les accords fournisseurs ; les plans individuels ne suffisent pas pour exposer des données brutes à des clients. Aucun fournisseur n'a été activé par cette revue.

Référence détaillée : [revue de licences fournisseurs R214 du 15 décembre 2026](R214-MARKET-DATA-LICENSING-REVIEW-2026-12-15.md).

### Statut de la revue manuelle

Le périmètre statique courant reste **MANUAL_REVIEW_REQUIRED** : 74 routes candidates, 27 candidats de modèles et 509 sorties externes candidates. Les routes client dédiées ont des contrôles ciblés et testés, mais la revue de chaque route, modèle et sortie n'est pas terminée. Les vérifications proxy/TLS/CORS/CSRF sur hôte réel, l'attestation des volumes/UID/GID de production, la revue indépendante et les validations sécurité/confidentialité restent des portes de sortie.

Aucune activation de l'API client, aucun KMS réel, aucune migration Neon, aucun déploiement, aucun fournisseur de marché réel, aucun ordre Paper/Live et aucune fusion de PR n'ont été effectués par cette actualisation.
