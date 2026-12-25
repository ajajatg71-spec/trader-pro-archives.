# R215 — Audit de la frontière frontend SaaS client
Date : 14 décembre 2026  
Branche : `ci/r120-saas-readiness`  
Base de code examinée : artefact source PostgreSQL 18 de R120 #488, commit `4579b7bc6e9dee29489b7e0d9454c3bba630e3b0`  
PR : [#1 — ouverte, brouillon, non fusionnée](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1)

## 1. Résumé

Le backend SaaS client R120 existe : authentification client séparée, sessions persistées, API client v1, contrôle d'accès tenant/RLS et pré-enregistrement privé de recherche. En revanche, **le frontend React/PWA livré n'est pas le frontend de cette API client**. Il reste le terminal historique Trader Pro, fondé sur l'identité d'installation et les routes legacy.

L'hôte client isolé bloque `/` et `/login`, alors que l'interface actuelle utilise ces routes et appelle les endpoints legacy. Le backend client est donc une base API préproduction, pas encore une application SaaS client utilisable de bout en bout.

Ce constat est un blocage de complétude fonctionnelle et de déploiement, pas la découverte d'une vulnérabilité exploitable.

## 2. Source et concordance de version

L'artefact `trader-pro-r120-complete-source-pg18` du run #488 a été extrait et son archive source contrôlée :
- CI : [R120 #488](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/48220020658), succès PG16/18/19, isolation synthétique et namespace Linux.
- SHA-256 de `r120-complete-source.tar.gz` : `e63b4a161d8869e0ee822f34cf8d761dd825d0ac80df83219c9150a503361957`, conforme au fichier de somme de l'artefact.
- SHA-256 de `r120-inventory.json` : `acc578a21e3a27c1dcefc339a6e4b01c5446531f6c9908bdf4267e6d4862d32c`.

La tête actuelle de PR `12bf05618d4cb926621f0f138ac1b4210b7def49` est à 9 commits au-dessus du SHA testé, sans retard. La comparaison GitHub entre les deux SHA ne révèle que des mises à jour documentaires dans `README.md` et trois rapports `ci/*.md` ; aucun code exécutable n'a changé après #488. L'artefact #488 représente donc toujours le code exécutable actuel de la branche.

## 3. Inventaire courant — chiffres à retenir

Le JSON d'inventaire produit dans l'artefact #488 déclare :
- **344 fichiers source analysés** ;
- **74 déclarations de routes candidates** ;
- **17 appels de montage de routeur** au total : 15 dans `app.py`, 2 dans les scripts de smoke/isolation ;
- **27 candidats de modèles SQLAlchemy** ;
- **431 points de sortie externes candidats** ;
- **0 erreur de parsing AST**.

Les rapports précédents indiquaient 73 routes, 26 modèles et 423 sorties candidates. Pour l'inventaire statique, les chiffres de #488 les remplacent. Il s'agit de candidats issus d'une analyse AST, pas de 431 vulnérabilités ni de 74 routes nécessairement montées dans chaque configuration.

Un import local sans DSN PostgreSQL, en mode simulation, a exposé 58 entrées FastAPI : 57 endpoints HTTP et un montage statique. Les 17 routes client (5 auth, 5 lifecycle, 7 API v1) sont conditionnelles et ne sont pas montées dans cette configuration par défaut.

## 4. Incompatibilité démontrée entre l'interface existante et l'API client

### 4.1 Interface React/PWA actuelle

Le fichier `frontend/src/api.ts` :
- envoie systématiquement l'en-tête legacy `X-Trader: 1` ;
- utilise le cookie same-origin et `cache: no-store` ;
- redirige une réponse 401 vers `/login`.

Le terminal `frontend/src/main.tsx` et ses composants appellent notamment :
`/api/state`, `/api/risk`, `/api/orders`, `/api/health`, `/api/performance`, `/api/market-data/providers`, `/api/system/database`, `/api/research/strategies/catalog`, `/api/research/portfolio-strategies/scoreboard` et `/api/research/registry/families`.

Ce sont les routes du terminal historique. Le frontend ne consomme pas `/api/customer-auth/*` ni `/api/customer/v1/*`.

### 4.2 Hôte client isolé

La fonction `customer_host_path_allowed()` :
- refuse `/` et `/login` ;
- autorise les préfixes API client et `/assets/`, ainsi que les chemins exacts de santé et PWA ;
- refuse les routes legacy, opérateur, dashboard et trading.

Le build Vite actuel sert les fichiers sous `/assets`, le manifeste, le service worker et les icônes. La route racine du terminal historique est toujours le dashboard legacy ; elle est filtrée par la middleware de l'hôte client. Le dépôt ne contient pas de frontend client distinct ni de configuration reverse-proxy/ingress/static-host qui prouverait qu'un autre serveur fournit l'index client.

En conséquence, les assets seuls ne suffisent pas : **l'hôte client ne présente actuellement aucune page de connexion ou de dashboard client intégrée**. Un hébergement externe de l'interface reste possible, mais il n'est pas décrit ni validé dans ce dépôt.

## 5. Contrat réel du backend client à respecter par le futur frontend

### Authentification
- `POST /api/customer-auth/login` : HTTPS, origine HTTPS exacte et `Content-Type: application/json`; renvoie l'identité non sensible et un jeton CSRF.
- `GET /api/customer-auth/me` et `GET /api/customer-auth/csrf`.
- `POST /api/customer-auth/logout` et `POST /api/customer-auth/logout-all` : CSRF lié à la session et contrôle de l'origine.
- Cookies séparés et limités aux chemins : `trader_customer_session` sur `/api/customer-auth` et `trader_customer_api_session` sur `/api/customer`, avec `Secure`, `HttpOnly` et `SameSite=Strict`.

### API client v1
- `GET /api/customer/v1/accounts`
- `GET /api/customer/v1/accounts/{account_id}`
- `GET /api/customer/v1/accounts/{account_id}/orders`
- `GET /api/customer/v1/accounts/{account_id}/positions`
- `GET /api/customer/v1/accounts/{account_id}/equity-history`
- `GET /api/customer/v1/research/families`
- `POST /api/customer/v1/research/families` : pré-enregistrement uniquement, avec CSRF.

Les comptes exposés sont restreints à `broker=alpaca`, `environment=paper` et à l'utilisateur authentifié. Les payloads des ordres n'exposent pas les identifiants fournisseur/courtier opaques. L'API client ne fournit pas de placement, approbation, annulation ou modification d'ordre. Elle dépend de sessions et quotas persistés, d'un rôle PostgreSQL runtime distinct et des contrôles RLS.

Le lifecycle (inscription, vérification email et récupération) est un bloc distinct, désactivé par défaut ; aucune expérience d'inscription ne doit être affichée comme opérationnelle tant que le fournisseur email, les clés, la configuration et les tests du déploiement ne sont pas validés.

## 6. Vérifications exécutées sur l'artefact

Commande ciblée :
```bash
pytest -q \
  tests/test_r120_customer_host_boundary.py \
  tests/test_r120_customer_host_mount_isolation.py \
  tests/test_r120_customer_auth.py \
  tests/test_r120_b2_d_customer_api.py \
  tests/test_r120_b2_g_deployment_preflight.py
```

Résultat : **57 passed** en 10,62 s.

Cette passe confirme les tests unitaires/contractuels existants pour la frontière d'hôte, l'authentification, l'API et le préflight. Elle ne constitue ni un test navigateur du frontend client, ni une validation du reverse proxy réel, ni un essai d'acceptation utilisateur sur un déploiement isolé.

## 7. Travail prioritaire suivant

1. Créer un bundle frontend client distinct du terminal opérateur/legacy : écran de connexion, session, liste/sélection des comptes Paper, positions, ordres en lecture seule, historique equity et registre de recherche privé.
2. Ajouter un point de service de l'index client uniquement en mode `TRADER_CUSTOMER_HOST_MODE=isolated`, avec une allowlist explicite des routes SPA et des assets. Ne pas rouvrir `/` ou `/login` vers le dashboard legacy.
3. Implémenter un client API séparé : cookies de session, origine exacte, rafraîchissement CSRF, erreurs non révélatrices, pagination et réponses minimisées. Ne pas envoyer l'en-tête `X-Trader` legacy.
4. Ajouter des tests HTTP de bout en bout sur l'hôte isolé : pages servies, routes legacy bloquées, login, expiration/révocation de session, CSRF, isolation de deux tenants, et absence de toute action broker.
5. Avant recette, vérifier comment les snapshots comptes/positions/equity sont alimentés pour les utilisateurs clients ; l'API lit ces données mais ne remplace pas un pipeline de synchronisation validé.

## 8. Garde-fous et décision

- Aucun code source applicatif n'a été modifié dans cet audit.
- Aucun flag SaaS n'a été activé ; aucun serveur, reverse proxy, fournisseur email ou secret n'a été configuré.
- Aucune migration Neon, aucun changement sur `main`, aucun ordre Paper/Live.
- PR #1 reste ouverte en brouillon et non fusionnée.

**Décision :** conserver R120 comme backend client préproduction validé par ses tests, mais ne pas déclarer la Phase 10/12 SaaS client prête tant qu'un frontend client distinct, son routage isolé et sa recette navigateur ne sont pas livrés.


## 9. Mise à jour de livraison R215 — 14 décembre 2026

Cette section actualise la conclusion du présent audit : le frontend client distinct décrit ci-dessus a depuis été ajouté à la branche et validé par la CI. Les éléments des sections 4 et 7 décrivent l'état avant cet incrément ; la livraison ci-dessous les remplace pour le code de la branche.

### Implémentation

- Nouveau projet React client dans `customer_frontend/`, séparé du terminal opérateur/legacy.
- Écrans : connexion, session, sélection de compte Paper, positions, historique d'ordres en lecture seule, historique d'equity, registre privé et pré-enregistrement de recherche.
- Client API isolé : cookies same-origin, pas d'en-tête `X-Trader` legacy, CSRF lié à la session pour le POST de pré-enregistrement.
- En mode `TRADER_CUSTOMER_HOST_MODE=isolated`, `/` sert l'index client ; si le bundle manque, l'hôte échoue fermé avec HTTP 503.
- Les assets client sont servis sous `/customer-assets/`. La frontière refuse toujours `/login`, les routes legacy/trading et, après le correctif #494, l'ancien préfixe `/assets/`.

### Validation CI

- [R120 #491](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49382218720) : livraison initiale React client, build TypeScript/Vite, tests HTTP client et jobs globaux réussis.
- [R120 #494](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49383822770) : **5 jobs sur 5 réussis** — PG16, PG18, PG19, isolation synthétique du volume holdout et namespace Linux.
- Dans chacune des trois lanes PostgreSQL, le build client dédié a exécuté TypeScript et Vite 6.3.5, puis **9 tests R215 réussis**. Les tests couvrent le shell client, le refus des routes legacy et l'accès aux assets client compilés. PG19 reste expérimental.
- Le patch de l'allowlist a été contrôlé localement sans conflit et la CI confirme le refus de `/assets/app.js`.

### Limites persistantes

- Pas de recette navigateur contre un vrai déploiement, DNS, reverse proxy, TLS ou hôte persistant.
- Aucun fournisseur email/secret de cycle de vie n'est configuré ; inscription et récupération restent désactivées.
- La CI n'établit pas l'existence de comptes de clients réels ni l'alimentation par compte des positions et historiques. Voir [R216 — gap d'alimentation des comptes Paper](R216-CUSTOMER-PAPER-DATA-PROVISIONING-GAP-2026-12-14.md).
- Le frontend est donc **construit et validé dans une hôte synthétique isolé**, mais reste préproduction. Ne pas déclarer la Phase 10/12 SaaS client terminée avant R217 et la recette du déploiement réel.
