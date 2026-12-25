# Trader Pro 2.0 — R115 sécurité / audit initial

Date: 2026-11-29
Base: R114 validé, branche isolée `ci/r114-institutional-ui`.

## Constat vérifié

Le routeur opérateur effectuait deux opérations distinctes avant de décider si une tentative pouvait être acceptée:
1. `operator_auth_is_rate_limited(...)` lisait le compteur persistant.
2. En cas d'échec, `record_operator_auth_failure(...)` incrémentait le compteur dans une autre transaction.

Cette séparation crée une fenêtre de concurrence: plusieurs requêtes simultanées peuvent toutes lire un compteur inférieur à cinq avant que l'une d'elles ne l'incrémente. Le dépôt contient déjà `reserve_operator_auth_attempt(...)`, qui réserve un créneau dans une transaction PostgreSQL avec verrouillage de ligne et traitement de l'insertion concurrente.

## Correctif R115 préparé

- Le routeur exige désormais la méthode de réservation atomique.
- Chaque tentative d'authentification opérateur réserve un créneau avant la vérification des identifiants/TOTP.
- La limite de cinq tentatives sur dix minutes s'applique également aux authentifications réussies, afin de borner les requêtes répétées.
- La vérification anti-rejeu TOTP sur les actions modificatrices reste inchangée.
- Aucun ordre, état de portefeuille, mode broker ou configuration Neon n'est modifié.

## Tests locaux ciblés

Commande: `python -m pytest -q tests/test_operator_router.py tests/test_order_repository.py tests/test_postgres_integration.py`

Résultat: **56 passed, 12 skipped, 10 subtests passed**. Les tests PostgreSQL marqués skipped nécessitent la base d'intégration dédiée et seront exécutés dans GitHub Actions.

Un lancement local de la suite globale a atteint 61% avant la limite de temps de l'environnement; il n'est pas comptabilisé comme réussite. La validation complète CI est requise.

## Deuxième correctif R115 préparé

- Le prévol compare maintenant le nom de base, l'utilisateur et le mot de passe de `DATABASE_URL` avec `POSTGRES_DB`, `POSTGRES_USER` et `POSTGRES_PASSWORD`.
- Les mots de passe URL-encodés sont décodés avant comparaison; aucune valeur secrète n'est affichée.
- Les secrets TOTP doivent maintenant fournir au moins 160 bits (20 octets) après décodage Base32.
- Tests locaux ciblés du prévol: **15 passed**.
- Patch: `ci/patches/r115-deployment-preflight-hardening.patch`.

## Validation CI R115 — 29 novembre 2026

- Workflow PostgreSQL 16, régression complète, PWA et Docker: [run 46269670415](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46269670415) — succès. Journal: **1 070 tests pytest réussis**, 205 sous-tests; migrations, PostgreSQL, sauvegarde/restauration, build TypeScript/Vite et image Docker valides.
- Compatibilité PostgreSQL 18: [run 46269675262](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46269675262) — succès. 12 tests d’intégration PostgreSQL et 2 tests de l’endpoint OHLCV réussis; sauvegarde/restauration validées.
- Le correctif de limitation atomique opérateur et le durcissement du prévol de déploiement sont désormais validés par les deux environnements CI.

## Points restant à auditer

- Gestion des sessions lors de la rotation des secrets TOTP, y compris révocation et invalidation des sessions existantes.
- Scénarios de restauration PostgreSQL et redémarrage du conteneur applicatif au-delà de la vérification dump/restore déjà exécutée.

## R116 — limitation persistante de la connexion utilisateur standard

### Constat

Le routeur de connexion standard conservait les échecs dans un dictionnaire mémoire local au processus. Le compteur pouvait être perdu au redémarrage et n’était pas partagé entre plusieurs workers. Le contrôle opérateur, déjà corrigé en R115, ne couvrait pas la connexion utilisateur ordinaire.

### Correctif préparé

- Ajout de la table PostgreSQL `user_auth_attempts` et de la migration Alembic `c61f8e2a4d90`.
- Réservation atomique de chaque tentative avant la vérification du mot de passe/TOTP, limite de cinq tentatives sur dix minutes.
- Stockage uniquement d’une empreinte SHA-256 de l’adresse IP TCP; aucun en-tête `X-Forwarded-For` n’est utilisé pour l’identité client.
- Refus fermé avec HTTP 503 si PostgreSQL ou le mécanisme de réservation durable est indisponible; aucun retour silencieux au compteur mémoire.
- Test de concurrence PostgreSQL ajouté: dix requêtes simultanées doivent produire exactement cinq réservations acceptées et cinq refusées.
- Ancien garde Basic inutilisé et son compteur mémoire retirés.

### Validation locale

- Tests ciblés: **63 passed, 10 subtests passed**.
- Alembic SQLite temporaire: upgrade, downgrade d’une révision puis re-upgrade réussis; tête `c61f8e2a4d90`.
- `compileall` réussi.
- La suite pytest locale complète a dépassé la limite de temps de l’environnement autour de 60%; elle n’est pas déclarée réussie. La validation complète PostgreSQL 16/18 dans GitHub Actions reste obligatoire.

Patch: `ci/patches/r116-persisted-user-login-throttle.patch.gz` (archive gzip du patch texte).

## Statut

R115: validé par les deux workflows CI. R116: implémenté et vérifié localement sur tests ciblés et migration SQLite. R116 CI final: PG16 13 integration tests passed; Alembic, backup/restore passed; full pytest 1,073 passed and 205 subtests passed; TypeScript/Vite production build and Docker runtime image passed. PG18 13 integration tests plus 2 OHLCV endpoint tests passed; Alembic and backup/restore passed. The first PG16 attempt had one stale `.env.example` placeholder assertion; the reconstruction patch `r116-env-example-hardening.patch` corrected it and the full rerun passed. Aucune fusion vers `main`, aucun accès en écriture à Neon Production, aucun ordre de trading soumis.


## R117 — anti-rejeu TOTP sur la connexion standard

### Constat

Le code TOTP de la connexion standard était validé par fenêtre temporelle, mais son compteur accepté n’était pas persisté. Un code correct pouvait donc être réutilisé pendant sa fenêtre TOTP, contrairement aux actions opérateur protégées depuis R115.

### Correctif préparé

- Ajout du singleton PostgreSQL `user_totp_state`, avec compteur TOTP hautement monotone et migration `d7e9b4a1c205` (parent `c61f8e2a4d90`).
- Validation du compteur RFC 6238, puis consommation atomique en base avant l’émission du cookie de session.
- Refus du code déjà consommé; réponse 503 fermée si le stockage anti-rejeu est absent ou indisponible.
- Test PostgreSQL de concurrence: deux connexions utilisant le même compteur doivent donner une seule acceptation.
- Aucun code TOTP, secret ou adresse IP brute n’est stocké.

### Validation locale

- Tests ciblés auth / repository / opérateur: **66 passed, 10 subtests passed**.
- Migration SQLite: upgrade complet, présence et seed du singleton, downgrade d’une révision puis re-upgrade réussis.
- `compileall` réussi; patch testé avec `patch --dry-run` sur la reconstruction R116.

Patch: `ci/patches/r117-user-totp-replay-protection.patch.gz`. Validation PostgreSQL 16/18 et régression complète CI en attente.

## État du contrôle de session

- Le cookie de session est signé avec une clé dérivée de `APP_PASSWORD` et `TOTP_SECRET`; la rotation de l’un des deux invalide les cookies signés sous l’ancienne clé après redémarrage avec la nouvelle configuration.
- `/api/logout_all` persiste `revoke_before` dans le stockage d’état monté sur le volume Docker `trader_pro_state`. Le déploiement Compose actuel est mono-instance; aucune garantie multi-réplicas n’est revendiquée.
- La révocation globale entre plusieurs réplicas nécessiterait un stockage partagé/transactionnel, avant d’autoriser une architecture multi-instance.


### R117 — correction de l’emballage CI

Le premier lancement R117 s’est arrêté avant les tests pendant la reconstruction de la source: le fichier compressé avait été stocké par l’API de dépôt comme Base64 texte. Les workflows décodent désormais explicitement le fichier avant décompression et application. La correction est purement CI/transport; les tests locaux ciblés (66 passed, 10 sous-tests) et la migration SQLite (upgrade/downgrade/re-upgrade) restent réussis. Une nouvelle validation PG16/PG18 est déclenchée.


## R117 — validation finale CI, 29 novembre 2026

- PostgreSQL 16, run [46272960292](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46272960292): **14 tests de migration/intégration**, backup/restore et vérification de contenu passés; suite complète **1 077 pytest passed**, **205 subtests passed**; TypeScript/Vite production build et image Docker runtime réussis. Artefact de preuve: `trader-pro-r114-full-validation` (14 861 octets).
- PostgreSQL 18, run [46272960318](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46272960318): **14 tests PostgreSQL**, backup/restore réussis; **2 tests OHLCV** réussis. Artefact: `trader-pro-r114-postgresql-18-validation` (1 418 octets).
- La protection anti-rejeu TOTP standard est désormais couverte par migration PostgreSQL, tests de régression et test de concurrence; aucune réutilisation simultanée d’un compteur n’est acceptée.
- R117: **validé**. Le correctif R116 de limitation durable de connexion standard reste également validé.

## Contrôle des branches et de l’environnement

- Avant la mise à jour de ce rapport, branche de travail: `3984435c49233097c07425543fff894a273e7611`.
- `main` relu: `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6` (inchangé).
- Aucune fusion, aucun déploiement, aucune écriture Neon Production. Les deux matrices CI utilisent exclusivement leurs bases PostgreSQL de service jetables.
