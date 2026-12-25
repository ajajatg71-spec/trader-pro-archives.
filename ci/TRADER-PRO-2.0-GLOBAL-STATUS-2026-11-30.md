# Trader Pro 2.0 — état global vérifié

Date de référence : **1 décembre 2026** (addenda R120 #268 et #274 ; historique conservé)  
Branche de travail : `ci/r120-saas-readiness`  
HEAD de référence : suivre le HEAD live de `ci/r120-saas-readiness` (actualisé à chaque lot)  
SHA du lot de code vérifié par R120 #160 : `c0ae5d19590fe93d79d65c12065765a7867d075b`  
PR : [#1 — R120 SaaS tenant isolation](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1) — brouillon, ouvert et non fusionné.

## Synthèse exécutive

Le projet a dépassé le stade de prototype local. Les fondations backend, PostgreSQL/Alembic, la PWA React/TypeScript, l'image Docker, les sauvegardes/restaurations en CI, les contrôles d'authentification et une première frontière SaaS multi-tenant sont documentés et testés dans des environnements isolés.

**Les lots techniques R120 B1/C1/C2/B2-A à B2-G, D1 à D6 et E1 à E3 sont validés dans les environnements CI définis ; R120-F ajoute des assertions d'accès et laisse une revue manuelle de sécurité à mener.** Les tests d'inscription/récupération et l'export interne sont validés en CI mais restent désactivés/non exposés en production. Cela ne représente pas le degré de préparation à une ouverture SaaS publique.

Je ne donne pas artificiellement un pourcentage global de 90 % au produit entier : les critères d'une mise en production SaaS, les opérations Paper réelles, l'activation réelle des parcours de récupération/inscription, le monitoring hébergé, les revues sécurité/confidentialité et le déploiement effectif ne sont pas validés. Les déclarer terminés serait inexact.

## Tableau des 12 phases

| Phase | État vérifié au 30/11/2026 | Éléments acquis | Ce qui reste réellement ouvert |
|---|---|---|---|
| 1 — Audit, sauvegarde, sécurité, non-régression | **Avancé, revue initiale validée** | Comparaison V1 de six modules financiers, contrôles auth/risk, audits R115/R120, sauvegarde/restauration en CI | L'archive V1 originale n'est pas disponible pour refaire une comparaison exhaustive ; revue indépendante complète des flux/sinks restante |
| 2 — Backend FastAPI modulaire | **Clos pour le périmètre défini** | Composition app, routers/services, dépendances injectées, six modules de calcul historiques conservés | Séparation complète des workers et exploitation distribuée relève de la phase 11 |
| 3 — PostgreSQL, SQLAlchemy, Alembic | **Validé en CI isolée PG16 et PG18** | Matrice R120 #160 sur PostgreSQL 16/18, assertion SQL de version serveur, chaîne Alembic jusqu'à `9f120e3a2026`, RLS/grants, worker dédié, isolation HTTP, heartbeat E3 et sauvegarde/restauration complète PG16/18 ; validation finale #268 | Neon reste séparé : branche `trader-pro-r100-validation` encore sur `f19a6c3d8b42`, état `RECONCILING`, sans migrations R120 ; aucune écriture Neon n'a été faite |
| 4 — Market Data Engine | **Implémenté, validation fournisseur incomplète** | Provider chain, pagination Alpaca, timestamps, calendrier XNYS, couverture de séances, contrôles de fraîcheur et diagnostics | Deuxième fournisseur réel/failover opérationnel, monitoring persistant et revue complète des données ajustées |
| 5 — Quantitative Engine | **Implémenté, validation empirique ouverte** | Parité historique, diagnostics multi-actifs, métriques de risque et calculs de recherche | Validation indépendante sur données historiques réelles, provenance, biais et robustesse multi-univers/régimes |
| 6 — Multi-strategy Engine | **Implémenté, exploitation Paper non certifiée** | Stratégies déterministes, registre, pipeline de propositions et garde-fous de sélection | Exécution multi-compte réelle, approbation et cycle complet Paper |
| 7 — Risk Management institutionnel | **Socle implémenté et testé** | Pause durable, barrières d'approbation, contrôles liquidité, partial fills, idempotence et durcissements concurrence | Exercices opérationnels sur compte Paper réel et validation de politiques sous données de marché réelles |
| 8 — Execution & reconciliation | **Socle logiciel avancé, cycle réel incomplet** | Ordres/fills persistés, inbox d'événements, retry/backoff, dead-letter, récupération ambiguë, réconciliation et protections Paper | Worker non déployé ; cycle authentifié d'ordre/fill/annulation/réconciliation Paper non exécuté dans le lot actuel |
| 9 — Backtesting & OOS | **Méthodes avancées présentes, preuve marché ouverte** | 7 stratégies portefeuille et 43 règles mono-actif, walk-forward, Newey-West/HAC, Bonferroni, stress coûts et attribution de régimes | Résultats sur historiques réels ajustés, survivorship/look-ahead, spread, liquidité, concentration et validation indépendante |
| 10 — Interface React/TypeScript/PWA | **Build de production validé** | `npm ci`, typecheck TypeScript, build Vite, artefact frontend, Docker et 8 espaces de travail | Tests utilisateurs, navigateurs mobiles/installabilité PWA et déploiement sur hébergement réel |
| 11 — Docker, workers, monitoring, backups | **Socle worker et restauration CI renforcés ; exploitation hébergée incomplète** | Conteneur non-root, filesystem root read-only, health check, volume persistant, backup/restore PG16/18, heartbeat périodique, rôle DB worker dédié, baux/fencing et transitions SQL validés | Déploiement du superviseur externe, métriques persistantes, dashboards, alertes déployées, rotation des secrets et exercices de restauration hébergés ; l'adaptateur SIGTERM/SIGINT et l'identité d'instance sont implémentés/testés |
| 12 — Validation Paper puis autorisation Live séparée | **Non autorisé / incomplet** | Garde-fous Paper-only, scripts read-only et préparation d'intégration | Clés Alpaca Paper non configurées dans ce lot ; aucun ordre Paper ; Live désactivé et soumis à une autorisation séparée |

## R120 — fondation SaaS multi-tenant

<badge color="success">18 portes techniques validées</badge>

| Sous-lot | Résultat |
|---|---|
| B1 identité et comptes | PostgreSQL 16 / schéma et tests validés |
| C1 sessions persistées | PostgreSQL 16 / sessions et révocation validées |
| C2 authentification client | Auth séparée, Argon2id, cookies, CSRF et throttling validés |
| B2-A propriété | Migrations additives, legacy NULL préservé |
| B2-B dépôts scoped | Requêtes compte et contexte propriétaire validés |
| B2-C recherche privée | Registre propriétaire et FK RESTRICT validés |
| B2-D API client | Routeur et allowlist HTTP validés en isolation |
| B2-E RLS | 14 tables FORCE RLS, rôle client non privilégié et grants étroits |
| B2-F composition runtime | Fabriques auth/données séparées, limiteur persistant, smoke PostgreSQL |
| B2-G prévol de déploiement | Origine HTTPS, DSN, rôle client et CIDR de proxy contrôlés |
| D1 jetons d'action | HMAC, consommation atomique, rotation de versions et invalidation |
| D2 outbox email | AES-256-GCM, idempotence, baux et fencing ; rôle client sans privilèges |
| D3 parcours client | 5 routes séparées, anti-énumération, HTTPS/Origin, Argon2id, limites persistantes |
| D4 worker email | Déchiffrement mémoire, clé d'idempotence fournisseur, retries et erreurs expurgées |
| D5 transitions de compte | Suspension / deletion_pending, révocation, annulation outbox et audit transactionnel |
| D6 export interne | Service JSON owner-scoped, enveloppe AES-256-GCM, ledger `customer_export_jobs` sous FORCE RLS, champs secrets bloqués y compris variantes de clés ; aucun endpoint public, KMS, stockage ou téléchargement |
| E1 readiness et logs sûrs | `/ready` fail-closed sur PostgreSQL ; compteurs worker sans PII |
| E2 santé outbox | Pending dû, âge du plus ancien message dû, baux expirés, dead-letter ; alertes agrégées sans PII |
| E3 heartbeat worker | Heartbeat périodique, rôle worker distinct, accès outbox par bail/instance, résultats propres à chaque worker ; migration et restauration validées par #268 PG16/18 |


**Preuve de validation PostgreSQL :** [GitHub Actions R120 run #140](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46523852839) — succès sur PostgreSQL 16 et 18, commit `c32f5a75ed476a6ef147516b8a6f41c3d4f9d8f5`.

- Les deux jobs interrogent `SHOW server_version_num` et vérifient la version majeure effective avant de poursuivre.
- PostgreSQL 16 et 18 : chaîne Alembic jusqu'à `7d120d1a2026`, RLS FORCE, privilèges du rôle client, tables de contrôle protégées et préservation des lignes legacy vérifiés.
- Suite ciblée R120 : **136 passed, 1 avertissement de dépréciation non bloquant, 0 failed par version PostgreSQL**.
- Isolation HTTP : deux utilisateurs synthétiques, données privées séparées, accès inter-tenant par identifiant de compte/ordre masqué en 404.
- Inventaire statique : **298 fichiers, 73 routes, 17 montages, 25 candidats modèles, 400 candidats de sorties externes, 0 erreur AST**.
- Artefact PG16 #140 : ID `15428471840`, SHA-256 `2ea9d9232e7531b0ffdcc9d3dd4af4d8d38a128abc61298f1521d4d429589696`.
- Artefact PG18 #140 : ID `15428019217`, SHA-256 `160a4617eeac6ed1209ef56c2d1dcbff44f5f61396c456eae59e6c271e8467fb`.

**Preuve du paquet développeur complet :** [GitHub Actions R120 run #141](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46524599802) — deux jobs PG16/PG18 verts, 136 tests réussis par version, empaquetage complet validé.

- Paquet PG16 : ID `15429595416`, SHA-256 `6719f5b5d33f0438d976ed044bfa28c45c7cac39f51f0b52852f797969a7c70a`.
- Paquet PG18 : ID `15428772025`, SHA-256 `12086cd9e988706f2849e99bb864a3b3afae960edb8a4570f9d32f7448bf8905`.
- Chaque paquet contient une archive développeur de **565 entrées et 124 modules de tests Python**, `.env.example` inclus ; aucun journal, cache, fichier `.orig`, état local, sauvegarde, base locale ou fichier clé/certificat n'est inclus.
- SHA-256 des tars développeur : PG16 `53ea34949bd7fae4f58fe4a17d673055d0fd394fcd5ae5354743c041d02ef054`, PG18 `ce7f7df7329af09724034fee788f461398581d867b858ae325ba4471b90adb42`.

Les 400 sorties externes et les 73 routes restent des **candidats à revue**. Un inventaire AST sans erreur n'est pas un audit de sécurité exhaustif.

## Preuves de référence des lots précédents

- [R114 — validation complète PG16, Python, TypeScript/Vite, Docker](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46267512273).
- [PostgreSQL 18 — migrations, 12 tests d'intégration, backup/restore](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46266913986).
- [R115/R116 — durcissement sécurité et régression](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46269670415).
- [R119 — Portfolio Lab, régression, build frontend et Docker runtime](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46308194586).
- [R120 — isolation SaaS finale](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46350103839).

Les résultats de ces exécutions sont isolés CI. Ils ne constituent pas une preuve de fonctionnement de Neon Production, d'un hébergeur réel ou d'une connexion broker actuelle.


## Neon — état hébergé séparé, lecture seule

Vérification en lecture seule du 30 novembre 2026 sur le projet `Trader pro` (PostgreSQL 18.7, région AWS Europe centrale) :

- Branche `production` : primaire ; aucune écriture effectuée.
- Branche `trader-pro-r100-validation` : clone de `production`, non protégée ; base `trader_pro_test` à 17 tables, Alembic `f19a6c3d8b42`, `system_safety_state.status=RECONCILING`.
- Les tables d'identité/client R120 et les rôles runtime R120 n'y sont pas encore présents ; les 14 tables cibles n'ont pas FORCE RLS sur cette branche.
- `trader_pro_restore` est vide ; aucune restauration Neon réelle n'est attestée.
- **Décision :** ne pas exécuter de migration R120 ni de test destructif sur cette branche clone. Le succès PostgreSQL 18 du run #140 est un service CI jetable, pas une migration Neon.

## Prochaines tâches — ordre professionnel sans refaire les précédentes

1. **R120-D6 finalisation :** réauthentification, endpoint authentifié, export asynchrone chiffré, téléchargement éphémère, registre de rétention et approbations légales ; aucun endpoint ni purge physique n'est activé aujourd'hui.
2. **R120-E3 :** dashboards, alertes réellement déployées, métriques persistantes, heartbeat du worker, rôle DB dédié, supervision, rotation des secrets et restauration hébergée restent à faire. E1/E2 (readiness, logs et compteurs agrégés) sont validés en CI.
3. **R120-F :** revue manuelle des routes, modèles et sorties externes ; proxy/TLS réel ; tests d'abus, charge, rollback et approbations sécurité/confidentialité.
4. **Paper opérationnel — après configuration des secrets :** test en lecture seule d'abord, rapprochement compte/données, puis seulement un éventuel cycle d'ordre Paper sous autorisation explicite. Aucun Live.

## Protection de l'état Git et du capital

- `main` reste à `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6` et n'a pas de règle de protection GitHub active ; activer des règles obligatoires avant toute fusion.
- PR #1 reste brouillon, ouverte et non fusionnée (diff large : 330 commits / 220 fichiers).
- Aucun accès d'écriture à Neon Production pendant ce travail.
- Aucun secret Alpaca, clé API ou ordre de broker utilisé par R120 #128.
- `TRADER_CUSTOMER_API_ENABLED=false` et `TRADER_CUSTOMER_LIFECYCLE_ENABLED=false` par défaut.
- Aucun ordre Live ; le mode Live reste hors périmètre.


## Mise à jour livraison R120 — 30 novembre 2026 (validation CI réussie)

- Le modèle `.env.example` est intégré au paquet reconstruit, couvre les variables Compose et ne contient aucun secret réel.
- Les options client/lifecycle/email sont transmises à Compose et restent explicitement désactivées par défaut.
- Le prévol de configuration passe avec des credentials synthétiques ; aucun secret Alpaca ou e-mail réel n'est utilisé.
- Le workflow R120 exécute la chaîne complète sur des services CI jetables PostgreSQL 16 et 18. Le run #140 vérifie explicitement la version serveur SQL avec `SHOW server_version_num`.
- Les deux jobs #140 passent : 136 tests chacun, 1 avertissement de dépréciation non bloquant, 0 échec ; migrations jusqu'à `7d120d1a2026`, RLS/grants et isolation HTTP validés.
- Les deux archives de revue ont 437 entrées, contiennent `.env.example` et excluent les `.orig`, `history.jsonl`, `.tsbuildinfo`, les vrais `.env` et les variantes locales. Les empreintes SHA-256 sont conservées dans les artefacts #140.
- Une exécution #139 a révélé une indentation incorrecte dans le contrôle de packaging ; elle a été corrigée dans le commit `c32f5a7`, puis confirmée par le run #140 vert.
- Ce contrôle CI ne valide pas Neon : la branche hébergée de validation reste distincte et aucune migration ni écriture Neon n'a été faite.


## Addendum de vérification — R120 #153, 30 novembre 2026

Cet addendum remplace les chiffres R120 précédents pour l'état courant ; les runs #140 et #141 restent des preuves historiques valides de leurs versions alors livrées.

- Commit historique validé par le run #153 : `ba626d94fac2ff66713e57359f7f2c5128738df5`.
- [GitHub Actions R120 #153](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46529554312) : jobs PostgreSQL 16 et 18 **tous deux SUCCESS**.
- Suite ciblée R120 : **154 passed, 0 failed, 1 avertissement de dépréciation non bloquant par version**.
- Chaîne Alembic validée jusqu'à `8e120e3a2026`, dont la migration E3 `customer_worker_heartbeats`.
- Assertions R120-F sur l'absence de privilèges du rôle client sur `customer_action_tokens`, `customer_email_outbox` et `customer_worker_heartbeats`.
- L'artefact développeur PG16 contient 303 fichiers Python et 126 fichiers de tests Python. L'archive est assainie ; seul `.env.example` est présent parmi les fichiers d'environnement. Aucun vrai secret, fichier de base locale, fichier de clé privée, sauvegarde ou cache interdit n'a été trouvé dans les noms de fichiers de l'archive.
- Une vérification locale complémentaire du paquet a exécuté les tests D6/E3 : **18 passed**. Cette vérification ne remplace pas la matrice CI PG16/18.
- Limites inchangées : pas de migration Neon, pas de déploiement hébergé, pas de fournisseur email réel, pas de connexion Alpaca configurée, aucun ordre Paper/Live envoyé et Live désactivé.

### Priorités corrigées

1. D6 : endpoint d'export authentifié, réauthentification, job asynchrone, téléchargement éphémère, rétention/purge contrôlée, KMS et approbation juridique.
2. E3/Phase 11 : supervision réelle du worker, identifiant d'instance orchestré, heartbeat pendant les appels longs, métriques persistantes, dashboards/alertes, rôle DB worker dédié, rotation des secrets et restauration hébergée.
3. R120-F : revue manuelle des routes/sorties, proxy/TLS réel, tests d'abus/charge/rollback et approbations sécurité/confidentialité.
4. Paper : après configuration des secrets par l'utilisateur, commencer par un smoke test strictement read-only ; aucun cycle d'ordre sans autorisation explicite.


## Addendum consolidé — R120 #160, 30 novembre 2026

Cet addendum remplace les références de validation précédentes pour le code actuellement vérifié. Le run #153 reste une preuve historique valable de la première intégration D6/E3 ; #158 et #160 confirment les corrections et contrôles supplémentaires.

- Commit source vérifié par le run #160 : `c0ae5d19590fe93d79d65c12065765a7867d075b`.
- [GitHub Actions R120 #160](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46531914394) : **SUCCESS PostgreSQL 16 et PostgreSQL 18**.
- Sur chaque version : **154 tests ciblés R120 réussis**, un avertissement non bloquant ; **23 contrats React/PWA + R114 réussis**.
- Alembic jusqu'à `8e120e3a2026`, contrôle RLS/grants/isolation tenant et absence d'accès du rôle client aux tables `customer_action_tokens`, `customer_email_outbox` et `customer_worker_heartbeats`.
- Sauvegarde/restauration complète du schéma sur PG16 et PG18 validée : #155 avait échoué sur un seuil de comptage `>=30` alors que 26 tables attendues étaient restaurées ; le seuil a été remplacé par une liste explicite des 26 tables. #158 puis #160 sont verts avec les assertions de données legacy, index heartbeat, grants et RLS conservées.
- Artefact PG16 du run #160 : 303 fichiers Python, dont 126 fichiers de tests dans `tests/`. Le paquet ne contient que `.env.example` parmi les fichiers d'environnement ; aucun fichier de base locale, clé privée, certificat, sauvegarde ou cache interdit détecté par le contrôle des noms de fichiers.
- Vérification locale indépendante sur l'artefact #160 : `compileall` réussi ; contrats frontend/PWA **23 passed** ; tests D6/E3 **18 passed**.
- [R119 #2](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46308194586), 29 novembre : **1 081 tests de régression réussis**, 205 subtests ; 14 tests d'intégration PostgreSQL, sauvegarde/restauration, `npm ci`, typecheck TypeScript, build Vite, build Docker et routes Portfolio Lab. Le test frontend historique périmé était exclu de cette suite et est désormais vérifié séparément par R120 #160.
- Inventaire AST R120 #160 : 73 routes, 26 candidats de modèles SQLAlchemy, 423 points de sortie externes candidats, 17 montages de routeur, 0 erreur de parsing. Ces candidats restent `MANUAL_REVIEW_REQUIRED` ; l'inventaire AST ne vaut pas audit complet.
- R120 #160 n'a pas déployé le service. Aucun accès/écriture Neon, aucun fournisseur email ou KMS réel, aucune connexion Alpaca, aucun ordre Paper/Live ; les drapeaux client restent désactivés et Live reste hors périmètre.

### Priorités corrigées après ces preuves

1. Revue manuelle R120-F de toutes les routes, modèles et sorties candidates, plus tests d'abus, charge, reverse proxy/TLS, cookies, CSRF, rollback et approbations sécurité/confidentialité.
2. E3/Phase 11 : superviseur de worker réel, heartbeat continu pendant opérations longues, métriques persistantes, dashboards/alertes, rôle DB worker dédié, rotation des secrets, sauvegarde externe et exercice de restauration hébergé.
3. D6 : réauthentification, endpoint authentifié, export asynchrone, téléchargement éphémère, registre de rétention/suppression, KMS et approbations juridiques.
4. Phase 12 : configuration des secrets Alpaca par l'utilisateur, validation read-only Paper d'abord ; aucun ordre sans autorisation explicite.


## Addendum R162 — correction de minimisation des données lifecycle

- [GitHub Actions R120 #162](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46533645699) : **SUCCESS PostgreSQL 16 et 18**.
- Les routes de vérification email et de finalisation de récupération ne renvoient plus l'UUID interne `user_id` ; elles renvoient seulement `{"ok":true}`.
- Les **8 tests D3-D5** passent dans chaque environnement PG16/18 ; la suite R120 complète reste à **154 passed, 1 warning non bloquant** par version.
- La sauvegarde/restauration du schéma complet et les assertions Alembic/RLS/grants restent vertes.
- Tests locaux complémentaires sur la source #160 : **138 passed, 1 skipped** sur les 15 fichiers R120 non dépendants d'un serveur PostgreSQL externe. Les tests RLS B2-E et runtime B2-F nécessitent explicitement les DSN PostgreSQL et ne sont donc pas comptés dans ce résultat local ; leur validation est assurée par les jobs PG16/18 de #162.
- Le finding UUID lifecycle est fermé au niveau du code et des tests. La revue manuelle des routes historiques, modèles et sorties, le reverse proxy/TLS réel et les approbations sécurité/confidentialité restent ouverts.


## Addendum R164 — heartbeat worker périodique et validation étendue

- [GitHub Actions R120 #164](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46534185764) : **SUCCESS PostgreSQL 16 et 18**.
- Le worker email rafraîchit désormais le heartbeat toutes les 30 secondes pendant un appel fournisseur bloquant ; le thread s'arrête à la fin de l'appel et ne journalise aucune donnée email ni exception brute.
- Le champ `last_started_at` reste stable pendant les pulses et ne change qu'à l'entrée dans l'état `running`.
- Tests E3 ciblés : **8 passed par version**.
- Suite R120 intégrée : **155 passed, 1 warning non bloquant par version**.
- Alembic jusqu'à `8e120e3a2026`, backup/restore complet, données legacy, index heartbeat, RLS et grants client vérifiés.
- La correction de minimisation lifecycle R162 reste incluse : aucun UUID interne `user_id` dans les réponses verify/reset.
- Vérification locale : **139 passed, 1 skipped** sur les 15 fichiers R120 ne nécessitant pas de DSN PostgreSQL externe. Les intégrations B2-E/B2-F restent validées dans la matrice PG16/18, pas dans ce test local sans base configurée.
- Reste ouvert : superviseur de processus réel, instance ID orchestrée, métriques persistantes, dashboard/alertes, rotation de secrets, KMS et restauration hébergée ; revue manuelle R120-F, proxy/TLS réel, D6 endpoint d'export et approbations de production.


## Addendum consolidé — R120 #268 / R165, 1 décembre 2026

- [GitHub Actions R120 #268](<https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46547421668>) : **SUCCESS sur PostgreSQL 16 et PostgreSQL 18**.
- Chaîne Alembic complète jusqu'à `9f120e3a2026`, avec migration du rôle worker, du registre D6 et des règles de transition outbox.
- Les deux versions valident le rôle `trader_customer_email_worker` non privilégié, les grants étroits, FORCE RLS et l'absence d'accès du rôle client aux tables de contrôle.
- Le probe worker confirme : transition directe `pending → sent` refusée ; claim avec nouveau token de bail accepté ; acquittement `sent` accepté ; lecture du résultat propre à l'instance autorisée ; résultat d'une autre instance masqué ; hashes de mots de passe et jetons d'action inaccessibles.
- La colonne technique `last_worker_id` est attribuée par le trigger, pas par le compte SQL worker. Elle donne une visibilité limitée aux résultats traités par cette instance ; la lecture de l'adresse email reste limitée au bail actif.
- Sauvegarde/restauration complète du schéma validée sur PG16 et PG18, y compris `last_worker_id`, ses contraintes/index, le trigger et le registre `customer_export_jobs`.
- Durcissement de l'hôte client : authentification client montée uniquement en mode `isolated`, chemins percent-encodés, traversées, doubles séparateurs et chemins ambigus rejetés.
- D6 : rejet récursif des champs sensibles même sous des variantes `apiKey`, `refreshToken`, `clientSecret`, `privateKey`, cookies, MFA, URL de base et jetons.
- Tests locaux sur l'artefact reconstruit : **169 passés, 1 ignoré** pour les fichiers R120 ne nécessitant pas de DSN PostgreSQL ; 27 tests D6 ciblés et 28 tests hôte/prévol ciblés passés. Les tests d'intégration PostgreSQL sont couverts par #268.
- Limites inchangées : aucun endpoint public d'export, KMS, stockage privé, téléchargement éphémère, purge physique ou fournisseur email réel ; aucun worker déployé ; aucun accès/écriture Neon ; aucune clé Alpaca configurée ; aucun ordre Paper/Live envoyé.


## Addendum Phase 11 — adaptateur d'arrêt supervisé, R120 #274 (1 décembre 2026)

- [GitHub Actions R120 #274](<https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46548508354>) : **SUCCESS PostgreSQL 16 et 18**, avec chaîne Alembic complète, rôle worker, trigger/RLS, sauvegarde/restauration complète et archive de revue.
- Nouveau module `customer_email_worker_supervisor.py` : exige un identifiant technique `TRADER_WORKER_INSTANCE_ID` fourni par l'orchestrateur ; aucun fallback depuis email, utilisateur ou PID.
- `SIGTERM` et `SIGINT` déclenchent un arrêt coopératif du worker ; les handlers précédents sont restaurés, y compris si l'installation partielle échoue.
- Tests ciblés D6/E5/E3 : **37 passed par version PostgreSQL** ; probe worker RLS positif/négatif toujours vert.
- Tests locaux R120 non dépendants d'un DSN PostgreSQL : **173 passed, 1 skipped**.
- Limite : l'adaptateur est du code validé, pas un superviseur hébergé. Aucun systemd/Kubernetes/Compose restart policy, fournisseur email, secret manager, dashboard ou alerte n'est déployé. L'identifiant doit être fourni par le futur orchestrateur.


## Addendum R166 — adaptateur de processus worker (1 décembre 2026)

- [R120 #274](<https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46548508354>) : SUCCESS PG16/PG18, y compris les migrations, le rôle worker, le probe RLS, la restauration complète et les tests runtime D6/E5/E3.
- L'adaptateur `customer_email_worker_supervisor.py` exige `TRADER_WORKER_INSTANCE_ID`, transforme SIGTERM/SIGINT en arrêt coopératif et restaure les handlers même si l'installation partielle échoue.
- Tests E5/D6/E3 : 37 réussis par version PostgreSQL ; suite locale R120 hors DSN externe : 173 réussis, 1 ignoré.
- Le superviseur externe, sa politique de redémarrage, les métriques persistantes et les alertes ne sont pas déployés. Aucun fournisseur email ni secret de production n'est configuré.


## Addendum R167 — correction de l'isolation des routes client et validation R120 #279 (1 décembre 2026)

- Commit source : `df45335453e501c9e28c8981f7098347984d4c67`, sur `ci/r120-saas-readiness`.
- [GitHub Actions R120 #279](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46551422417) : **SUCCESS PostgreSQL 16 et PostgreSQL 18**, 40 étapes terminées par matrice.
- Le contrôle de régression a révélé puis fermé un défaut réel : le montage de `create_customer_auth_router` dépend désormais à la fois de PostgreSQL et de `customer_host_auth_enabled(os.environ)`, donc du mode d'hôte `isolated`. L'activation de `TRADER_CUSTOMER_LIFECYCLE_ENABLED` sur un hôte partagé provoque désormais un `RuntimeError` au démarrage, avant le montage de ses routes.
- Contrat hôte/prévol : **31 tests réussis par version PostgreSQL**. Tests D6/E5/E3 et worker : **37 réussis par version**. Suite R120 locale sans DSN PostgreSQL externe : **169 réussis, 1 avertissement non bloquant** par matrice.
- Les deux versions ont validé la chaîne Alembic jusqu'à `9f120e3a2026`, le rôle worker restreint, FORCE RLS/grants, le probe worker, le smoke test du runtime client, l'isolation HTTP à deux tenants et la sauvegarde/restauration complète.
- Inventaire recalculé : **314 fichiers Python analysés**, **73 routes candidates**, **17 montages de routeur** (dont les deux montages des scripts de smoke/isolation), **27 candidats de modèles SQLAlchemy**, **426 points de sortie externes candidats**, **0 erreur AST**. Ces nombres remplacent les totaux plus anciens de 26 modèles / 423 sorties pour l'état R279.
- Les artefacts PG16 et PG18 contiennent chacun **557 fichiers** et **129 modules de tests Python**. Les sommes SHA-256 des tarballs diffèrent à cause des métadonnées de fabrication ; la comparaison après extraction a confirmé que les **557 fichiers ont un contenu identique** entre les deux artefacts.
- Vérification complémentaire de l'archive : compilation Python complète réussie ; aucun fichier `.env` réel ni clé/certificat privé (`.pem`, `.key`, `.p12`, `.pfx`, `.crt`) ; aucun motif de secret à haute confiance détecté dans le scan ciblé. `.env.example` garde API client, lifecycle et livraison email à `false`. Compose référence uniquement l'URL Alpaca Paper ; aucune URL Alpaca Live.
- Garde-fous inchangés : PR #1 reste ouverte en brouillon et non fusionnée ; `main` est resté au SHA `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`. Aucune écriture Neon, aucun déploiement, aucun fournisseur email réel, aucune clé Alpaca réelle et aucun ordre Paper/Live n'ont été utilisés.

**Travail restant, sans requalifier les validations CI en production :** revue manuelle des 73 routes, 27 modèles candidats et 426 sorties ; test reverse proxy/TLS/CORS/CSRF sur environnement réel ; déploiement d'un superviseur de worker avec métriques, dashboards et alertes ; fournisseur email et secret manager ; KMS/stockage privé/téléchargement éphémère/purge D6 ; configuration utilisateur des clés Alpaca puis smoke test Paper strictement read-only. Live reste hors périmètre.


## Addendum R168 — worker email opt-in / Compose, R120 #280 (1 décembre 2026)

- Commit vérifié : `9409ae9e16fc262d3ff7e3ea3e6f311f7b16f223` sur `ci/r120-saas-readiness`.
- [GitHub Actions R120 #280](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46552837217) : **SUCCESS PostgreSQL 16 et PostgreSQL 18** ; les deux jobs ont terminé toutes leurs étapes.
- Le lot ajoute un point d'entrée de worker email opt-in, un probe de santé basé sur le heartbeat et un service Compose activable uniquement via le profil `customer-worker`. Le worker refuse les DSN qui n'utilisent pas le rôle PostgreSQL dédié `trader_customer_email_worker`, exige une fabrique fournisseur explicite et une clé AES configurée ; aucun fournisseur réel ni secret n'est inclus.
- La CI a exécuté les tests ciblés du point d'entrée/runtime/heartbeat/export, validé la chaîne Alembic complète sur chaque version PostgreSQL, effectué la sauvegarde/restauration du schéma, contrôlé l'inventaire et vérifié le contrat `.env.example`/Compose.
- Artefacts de source complète : PG16 ID `15442790294` (SHA-256 `875d850b9bc84c023744da1e7f50a6ee6db4bdcbd055c6d40c0adf5edde60ab5`) ; PG18 ID `15442775710` (SHA-256 `fa22d1361ed5153a6778b6a02390ba08cc7863cb31a243f0a8e162cb5adb0495`).
- Portée réelle : le service Compose est seulement préparé et testé en CI ; aucun conteneur worker n'a été déployé. Le rendu de configuration Docker Compose avec le CLI n'a pas été exécuté dans ce runner. Le fournisseur email, les secrets, le KMS, le monitoring hébergé et les alertes restent à configurer/déployer.
- Garde-fous inchangés : PR #1 ouverte, en brouillon et non fusionnée ; aucune modification de `main`, aucune migration/écriture Neon, aucun déploiement, aucune clé Alpaca réelle et aucun ordre Paper/Live.

**Conclusion de statut :** R280 ferme le manque de point d'entrée et de service Compose opt-in du worker email, mais ne ferme pas la mise en production de la phase 11. Les validations PostgreSQL CI ne constituent pas une validation de base hébergée ni une autorisation de production.


## Addendum R169 — audit du worker, contrat fournisseur et état Neon (1 décembre 2026)

### Finding et correction du contrat d'envoi

La revue manuelle du worker R280 a identifié un risque de durée d'appel : `provider.send()` ne recevait aucun timeout et l'interface ne vérifiait pas que l'adaptateur déclarait l'idempotence fournisseur. Le bail outbox par défaut est de 120 secondes ; le heartbeat périodique maintient la liveness du processus, mais ne prolonge pas le bail d'un message. Un adaptateur bloqué pouvait donc dépasser le bail et permettre à un autre worker de reprendre le message.

Correction préparée sur `ci/r120-saas-readiness` :
- le contrat `CustomerEmailProvider` exige maintenant `supports_idempotency is True` et une méthode synchrone `send(..., idempotency_key, timeout_seconds)` ;
- le timeout transmis par défaut est de 60 secondes et est validé comme strictement inférieur au bail (120 secondes par défaut) ;
- l'entrypoint refuse les adaptateurs sans déclaration d'idempotence ou sans paramètre timeout explicite ;
- tests négatifs ajoutés pour les adaptateurs sans idempotence et sans timeout, plus contrôle de la relation timeout/bail.

Preuve locale sur l'artefact source complet R280 : compilation Python et **41 tests ciblés réussis** (entrypoint, D3-D5, E3, E5). Une exécution locale de toute la suite `tests/` a atteint environ 50 % avant expiration du délai de 120 secondes ; aucun résultat complet n'en est déduit.

Commits : patch `6d030d9d080dfee26a0b2934bc5e70ad55501e07` ; mise à jour workflow `61df084c14cb066a8b28703c340c5614fe21e10a`. Le workflow a été étendu pour appliquer le patch après l'installation du payload et exécuter les tests D3-D5. **La CI PostgreSQL 16/18 de ce correctif reste à confirmer** : aucun nouveau run ni status check n'est encore remonté par le connecteur. La déclaration `supports_idempotency` reste une attestation de l'adaptateur ; la revue du fournisseur réel devra vérifier qu'il respecte effectivement le timeout et l'idempotency key.

### Neon — inspection et environnement de validation

Inspection strictement en lecture seule des bases `trader_pro_test` :

| Environnement | PostgreSQL | Alembic | Tables publiques | Tables RLS / FORCE RLS |
|---|---:|---|---:|---:|
| Projet CI `trader-pro-ci-validation-2026-11-26`, branche `ci-validation` | 18.7 | `f19a6c3d8b42` | 17 | 0 / 0 |
| Projet `Trader pro`, branche `trader-pro-r100-validation` | 18.7 | `f19a6c3d8b42` | 17 | 0 / 0 |
| Projet `Trader pro`, branche `production` | 18.7 | `f19a6c3d8b42` | 17 | 0 / 0 |

Ces trois environnements n'ont donc pas encore les migrations SaaS R120. Aucun schéma, aucune donnée et aucune version Alembic n'ont été modifiés pendant l'inspection.

- Une branche isolée `trader-pro-r120-saas-validation` a été créée dans le projet Neon CI, enfant de `ci-validation`. Un endpoint de test à 0,25 CU a été créé pour une seule lecture de contrôle, puis suspendu immédiatement ; aucun endpoint n'est actuellement actif et aucune migration n'a été appliquée.
- La tentative de protéger la branche Neon `production` a été refusée par le plan Free (quota maximal de branches protégées). Aucun changement de protection n'a été appliqué.
- L'exécution directe d'Alembic depuis l'environnement de travail n'est pas encore possible : le driver PostgreSQL Python manque et l'installation de dépendances externes est bloquée par l'absence de réseau. Ne pas remplacer Alembic par une exécution SQL manuelle non équivalente.

### Garde-fous et suites

- Neon `production` reste intacte ; la branche de validation Neon est séparée et sans compute.
- Aucune migration R120 n'a été exécutée sur Neon ; aucune modification de production ou de `main` ; aucun ordre Paper/Live.
- Suite immédiate : obtenir une exécution CI du correctif R169 ; vérifier l'adaptateur fournisseur réel avant toute activation ; organiser l'exécution Alembic sur la branche Neon isolée avec un runner disposant du driver PostgreSQL et du code exact du dépôt ; puis comparer schéma, RLS/grants et sauvegarde/restauration. Ne jamais promouvoir cette branche vers Neon production sans revue indépendante et approbation explicite.


## Addendum R170 — revue des routes, correctif HTTPS et reprise des validations (1 décembre 2026)

- Correction de sécurité réelle : POST /api/login legacy n'imposait pas HTTPS avant réception du mot de passe. Le contrôle security.is_https(request) est maintenant exécuté en premier ; une requête HTTP est rejetée avant throttling/authentification. Patch ci/patches/r120-legacy-login-https.patch (commit bed400806702d2db1d641009f7fc3ba917e98c34).
- Le workflow r120-saas-inventory.yml applique le patch et lance les 9 tests auth. Commit workflow fbaf8d9ad92187938f5c89134daca6f943acbe03.
- Autre défaut CI corrigé : suppression d'un guillemet surnuméraire à la fin de la commande pytest du worker ; commit 8683af20f6a81ca4a5e2975a1451c84cee80624c.
- Inventaire de première passe : 68 routes HTTP explicites dans app.py et routers/*.py (41 GET, 27 POST). Les routes métier et les routes client/opérateur ont été recoupées avec leurs gardes, limites de débit, sessions/CSRF/RLS et allowlists de réponse. Voir ci/R120-C-ROUTE-SECURITY-REVIEW.md.
- Résultats locaux : 9 tests auth ; 75 tests ciblés auth, opérateur, customer auth/API, host isolation, Paper scope et contrat frontend — tous réussis. Cela ne remplace pas le run CI PostgreSQL 16/18.
- État CI : le connecteur GitHub disponible ne liste que les runs déclenchés par pull request pour fetch_commit_workflow_runs ; l'absence de résultat n'établit donc pas l'absence de runs déclenchés par push. Aucun statut CI PG16/18 n'est présenté comme validé ici.
- Limites confirmées : pas d'adaptateur fournisseur email réel, pas de test du reverse proxy/TLS, CSP encore avec unsafe-inline, migrations Neon R120 toujours non appliquées ; branche Neon de validation isolée sans compute actif.
- Garde-fous inchangés : PR #1 non fusionnée ; main intact ; aucune migration Neon production, aucun déploiement, aucune clé Alpaca ni ordre Paper/Live.


## Addendum R171 — prévention de l'expiration des leases en lot (1 décembre 2026)

- Deuxième finding manuel du worker : il réclamait jusqu'à 10 emails avec des leases de 120 secondes, puis les envoyait en série. Les messages en attente consommaient donc leur lease avant même le début de leur appel fournisseur ; un worker concurrent pouvait les reprendre.
- Correction : claims unitaires successifs, chaque message étant réclamé immédiatement avant son envoi. Le lot reste borné, mais aucun ensemble de leases n'est ouvert en parallèle. Le timeout fournisseur reste borné à 60 secondes sous un lease par défaut de 120 secondes.
- Régression ajoutée : test_worker_claims_each_message_only_when_ready_to_send vérifie qu'un seul message est in_progress pendant chaque appel fournisseur.
- Patch : ci/patches/r120-worker-sequential-lease-claims.patch ; commits de dépôt/correction du contexte : 1615b9e69ba2837e3f007736eac6b07d07a52b85 et f06eb18ecba7771835a63d2173e0da67ef1b9e61. Workflow intégrant le patch : 6600486073fcf1178a86f72ccc81716da6ebb3b1.
- Validation locale combinée sur source R280 reconstruite, avec contrat timeout/idempotence, claims séquentiels et correctif HTTPS login : **117 tests ciblés réussis** ; compilation Python réussie. Pas de validation CI PostgreSQL 16/18 revendiquée.
- Revue détaillée : ci/R120-WORKER-REVIEW-2026-12-01.md. Aucun adaptateur fournisseur réel n'a été trouvé/configuré ; sa déclaration d'idempotence et son timeout doivent encore être audités et testés en réel avant activation.
- Neon : la branche trader-pro-r120-saas-validation reste séparée, sans compute actif et sans migration. Le runner Alembic online demeure le blocage technique ; ne pas substituer une exécution SQL manuelle à la chaîne de migrations.
- Garde-fous inchangés : main et Neon production intacts ; PR #1 non fusionnée ; aucun déploiement, aucune clé Alpaca et aucun ordre Paper/Live.


## Addendum R172 — runner Alembic online verrouillé sur Neon validation (1 décembre 2026)

- Le blocage du driver PostgreSQL local n'est pas contourné par du SQL manuel. Un runner Python dédié a été ajouté : ci/neon_r120_online_migration.py (commit 067f98bd2050d9d800131e6cff439f4394622df3).
- Le runner est strictement épinglé à l'hôte direct de l'endpoint Neon ep-wild-wildflower-bh8owxcl, à la base trader_pro_test, PostgreSQL majeur 18, à la révision initiale f19a6c3d8b42, à 17 tables publiques et à 0 table RLS avant migration. Il exécute ensuite la chaîne Alembic online jusqu'à 9f120e3a2026 et vérifie FORCE RLS sur les 14 tables attendues.
- Runbook ajouté : ci/NEON-R120-VALIDATION-RUNBOOK.md (commit f482756b969b089aad8b40075b000af4e9b23bd2). La chaîne de connexion doit être fournie localement par l'utilisateur dans TRADER_PRO_R120_VALIDATION_DATABASE_URL ; elle n'est pas dans GitHub ni dans le dépôt.
- **Aucune migration n'a encore été exécutée** : le runner est préparé, mais il manque la chaîne de connexion de l'endpoint isolé dans l'environnement d'exécution. Neon production n'est pas ciblée et reste intacte.
- CI : les derniers commits workflow intègrent le correctif HTTPS login et le correctif de leases worker. Le connecteur GitHub disponible ne permet pas de lister les runs push et n'expose pas de dispatch workflow ; aucun statut PG16/PG18 n'est revendiqué sans preuve lisible.
- Validation locale combinée : **117 tests ciblés réussis**, compilation Python réussie. Les résultats restent locaux tant qu'un run GitHub Actions PG16/PG18 n'a pas été récupéré.
- Garde-fous inchangés : branche ci/r120-saas-readiness uniquement ; main et PR #1 non fusionnés ; aucune migration Neon production, aucun déploiement, aucune clé Alpaca et aucun ordre Paper/Live.


## Addendum R173 — monitoring worker protégé et nouvelle passe de tests (1 décembre 2026)

- Ajout de GET /api/operator/workers, accessible uniquement avec l'authentification opérateur complète. L'endpoint renvoie les heartbeats PII-free, fraîcheur, stale flags, compteurs et codes d'erreur allowlistés ; aucun contenu email/secret n'est exposé. Si la base ou le lecteur manque, réponse 503 générique.
- Patch : ci/patches/r120-operator-worker-health.patch, commit 77261291e0a480e6b25b9a61a66298c2ff7e17e6. Workflow mis à jour : commit 96e3c9e910a194d351e4174a228851b1e0d76a09.
- Inventaire de première passe : 69 routes HTTP explicites après ajout de la route opérateur (68 précédentes + 1). Tests locaux combinés : **119 passed** ; compilation Python réussie.
- Limites : endpoint API préparé mais aucun dashboard graphique, alerting hébergé, worker ou fournisseur email déployé ; aucune validation CI PG16/18 récupérée.
- La revue de route et la revue worker sont détaillées dans ci/R120-C-ROUTE-SECURITY-REVIEW.md et ci/R120-WORKER-REVIEW-2026-12-01.md.
- Garde-fous inchangés : main/production Neon intacts ; aucune migration Neon exécutée ; PR #1 non fusionnée ; aucun déploiement et aucun ordre Paper/Live.


## Addendum R174 — runner Neon durci et CI relancée par les bons chemins (1 décembre 2026)

- Le runner Alembic vérifie maintenant aussi le répertoire source reconstruit : alembic.ini, alembic/env.py, migration B2-C et migration de tête R120 doivent être présents. La racine source est injectée dans sys.path avant l'appel Alembic ; cela évite de tenter d'exécuter depuis la racine du dépôt, qui ne contient pas directement le projet reconstruit.
- Tests de garde du runner : refus d'un hôte non autorisé, d'une autre base, d'un driver non PostgreSQL, d'une DSN absente et d'un répertoire source incomplet. Les 5 tests de garde sont intégrés au workflow.
- Le filtre de chemins du workflow inclut maintenant ci/neon_r120_online_migration.py, ci/tests/** et le runbook Neon, afin que les modifications de ce runner déclenchent bien la matrice R120.
- Validation locale finale combinée : **124 passed** en 14,84 s, compilation Python réussie. Cela regroupe les tests auth/opérateur, customer auth/API/host isolation, worker timeout/leases/heartbeat/runtime, contrat frontend et garde-fous du runner.
- Commits récents : runner source-root 0d68a3853e9296eb50a015f3cb523f827ce196a6, garde source-root c21b92ff9095f2eb6c55e2942c2e13403f01fe8e, runbook a081eefb790e45c6fbd4a9b0c57fbf5b44d1dbbe, complétude chaîne Alembic 84a9fbb3c2e9ed638be11659b4cb1b316c6d7b3d, filtre workflow 2f084b6b297ded546cdc08ab8e37e2f009f41389.
- Le push sur ci/r120-saas-readiness est configuré pour déclencher la matrice PG16/PG18 ; l'interface d'intégration disponible ne permet toujours pas de lire les runs déclenchés par push. Aucun résultat CI n'est donc revendiqué.
- Le runner Neon est préparé, mais **aucune migration n'a été exécutée** : il faut fournir localement la DSN de l'endpoint isolé et le répertoire source R280 reconstruit. Neon production reste intacte.


## Addendum R175 — séparation host client / monitoring opérateur (1 décembre 2026)

- Le chemin /api/operator/workers est désormais explicitement testé comme interdit sur le host client isolé. Le endpoint de monitoring ne peut être servi que par le trust domain opérateur ; l'allowlist client reste limitée aux surfaces customer-auth, lifecycle, customer API, health et PWA statique.
- Le patch opérateur inclut cette régression : commit 25476958804b00b435f81ea2f424cf961afd580f. Le workflow exécute désormais aussi tests/test_r120_customer_host_boundary.py ; commit a30b66f2ed7426f884541e788a1b05c34a8dd320.
- Rejeu local exact des patches sur la source R280 : **124 tests réussis** ; compilation Python réussie.
- Le workflow a également été modifié pour déclencher la matrice lorsque le runner Neon et ses tests changent (commit 2f084b6b297ded546cdc08ab8e37e2f009f41389). Le dernier commit a30b... sur le workflow doit déclencher une nouvelle exécution push ; le connecteur ne permet pas de lire ces runs push.


## Addendum R176 — métriques de file email dans le monitoring opérateur (1 décembre 2026)

- Le endpoint GET /api/operator/workers retourne maintenant les heartbeats et les métriques agrégées de l'outbox : pending, in_progress, sent, dead_letter, due_pending, expired_lease et âge du plus ancien pending.
- Les métriques ne contiennent aucune adresse, aucun user_id, aucun payload, jeton, clé ou exception brute. Test ajouté pour vérifier l'absence de PII et détecter un lease expiré.
- Patch : ci/patches/r120-email-outbox-health.patch, commit 00292802ec811282b251ce2ea552466cfa510f15. Workflow mis à jour : commit c15826f401557b2aefaf74b76307603d449e8199.
- Rejeu local exact des patches : **125 tests ciblés réussis** en 14,67 s ; compilation Python réussie.
- Le workflow modifié est déclenché sur push via le chemin .github/workflows et ci/patches ; le connecteur ne permet toujours pas de consulter les runs push. Aucun succès PG16/18 post-R280 n'est revendiqué.
- Aucun worker ni fournisseur email réel n'est activé ; aucun déploiement, migration Neon ou ordre Paper/Live.


## Addendum R177 — contre-validation locale indépendante des correctifs R169–R176 (1 décembre 2026)

### Résultats effectivement rejoués

- Source : artefact complet R120 #280 reconstruit localement, avec le contrat timeout/idempotence, claims unitaires, HTTPS login, endpoint opérateur et métriques outbox appliqués.
- Compilation Python des modules modifiés (app, outbox, worker, entrypoint, probe, routeurs auth/opérateur et tests) : **réussie**.
- Suite ciblée élargie : **161 passed, 1 deselected** en 14,82 s. Le test écarté est le test d'intégration B2-F qui exige DATABASE_URL et TRADER_CUSTOMER_DATABASE_URL PostgreSQL réels ; il n'est pas compté comme succès.
- Tests de garde du runner Neon (hôte/base/driver interdits, DSN absente, source reconstruite absente) : **5 passed** en 0,29 s.
- Total des tests locaux applicables rejoués dans cette passe : **166 passed, 1 deselected**, répartis en deux commandes ; ce n'est pas un run PostgreSQL 16/18 GitHub Actions.

### Limites vérifiées

- Aucun statut CI post-R280 accessible par le connecteur : son action fetch_commit_workflow_runs ne retourne que les runs déclenchés par pull request, pas les runs push. Le workflow est configuré pour déclencher sur push de la branche ci/r120-saas-readiness et inclut les patches et tests de garde.
- Le build frontend n'a pas été rejoué : npm ci --offline a échoué car le cache local ne contient pas le tarball npm yallist@3.1.1 ; aucun changement frontend n'a été poussé dans cette passe.
- Le test d'intégration B2-F PostgreSQL n'a pas été exécuté, faute de deux DSN de base disponibles dans l'environnement local.
- Le runner Neon est couvert par ses cinq tests de refus, mais la migration en ligne n'est pas exécutée. Elle attend la DSN de l'endpoint isolé et la source R280 reconstruite. La branche de validation Neon est toujours idle, 0 octet écrit, compute 0 seconde depuis sa création.

### Garde-fous

PR #1 ouverte, en brouillon et non fusionnée ; branche ci/r120-saas-readiness uniquement ; main et Neon production inchangés ; aucune migration, aucun déploiement, aucun fournisseur email réel, aucune clé Alpaca et aucun ordre Paper/Live.


## Addendum R178 — runner Neon strictement TLS + psycopg3 (1 décembre 2026)

- Revue du runner : il acceptait encore `postgresql://` sans driver explicite, ce qui sélectionne psycopg2 par défaut alors que le projet installe psycopg 3. Il acceptait aussi une DSN sans `sslmode` explicite.
- Correction : driver exigé `postgresql+psycopg` et TLS exigé via `sslmode=require` ou `sslmode=verify-full`. Les URLs avec driver implicite et les connexions sans TLS sont refusées avant toute tentative de connexion.
- Régressions ajoutées : refus du driver implicite psycopg2 et du DSN sans TLS ; fixture source-root ajustée pour respecter le contrat TLS. Commits runner/tests/runbook : ce89ade5d249f0b8adb69a7a3815937ed476b00d, 38e446a264d24c552d66bf95ceb9da5803f7b1f0, 7f19a4db97512f84f8bce4d0bf05edca87b16575, f974850f6a990cc8d83ab1416e185eaf8c7116bc.
- Validation locale combinée rejouée : **168 passed, 1 deselected** en 14,25 s. Le test écarté est le test d'intégration B2-F nécessitant les deux DSN PostgreSQL réelles. Compilation Python des modules modifiés et du runner réussie.
- Les sept tests de garde Neon couvrent maintenant : hôte non autorisé, base non autorisée, SQLite, driver implicite, absence de TLS, DSN absente et répertoire source incomplet.
- Aucun accès Neon n'a été tenté pendant ces tests. Branche de validation toujours idle ; aucune migration, aucun changement de production. Le workflow push doit valider ces derniers commits sur PG16/18 ; les statuts push restent non consultables via le connecteur GitHub actuel.


## Addendum R179 — tentative de suite globale et limites d'exécution locale (1 décembre 2026)

- La collecte pytest complète détecte **1 297 tests**.
- Une exécution de `pytest -q tests` a été tentée avec une limite de 300 secondes ; elle s'est arrêtée vers 50 % sans produire de rapport final. Une seconde exécution verbeuse limitée à 120 secondes s'est arrêtée vers 55 %, sans assertion en échec visible au point d'interruption. Ce n'est donc ni un succès ni un échec fonctionnel complet ; la cause du ralentissement cumulatif reste à isoler.
- Le fichier `tests/test_postgres_backup_script_contract.py` passe isolément : **9 passed** en 14,34 s. Le test d'intégration PostgreSQL destructive est explicitement opt-in et exige une base locale jetable ; il n'a pas été activé.
- La validation ciblée R178 reste la preuve locale exploitable : **168 passed, 1 deselected** (dont 7 tests de garde Neon), compilation Python réussie. La matrice CI PostgreSQL 16/18 reste la preuve nécessaire pour la chaîne complète.
- Prochaine action qualité : partitionner la suite par modules/familles, identifier le segment qui provoque le ralentissement global, puis réexécuter la suite en lots sans activer de base destructive.


## Addendum R180 — validation de l'interface intégrée à la matrice R120 (1 décembre 2026)

- Le workflow R120 reconstruisait le frontend et exécutait les tests de contrat Python, mais ne rejouait pas le typecheck TypeScript ni le build de production dans cette matrice. L'absence de cache npm local empêchait aussi une validation locale complète dans cette session.
- Ajout de Node.js 22 via actions/setup-node@v4, puis `npm ci --no-audit --no-fund`, `npm run typecheck` et `npm run build` dans le répertoire frontend reconstruit.
- Le build frontend s'exécutera dans les deux branches de matrice PostgreSQL 16 et 18 ; aucun code frontend n'a été modifié. Commit workflow : 8c54d08972cb2fee3104d8911c8fdefdc858c6f6.
- La validation locale R178 demeure **168 passed, 1 deselected**. Le test frontend local de build n'a pas été possible car le cache npm est incomplet et l'environnement local n'a pas d'accès réseau au registre npm.
- La suite globale reste à partitionner : 710 tests des 70 premiers modules ont passé dans un shard local ; les tests PG opt-in sont ignorés faute de DB jetable ; certains groupes suivants ont été validés séparément. Pas de résultat global 1 297 tests revendiqué.
- Le workflow push doit maintenant exécuter le build frontend et les correctifs R169–R180 sur PG16/18. Les statuts push restent non consultables via le connecteur GitHub actuel.



## Addendum R181 — contrôle de l'interface opérateur et garde-fous risque/backtest (1 décembre 2026)

- Run GitHub Actions R120 **#317**, commit `969943c8670bf7dc23e2866c1acf286524effe95` : succès complet sur PostgreSQL 16, 18 et 19. PostgreSQL 19 est une voie expérimentale CI, pas une cible Neon.
- Le composant React `OperatorWorkerMonitor` est intégré au panneau Santé système : authentification opérateur Basic + TOTP, HTTPS obligatoire, requête même origine, cache désactivé, secrets effacés en mémoire après requête, aucune donnée destinataire et aucun accès de modification. Le backend expose uniquement un état agrégé en lecture seule.
- Correction Phase 9 : le cooldown de réentrée protège maintenant les sorties stop-loss/trailing stop, pas les take-profit ; l'ordre de priorité stop intrabar reste conservateur.
- Correction de risque institutionnel : les limites VaR/CVaR/stress/corrélation/effective-N exigent désormais la preuve d'alignement exact des horodatages de séance ; les historiques legacy non certifiables ne peuvent plus autoriser un ordre soumis à ces limites.
- La matrice a appliqué le patch UI, le correctif Phase 9, le garde-fou de risque, le typecheck/build React/PWA, la chaîne Alembic et le cycle backup/restore sur les trois versions.
- Précision environnement : le canari React 19.3.1 / Vite 8.4 / TypeScript 7 / Lucide 1.84 a alors tourné sous Node **22.23.5**. Il n'est pas présenté comme un test Node 26.

## Addendum R182 — intégrité chronologique des fills et contrats quantitatifs (1 décembre 2026)

- Run GitHub Actions R120 **#320**, commit `6a760ba7649a935034829413ab1dedac55edf90e` : succès complet PostgreSQL 16, 18 et 19.
- La réconciliation refuse maintenant les timestamps de fills absents, naïfs ou sans offset. Le ledger ne fabrique plus un instant UTC à partir d'une heure locale indéterminée.
- `record_fill` exige une date explicite timezone-aware, normalisée UTC ; un rejeu du même identifiant de fill doit aussi correspondre au même instant d'exécution. Pour SQLite uniquement, le fuseau est restauré à la frontière de lecture pour comparer une valeur qui a été normalisée UTC avant stockage.
- Le sizing, l'ATR et le TCA refusent les booléens en entrée numérique. Régressions sur `test_order_repository.py`, `test_reconciliation.py` et `test_quant_sizing.py`.
- Validation locale sur l'archive complète de CI R317, après application exacte du patch : **101 tests passés et 15 sous-tests passés**, compilation Python réussie.
- R320 a appliqué et testé le correctif sur les trois voies PostgreSQL. Le typecheck/build React/PWA standard et le canari de stack moderne ont aussi réussi.
- Aucun ordre broker réel n'a été émis ; aucun fournisseur email réel n'a été activé.

## Addendum R183 — suite complète partitionnée (1 décembre 2026)

- Collecte sur la source exacte R317 : **1 312 tests** répartis dans 131 modules.
- Exécution locale par 4 lots de modules : **1 292 passés**, **15 ignorés**, **1 désélectionné**, et **207 sous-tests passés**. Les 4 tests RLS nécessitant une base PostgreSQL et un rôle runtime dédié sont volontairement exclus du total local ; ils sont exercés par la matrice R120. Le test B2-F à deux DSN est également désélectionné localement.
- Cette mesure est distincte des tentatives monolithiques précédentes qui ralentissaient vers la moitié de la suite. La suite locale sharded est exploitable, mais ne remplace pas l'exécution CI PostgreSQL dédiée.

## Addendum R184 — canari Node 26 explicite en cours de validation (1 décembre 2026)

- R320 avait validé React 19.3.1, Vite 8.4.0, TypeScript 7.0.2, `@vitejs/plugin-react` 6.3.0 et Lucide 1.84.0 sous Node 22.23.5.
- Le workflow a été corrigé pour installer explicitement Node **26.14.0** avant le canari moderne, puis vérifier que le runtime majeur vaut 26. Le résultat de cette nouvelle exécution GitHub Actions doit être vérifié avant de déclarer ce canari Node 26 vert.
- Le manifest et le lockfile de production restent inchangés par ce canari isolé.
- Les migrations Neon restent non exécutées ; la branche `trader-pro-r120-saas-validation` conserve zéro octet écrit. PR #1 reste ouverte en brouillon, aucun merge ni déploiement.



## Addendum R185 — canari moderne réellement exécuté sous Node 26 (1 décembre 2026)

- Run GitHub Actions R120 **#321**, commit `b13cfcacd7ec82b0214a1ab0728735c535c65696` : succès complet sur PostgreSQL 16, 18 et 19.
- La voie PostgreSQL 18 installe explicitement Node **26.14.0**, vérifie le runtime majeur 26, puis exécute le canari React 19.3.1 / React DOM 19.3.1 / Vite 8.4.0 / TypeScript 7.0.2 / `@vitejs/plugin-react` 6.3.0 / Lucide 1.84.0. Setup, assertion runtime, typecheck et build : succès.
- La compilation standard de l'application reste séparée et réussit sur Node 22.23.5 sur les trois voies. Les fichiers `package.json` et `package-lock.json` de production n'ont pas été remplacés par le canari.
- Cet addendum confirme la correction de précision R184 : le premier canari R320 était sous Node 22.23.5 ; le canari Node 26 est validé uniquement à partir de R321.
- PR #1 reste ouverte en brouillon. Aucune migration Neon, aucun déploiement, aucun fournisseur réel ni ordre Paper/Live.


## Addendum R186 — runner Neon idempotent et migration optionnelle secret-gated (1 décembre 2026)

- GitHub Actions R120 **#325**, commit `da9a5c2de21da2a7282f66160c02a2d2d26e7231` : succès complet PostgreSQL 16, 18 et 19. Alembic, contrôles tenant/RLS, tests, frontend, sauvegarde/restauration et inventaire ont terminé sans échec.
- Les 9 tests de garde du runner Neon passent dans les lanes CI. Le runner accepte maintenant deux états uniquement : baseline exacte `f19a6c3d8b42` (migration online vers `9f120e3a2026`) ou tête déjà présente avec contrôle positif des 14 tables attendues en RLS + FORCE RLS. Un état intermédiaire/inconnu ou un postflight incomplet est refusé. Un rerun correct à la tête ne réapplique pas Alembic.
- Le workflow expose une migration facultative seulement en lane PostgreSQL 18 et uniquement avec le secret de dépôt `TRADER_PRO_R120_VALIDATION_DATABASE_URL`. Le run #325 confirme dans ses logs que le secret n'est pas configuré ; l'étape a donc quitté proprement sans connexion ni migration. Aucun secret n'a été demandé dans le chat ou écrit dans le dépôt.
- Neon `trader-pro-r120-saas-validation` (branche `br-long-darkness-bh7m4yby`, parent `ci-validation`) reste `ready`, **0 octet écrit**, aucune migration R120 appliquée. La branche production et `main` n'ont pas été modifiées.
- Pour autoriser la migration sur cette seule branche, le propriétaire doit ajouter le secret GitHub `TRADER_PRO_R120_VALIDATION_DATABASE_URL` depuis Settings → Secrets and variables → Actions, avec la DSN directe de la branche de validation, driver `postgresql+psycopg`, `sslmode=require` ou `verify-full`, base `trader_pro_test`. Ne pas coller la valeur dans la conversation et ne pas utiliser l'endpoint de production. Tant que ce secret manque, le workflow n'essaie rien.
- La revue ciblée du nouvel endpoint GET `/api/operator/workers` est ajoutée au document de sécurité : HTTPS, Basic + TOTP, rate-limit persistant, lecture seule, erreurs 503 génériques, compteurs d'outbox agrégés sans utilisateurs/destinataires/payloads, et blocage explicite sur l'hôte client. L'audit général des routes/modèles/sorties demeure ouvert.
- PR #1 reste ouverte en brouillon/non fusionnée, base `main`. Aucun déploiement, email réel, ordre Paper/Live ou activation SaaS.

## Addendum R280/R325 — reprise vérifiée au 1 décembre 2026

Cette mise à jour complète les addenda R186 précédents. La branche de continuation reste `ci/r120-saas-readiness`; les validations R113 restent sur leur branche distincte et ne sont pas fusionnées.

### Preuves de livraison plus récentes

- R120 #280 : **SUCCESS PostgreSQL 16 et 18**, 41 étapes par matrice ; artefacts PG16/PG18 identiques. L'artefact source PG18 #280 (`15442775710`) a été téléchargé et contrôlé : archive complète SHA-256 `6f3ab02dfe308e234148db616399cf0757f4cd4c6762e82651f6dfaa5c54a02a`.
- R120 #325 : **SUCCESS PostgreSQL 16, 18 et 19** ; reconstruction, migrations CI, assertions tenant/RLS, sauvegarde/restauration, inventaire et frontend validés. PostgreSQL 19 reste un canari expérimental, jamais une cible Neon.
- Le workflow R120 comprend les correctifs post-R280 (R169–R186), les tests du runner Neon, la vérification d'isolation de l'hôte client, le build TypeScript/Vite et le canari Node 26.14.0.
- R183 : suite locale partitionnée sur la source correspondante, 1 292 passés, 15 ignorés, 1 désélectionné, 207 sous-tests passés ; les tests exigeant un rôle PostgreSQL runtime dédié restent exercés dans les lanes CI.
- L'artefact #280 inspecté contient 560 entrées, 317 fichiers Python, 131 modules de tests ; compilation Python complète réussie. Inventaire AST : 73 routes, 27 candidats de modèles SQLAlchemy, 427 sorties externes candidates, 17 montages, 0 erreur AST. Ces candidats restent soumis à revue manuelle.

### Neon — vérification en lecture seule du 1 décembre

- Projet isolé : `trader-pro-ci-validation-2026-11-26`, branche `trader-pro-r120-saas-validation` (`br-long-darkness-bh7m4yby`), parent `ci-validation`.
- État observé : READY, PostgreSQL 18.7, base `trader_pro_test`, Alembic `f19a6c3d8b42`, 17 tables publiques, 0 table avec RLS ; `written_data_bytes=0`.
- Le rôle effectif observé par SELECT est `trader_pro_ci`. Ses attributs sont privilégiés pour les migrations ; le runner doit donc refuser tout autre rôle.
- Le projet Neon principal `Trader pro` et sa branche `production` sont distincts de ce projet de validation. Aucune migration ni écriture Neon n'a été effectuée.

### Durcissement ajouté après la vérification

Le runner `ci/neon_r120_online_migration.py` vérifie maintenant le rôle PostgreSQL effectif `current_user = trader_pro_ci`, en plus de l'endpoint, de la base, du driver psycopg3, du TLS, de la version PostgreSQL et de la révision Alembic. Un test négatif refuse explicitement tout rôle inattendu.

- Runner : commit `3f4ab2f6df00871796a1fb6a893fa61847a6f95e`.
- Test de rôle inattendu : commit `b2b8a04c16f5f5182422806859b206452c64c694`.
- Runbook : commit `9dd39c826b7ace39f90fb754a9094a9015672bdc`.
- Les fichiers ont été relus après écriture. Les statuts CI de ces trois derniers commits ne sont pas encore confirmables avec les informations de runs exposées par le connecteur ; ne pas annoncer leur validation avant un résultat vert.

### Portes encore ouvertes — ne pas les déclarer terminées

1. **Neon validation :** le run #325 confirme que le secret GitHub `TRADER_PRO_R120_VALIDATION_DATABASE_URL` était absent ; le workflow n'a donc établi aucune connexion. La migration reste bloquée jusqu'à l'ajout du secret par le propriétaire dans GitHub Settings → Secrets and variables → Actions. N'utiliser que la DSN directe de la branche isolée et le rôle `trader_pro_ci`.
2. **R120-F :** revue manuelle des 73 routes, 27 modèles et 427 sorties candidates ; test réel du proxy/TLS, cookies, Origin, CSRF, charge, abus, rollback et approbations sécurité/confidentialité.
3. **Phase 11 :** le code superviseur et le heartbeat existent ; aucun superviseur/orchestrateur, dashboard, alertes, métriques persistantes, KMS/rotation ni restauration hébergée n'est encore attesté.
4. **D6 :** pas d'endpoint d'export client, de téléchargement éphémère, de stockage privé/KMS ni de purge/rétention opérationnelle.
5. **Phase 12 :** aucun secret Alpaca Paper configuré dans ce lot, aucun ordre Paper ; Live reste désactivé.

Aucun changement sur `main`, aucune fusion de PR #1, aucune écriture Neon, aucun fournisseur email réel, aucun ordre broker et aucune activation publique SaaS.


## Addendum R187 — verrou de rôle Neon, contre-test avant Alembic (2 décembre 2026)

- Le runner Neon refuse désormais tout `current_user` différent de `trader_pro_ci`, en plus de ses contrôles d'endpoint, base, pilote psycopg3, TLS, version PostgreSQL, révision Alembic et FORCE RLS.
- Nouveau test `test_migration_runner_refuses_unexpected_role_before_alembic_upgrade` : sur la révision de départ `f19a6c3d8b42`, un rôle inattendu doit être refusé avant tout appel à `command.upgrade`. Le test fait échouer explicitement Alembic s'il est appelé.
- Publication sur `ci/r120-saas-readiness` : commit `f3974dc6478092e07fc7a40c4dc5c5d707ba406d`. Le fichier a été relu après publication.
- Contre-validation locale isolée du runner et de ses tests : **11 passed** (0,28 s) ; `py_compile` réussi. Les accès DB sont simulés par des objets de test ; aucune connexion Neon ni migration réelle n'a été tentée.
- Le workflow R120 inclut `ci/tests/**` dans ses déclencheurs et exécute explicitement `py_compile` puis `pytest` sur ce fichier. Le résultat de l'exécution GitHub Actions déclenchée par ce push n'est pas accessible dans les résultats remontés au moment de ce rapport : **ne pas annoncer de succès CI post-commit**.
- R120 est à 603 commits devant `main` et à zéro derrière ; SHA de `main` inchangé : `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`. PR #1 reste ouverte en brouillon et non fusionnée.
- Garde-fous inchangés : aucune écriture/migration Neon, aucun changement de `main`, aucun email réel, aucun ordre Paper/Live et aucune activation publique SaaS.


## Addendum R188 — réduction de fuite d'exception fournisseur (2 décembre 2026)

- La revue manuelle ciblée de `routers/dashboard.py` a identifié que POST `/api/follow` renvoyait et enregistrait le texte brut d'une exception fournisseur 13F. Cela pouvait exposer une URL d'appel ou un paramètre sensible.
- Correctif : réponse HTTP 502 générique ; historique avec message fixe et classe d'exception uniquement, sans texte fournisseur ni CIK. Régression injectant une URL et `api_key=TOP-SECRET` et vérifiant l'absence de fuite dans la réponse et les logs.
- Patch publié : `ci/patches/r120-dashboard-provider-error-redaction.patch`, commit `76f5fde312f2a2abbd90f34fc9f2a03ceb24770e`.
- Workflow mis à jour pour appliquer ce patch à la reconstruction et exécuter le test dédié `tests/test_dashboard_router.py` : commit `09b327a6ae72acaabe738540b53b71aea97ca4e4`.
- Validation locale sur une copie propre de la source R280 : patch dry-run + application réussis, **3 tests passés** ; compilation Python réussie. CI GitHub Actions déclenchée par le push, mais son résultat n'est pas encore lisible via les données de runs disponibles : ne pas revendiquer une validation CI.
- Revue de sécurité mise à jour : commit `f76c54bc356f3237e5c721cc45660bd06314fb3e`. Le compte d'inventaire est réconcilié : R279 = 426 sinks candidats ; source R280 = 427.
- À ce point, la branche était 608 commits devant `main`, zéro derrière ; SHA `main` inchangé. Le présent addendum ne change aucun garde-fou de déploiement, DB ou broker.

Ce correctif ne clôt pas R120-F : la revue exhaustive des 73 routes, 27 candidats SQLAlchemy et 427 sorties externes candidates reste ouverte, de même que les tests réels proxy/TLS/cookies/Origin/CSRF, charge/abus/rollback, et les approbations sécurité/confidentialité. Aucun changement `main`, aucune fusion PR #1, aucune écriture Neon, aucun email réel, aucun ordre Paper/Live et aucune activation SaaS publique.


## Addendum R189 — revue de fuite 13F et statut de la migration Neon (2 décembre 2026)

### Code et validation ciblée

- R120-F : revue manuelle de `routers/dashboard.py` a confirmé que POST `/api/follow` exposait le texte d'exception 13F côté réponse et dans l'historique.
- Le correctif maintenant publié supprime le texte fournisseur de la réponse, écrit un message fixe et seulement le nom de classe dans l'historique, et supprime le chaînage de l'exception avec `from None`.
- Commits : patch `76f5fde312f2a2abbd90f34fc9f2a03ceb24770e`, mise à jour workflow `09b327a6ae72acaabe738540b53b71aea97ca4e4`, suppression du contexte d'exception `87be33e4b693369b2e6dda3d1978e5396c78ba2b`.
- La source complète R280 a été téléchargée ; checksum vérifié : `6f3ab02dfe308e234148db616399cf0757f4cd4c6762e82651f6dfaa5c54a02a`. Le patch passe en dry-run et s'applique ; `py_compile` passe ; le module ciblé passe **3 tests** sous Python local 3.13.5.
- Le workflow applique le patch avant le test dashboard dédié. La CI post-push reste à confirmer ; aucun succès PostgreSQL 16/18 n'est revendiqué pour ce correctif.

### Neon — décision opérationnelle

- La branche `trader-pro-r120-saas-validation` du projet isolé `trader-pro-ci-validation-2026-11-26` a été relue : READY, PostgreSQL 18.7, rôle `trader_pro_ci`, DB `trader_pro_test`, Alembic `f19a6c3d8b42`, 17 tables, 0 table RLS, `written_data_bytes=0`.
- La migration vers `9f120e3a2026` est toujours nécessaire pour attester la chaîne Alembic sur Neon. Elle **n'a pas été lancée** : le run R120 #325 avait confirmé l'absence du secret `TRADER_PRO_R120_VALIDATION_DATABASE_URL`, et l'état actuel de la base montre toujours la révision initiale.
- Ne pas contourner le runner officiel avec du SQL manuel. Le runner vérifie l'endpoint isolé, le nom de base, le rôle exact `trader_pro_ci`, PostgreSQL 18, le pilote psycopg3, TLS, la révision de départ et les 14 tables FORCE RLS.
- Le secret doit être ajouté dans GitHub Settings → Secrets and variables → Actions, sur le dépôt `ajajatg71-spec/trader-pro-archives.`, avec la DSN directe de la branche de validation ; ne jamais la partager dans le chat. Une fois ce secret présent, le workflow R120 peut exécuter le runner.
- Aucune migration, aucune écriture Neon, aucune modification de `main`, aucun merge PR #1, aucun ordre broker, aucun email réel.


## Addendum R190 — placement CI du contrôle 13F après installation des dépendances (2 décembre 2026)

- Revue du workflow après ajout du test : le step était initialement placé avant l'installation de `requirements-dev.txt`. Il a été déplacé immédiatement après l'installation des dépendances et le prévol B2-G ; aucune deuxième installation n'a été ajoutée.
- Le patch de redaction est appliqué lors de la reconstruction initiale ; le step post-installation exécute seulement `py_compile` et les 3 tests de `tests/test_dashboard_router.py`.
- Commit workflow : `717b1f4d7993ce40d1b1b609b2120fa16d258dc6`. Vérification après publication : une seule étape de ce nom, `pip install` et prévol situés avant le test.
- Preuve locale ciblée sur l'archive source R280 : **3 passed** ; CI post-push encore à confirmer. Les anciennes lignes éventuelles déjà écrites dans un fichier d'historique persistant ne sont pas nettoyées par ce correctif ; il empêche les nouvelles fuites.
- Aucun test global n'a été relancé, aucune migration Neon, aucune écriture de base et aucun changement sur `main`.


## Addendum R192 — CI R120 actualisation and Neon direct-DSN mismatch (2 December 2026)

### Evidence from latest GitHub Actions run

- Run R120 #345: [GitHub Actions 46786341133](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46786341133), commit `4652b6a14c193c68d0cdcaf9f363314e076d7ecd`.
- The workflow patch-list shell continuation is corrected. The PG16 and PG19 jobs completed successfully. The PG18 job passed reconstruction, Python dependency installation, dashboard 13F error-redaction regression, Neon runner target-pinning tests, R120 tenant/security steps, frontend build and the complete ephemeral PostgreSQL 18 Alembic + backup/restore chain through `9f120e3a2026`.
- The only failed step was the optional isolated Neon online validation. The secret is now present in GitHub Actions (the log shows a masked value), but the runner refused it before connecting: `Refusing migration: DSN does not identify the pinned isolated Neon validation endpoint`.
- The DSN hostname supplied to the workflow is the Neon pooler alias (`...-pooler...`). The runner intentionally requires the direct host `ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech` and explicit SQLAlchemy driver `postgresql+psycopg`, database `trader_pro_test`, role `trader_pro_ci`, PostgreSQL 18, TLS and baseline revision `f19a6c3d8b42`. Do not loosen these checks or substitute pooler host.

### Neon state

- Read-only recheck of the isolated target branch: READY, PostgreSQL 18.7, `trader_pro_test`, `trader_pro_ci`, Alembic `f19a6c3d8b42`, 17 public tables, 0 RLS tables, `written_data_bytes=0`.
- No connection from the failed workflow reached the Neon migration runner's Alembic upgrade: the runner rejected the DSN at the preflight identity gate. No Neon migration or database write is evidenced.
- The secret should be replaced in GitHub repository Actions secrets with Neon Console's **Direct** connection string (not pooled), using the direct hostname above and the explicit `postgresql+psycopg://` driver prefix; retain `sslmode=require` or `verify-full`. Never paste the credential in chat or commit it.
- Attempt to protect the validation branch was rejected by the current Neon plan's protected-branch quota. No protection change occurred. Do not circumvent the plan limit; keep the branch isolated and continue treating all migrations as gated.

### Branch and safety

- Workflow fix commit `4652b6a14c193c68d0cdcaf9f363314e076d7ecd`; current branch is being advanced without merge. `main` remains `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`; PR #1 remains draft/open/non-merged.
- PostgreSQL 19 is an experimental canary only, not a Neon target. CI-green ephemeral lanes do not prove hosted deployment, production readiness or complete route review.
- R120-F remains `MANUAL_REVIEW_REQUIRED` for the full inventory of 73 route candidates, 27 model candidates and 427 external sink candidates, plus hosted proxy/TLS, cookies, Origin/CSRF, abuse/load, rollback and security/privacy gates.
- No production database writes, no live trading, no broker orders, no production email and no customer-host activation.



## Addendum R193 — exécution parallèle et preuves du run R120 #348 (2 décembre 2026)

### 1. CI PostgreSQL multi-version

- Run GitHub Actions : [R120 #348 — 46820296458](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46820296458), HEAD avant ce lot : `0a23a3a96754f6758d8b3d024c891aa8224dc1f3`.
- PostgreSQL 16 : job terminé avec succès.
- PostgreSQL 19 : job terminé avec succès ; canary expérimental seulement, pas une cible Neon.
- PostgreSQL 18 : chaîne Alembic complète sur PostgreSQL éphémère et backup/restore terminés avec succès. Le job est rouge uniquement parce que l'étape optionnelle de migration Neon a refusé le DSN avant connexion.
- Les tests du runner Neon/diagnostic de champs sûrs ont réussi. L'échec ne vient ni de la reconstruction de source, ni de la compilation, ni des tests de tenant/RLS, ni du build frontend.

### 2. Neon — diagnostic précis et état réel

Le nouveau diagnostic ne journalise pas la chaîne. Champs qui échouent : `sslmode`, `host`, `database`, `username_present`, `password_present`. Le pilote `postgresql+psycopg` passe. Le secret actuellement enregistré n'est donc pas une URI directe complète conforme à la cible, et non simplement un problème de pooler tel que le run R345.

Lecture SQL seule de la branche isolée : PG18.7, utilisateur de connexion `trader_pro_ci`, Alembic `f19a6c3d8b42`, 17 tables publiques, 0 RLS, 0 FORCE RLS. Lecture de branche : `written_data_bytes=0`. Aucun runner Alembic n'a atteint la connexion ni exécuté de migration. La correction doit se faire dans le secret GitHub avec une URI Direct complète, sans partage du mot de passe dans le chat. Le runner garde ses contrôles exacts.

### 3. Sécurité — réduction de données de l'audit opérateur

Une revue manuelle ciblée des routes client/authentification, cycle de vie, opérateur et santé a identifié une adresse IP brute dans un événement d'échec TOTP opérateur. Le correctif produit un événement fixe sans IP. Un test dédié est ajouté à la CI ; sur archive R280 locale, compilation et 13 tests opérateur réussis. CI du nouveau patch à confirmer après push. L'audit général reste ouvert : 73 routes, 27 candidats modèles et 427 sinks candidats.

### 4. Données de politique GTA

Mise à jour de la spécification overlay read-only à partir des fiches GTA modifiées depuis le 1 décembre. Les exemples 163229/163230 démontrent que deux interventions peuvent partager un State Act tout en ayant des évaluations différentes ; 163200 démontre l'importance de la date d'entrée en vigueur future ; 163211 montre qu'une juridiction affectée masquée sous le seuil GTA ne signifie pas absence d'effet. Aucun signal d'investissement ou d'ordre n'est autorisé.

### 5. Dépôt et garde-fous

Ce lot est publié en un commit atomique sur `ci/r120-saas-readiness`. `main` reste inchangée (`22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`) ; PR #1 reste ouverte/non fusionnée. Aucun accès de production, aucune écriture Neon, aucun ordre Paper/Live, aucun email réel, aucune activation publique SaaS.


## Addendum R194 — résultat réel de la matrice R120 #349 (2 décembre 2026)

- Run : [R120 #349 — 46821383919](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46821383919), commit `b3590d8d7407ea1090ad2478c6a01226662e806a`.
- PostgreSQL 16 : **SUCCESS**, chaîne Alembic complète et backup/restore terminés.
- PostgreSQL 19 : **SUCCESS**, mêmes gates terminées ; canary expérimental seulement.
- PostgreSQL 18 : build React/PWA, canari Node 26 / React 19.3 / Vite 8.4 / TypeScript 7, tests de sécurité, chaîne Alembic et backup/restore réussis. Le job est **FAILURE uniquement sur l'étape optionnelle de migration Neon**, avant toute connexion.
- Correctif de confidentialité opérateur : patch appliqué en CI, compilation réussie et **30 tests passés, 1 avertissement Starlette/httpx non bloquant** sous Python 3.12.16.
- Garde DSN Neon : **17 tests passés** ; champs refusés : `sslmode`, `host`, `database`, `username_present`, `password_present` ; le driver `postgresql+psycopg` est valide. Aucun DSN ni identifiant n'est imprimé.
- Neon relu après le run : PG18.7, `trader_pro_ci`, Alembic `f19a6c3d8b42`, 17 tables, 0 RLS, 0 FORCE RLS, `written_data_bytes=0`. Aucun `alembic upgrade` n'a été atteint.
- `main` reste `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`; branche de travail 622 commits devant et 0 derrière ; PR #1 ouverte, en brouillon, non fusionnée.
- Aucun changement Neon, aucun ordre Paper/Live, aucun email réel, aucune activation SaaS publique.


## Addendum R196 — OOS continu, coûts et incertitude statistique (2 décembre 2026)

- Ajout du module de recherche `research_v1.backtesting.continuous_validation`, installé par le workflow CI depuis `ci/r120-saas-readiness/payload/continuous_validation.py`.
- Le module exige des folds OOS contigus/non chevauchants et transmet le même `PortfolioState` (cash, positions, intentions en attente, frais, slippage et fills) d'un fold au suivant. Les paramètres restent ceux sélectionnés par le walk-forward d'origine ; les fenêtres test ne sont pas réutilisées pour la sélection.
- Scénarios de sensibilité des coûts 1x/1.5x/2x, configurables jusqu'à 4x, sur les frais et le slippage proportionnels existants.
- Bootstrap circulaire par blocs mobiles avec graine fixe et intervalles 95 % ; statut insuffisant sous 20 rendements.
- Limites conservées : le stress n'est pas encore un modèle spread/market-impact/FX/borrow/funding complet ; le bootstrap est conditionnel et ne corrige pas data snooping/survivorship ; holdout final verrouillé et validation Paper restent ouverts.
- Validation locale : 26 tests ciblés R196 + walk-forward + portefeuille réussis ; 27 réussis en incluant la régression R195 de redaction du cycle de recherche.
- Le workflow CI a été modifié pour installer le module et exécuter les tests. La validation GitHub CI post-publication est encore en attente ; aucun succès CI ne doit être présumé.
- Aucun accès broker, aucun ordre, aucun capital autorisé, aucune migration/écriture Neon, aucun changement de `main`.


## Addendum R197 — modèle de coûts et registre du holdout (2 décembre 2026)

- Le module `research_v1.backtesting.execution_costs` estime demi-spread, impact stylisé par racine carrée de la participation au volume, commission minimale et plafond strict de participation.
- `simulate_portfolio` applique ce modèle en option aux fills achats/ventes ; publie spread, impact, commission minimale et participation. Les rendements clôturés utilisent la commission réellement facturée.
- Le replay OOS R196 accepte désormais le modèle de coûts et le multiplie dans les scénarios 1x/1.5x/2x. Limites : pas encore de quotes intraday, carnet, fills partiels, latence, rejets, FX, borrow ni funding.
- Ajout du registre SQLite append-only `ResearchExperimentRegistry` : nombre d'essais par famille, hash des paramètres et dataset, un seul claim de holdout par famille, fingerprint holdout différent du développement, gel de la famille après claim, résultat final unique et immuable.
- Le registre est un contrôle d'audit, pas une frontière de sécurité des données ; le holdout doit rester stocké séparément et inaccessible aux développeurs/optimiseurs.
- Validation locale source reconstruite : **51 tests réussis** ; reproduction des étapes CI sur archive pristine + patches R197 : **34 tests réussis**.
- GitHub Actions R120 #365 déclenché sur `0297e50c775f75f950f5fa9f7938dff7f2c20576` ; statut en cours à la rédaction, ne pas annoncer CI verte avant lecture du résultat.
- Aucun accès broker, aucun ordre, aucun capital autorisé, aucune écriture Neon, aucun changement de `main`.


### R197 — état CI actualisé
- Run R120 #367 (`46918119648`), head `5c17abceabf38dfd2e6800e0ae9539f01b3fc0e7` : `in_progress` à la dernière lecture.
- Runs #365 et #366 ont été annulés par la politique de concurrence à la suite de pushes successifs ; ils ne constituent pas une preuve de réussite ni un échec du code R197.
- Les tests locaux sur la reconstruction propre ont passé 34 tests ciblés après application du patch R197. Attendre la matrice PG16/18/19 pour la preuve CI.

## Mise à jour consolidée — 4 décembre 2026 (R210 / R211 / R123)

### R210 — pont stratégie/portefeuille continu dans la route API

Le constat plus ancien de R205 indiquant que le pont stratégie restait à intégrer dans la route API est désormais dépassé. La CI [R120 run 47255478343](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47255478343), commit `11b0ed54ec57ed001678906d7efc92c5c3d17fb5`, a exécuté avec succès l'étape d'intégration R210 et, après migration PostgreSQL complète, les tests de contrat API R210 (**11 passed par lane**) sur PostgreSQL 16, 18 et 19. PostgreSQL 19 reste une matrice expérimentale. Cette preuve porte sur bases CI éphémères, pas sur un serveur déployé ni une exécution broker.

### R211 — preuve de montage en lecture seule au niveau noyau

La preuve Linux a été renforcée : le répertoire est préparé avec des droits DAC permettant théoriquement l'écriture par l'évaluateur, puis le volume tmpfs est explicitement remonté avec `ro,nosuid,nodev,noexec`. Le test vérifie l'option `ro` dans `/proc/self/mountinfo`, la lecture évaluateur, le refus d'écriture malgré les droits de répertoire, l'absence du montage dans le namespace hôte/worker et le refus de lecture du worker.

- Run [R211 47331568847 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47331568847), commit script `2d8a95b1605fa3c8c975981740d89c5cf8df0781`.
- PostgreSQL 16 : **2 passed** ; PostgreSQL 18 : **2 passed** ; isolation Docker/holdout synthétique : **1 passed** ; namespace Linux : **success**.
- Marqueurs Linux confirmés : `NAMESPACE_VAULT_MOUNT_READ_ONLY`, `NAMESPACE_EVALUATOR_WRITE_DENIED_BY_READ_ONLY_MOUNT`, `NAMESPACE_WORKER_READ_DENIED`, `HOST_WORKER_NAMESPACE_HAS_NO_VAULT_MOUNT`, `HOST_WORKER_READ_DENIED`.
- SHA-256 du JSON Linux : `eb59f3f2f9bc8ed1f1e872fcd654b9f80132fc205023ea50c8294ede061bbb60`. Artefact : [Linux mount proof #15838508666](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47331568847/artifacts/15838508666). Artefact du test Docker synthétique : [#15838508682](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47331568847/artifacts/15838508682).
- Le rapport détaillé est dans [R211-ATOMICITY-HOLDOUT-AUDIT-2026-12-04.md](https://github.com/ajajatg71-spec/trader-pro-archives./blob/ci/r211-atomicity-holdout-isolation/ci/R211-ATOMICITY-HOLDOUT-AUDIT-2026-12-04.md).

**Limite de portée :** ces preuves sont produites sur des runners GitHub Actions éphémères et utilisent uniquement des canaris synthétiques. Elles ne certifient ni un volume persistant de production, ni les UID/GID et montages de workers hébergés, ni le stockage du holdout réel. Aucun déploiement n'existe à ce jour ; l'audit de l'hôte réel reste une porte préalable à toute mise en service.

### R123 — exposition brute multi-devises, y compris positions vendeuses

La correction R123 remplace la déduction depuis les soldes de trésorerie natifs par la somme des valeurs de position marquées en devise de base, en valeur absolue. Un test dédié comporte un mark vendeur de -200 et un mark acheteur de +50 : l'exposition brute attendue est 250, pas 150 après compensation nette.

Le patch a fait l'objet d'un correctif d'intégration après qu'une CI a révélé un hunk mal formé. Correctif du patch : commit `bd1d474abb45258271ebe908ed32a717081e1da9`. **Au moment de la rédaction, le run [47332528407](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47332528407) est en cours ; R123 ne doit pas être déclaré validé tant que la matrice finale n'est pas terminée.** Le run antérieur [47331970736](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47331970736) a échoué avant l'exécution des tests R123, lors de l'application du hunk du patch.

### État opérationnel inchangé

- PR #1 reste ouverte en brouillon et non fusionnée ; `main` n'a pas été modifiée.
- Pas de migration ou écriture Neon ; la matrice PostgreSQL est exécutée sur des bases CI jetables.
- Pas de clé Alpaca Paper configurée dans cette validation, pas d'ordre Paper ni Live, pas de capital autorisé.
- Pas de serveur de déploiement ni de worker réellement hébergé ; monitoring persistant, adaptateur email réel, dashboards/alertes et exercices de restauration hébergés restent non démontrés.
- Le holdout réel reste non exposé et ne doit être ni ouvert ni utilisé pour sélectionner ou ajuster une stratégie.

## Résultat final R123 / R120 — 4 décembre 2026

Le correctif d'exposition brute R123 et sa régression long/short ont maintenant passé la matrice complète :
- Run [R120 47332528407 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47332528407), code testé au commit `bd1d474abb45258271ebe908ed32a717081e1da9`.
- PostgreSQL 16 : job **success**, suite R123 ciblée **54 passed**.
- PostgreSQL 18 : job **success**, suite R123 ciblée **54 passed**.
- PostgreSQL 19 : job **success**, suite R123 ciblée **54 passed** ; cette version reste un canari expérimental.
- Le test de régression comprend une position marquée à -200 et une à +50. L'exposition brute attendue est 250, sans compensation nette ; le test FX antérieur vérifie les valeurs de position converties dans la devise de base.
- Les migrations R120/R165 ont atteint `9f120e3a2026` ; le backup/restore a vérifié la tête Alembic `a120c0ffee01`, les checkpoints continus, les lignes historiques, les politiques RLS et les grants.
- Le contrat API R210 après migration : **11 passed** sur chacune des trois lanes.
- L'inventaire R120-A : 343 fichiers, 74 routes candidates, 17 montages de routeur, 27 candidats SQLAlchemy, 431 candidats de sorties externes et zéro erreur AST. Ces nombres sont un inventaire statique, pas une revue manuelle exhaustive.

### Réserve Neon — toujours bloquée

La validation en ligne Neon facultative de la lane PostgreSQL 18 a bien été tentée, mais le runner l'a refusée **avant toute connexion ou migration** : `pinned Neon DSN preflight mismatch (sslmode, host, database, username_present, password_present)`. Le secret GitHub est présent, mais sa valeur ne respecte pas l'identité de cible épinglée. Le code du runner et ses contrôles ne doivent pas être assouplis. Corriger le secret via une DSN **Direct** de la branche isolée décrite dans `ci/NEON-R120-VALIDATION-RUNBOOK.md`, sans jamais la partager dans le chat. Aucune migration Neon ni écriture de base n'est attestée.

### État du dépôt après publication des rapports

Les mises à jour documentaires R205/R120 et la revue statique Compose/worker sont postérieures au SHA de code testé ; elles ne modifient pas le code exécuté par la matrice. PR #1 reste ouverte en brouillon/non fusionnée. À la dernière lecture, sa tête documentaire est `7d8f229b1acff82a9e81610435a0ef7f3445bf6e` ; `main` est toujours `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`. Aucun merge n'a été fait.

Les limites de déploiement restent identiques : aucun serveur ni worker hébergé, aucun UID/GID de conteneur de production, aucun volume persistant réel, aucune isolation du holdout réel sur un hôte. Aucun secret Alpaca Paper configuré et aucun ordre Paper/Live.

## Vérification Neon en lecture seule — 5 décembre 2026

Une inspection directe, en lecture seule, a été effectuée sur le projet Neon isolé `trader-pro-ci-validation-2026-11-26` (`long-butterfly-24636550`) et uniquement sur la branche `trader-pro-r120-saas-validation` (`br-long-darkness-bh7m4yby`), base `trader_pro_test`, rôle `trader_pro_ci`.

Requête de contrôle exécutée sous le rôle dédié :
- PostgreSQL : **18.7**.
- Base / rôle effectifs : `trader_pro_test` / `trader_pro_ci`.
- Révision Alembic : **`f19a6c3d8b42`**, exactement la révision de départ attendue.
- Tables publiques : **17**, comme attendu.
- RLS activé : **0** ; FORCE RLS : **0**, comme attendu avant migration.
- Tables client attendues déjà protégées : **0**, comme attendu avant migration.
- Métadonnée Neon `written_data_bytes` de la branche : **0** ; aucune écriture de migration n'a été effectuée.

Conclusion : la cible isolée Neon est prête pour le préflight R120 et son état initial correspond exactement au contrat du runner. Le blocage restant est le secret GitHub `TRADER_PRO_R120_VALIDATION_DATABASE_URL`, dont le contrôle a rejeté les champs `sslmode`, `host`, `database`, `username_present` et `password_present`. Le runner a refusé la migration avant connexion. La chaîne correcte doit provenir du bouton **Direct** de cette branche, utiliser `postgresql+psycopg`, la base et le rôle ci-dessus, l'hôte direct épinglé dans le runbook et `sslmode=require` (ou `verify-full`). Ne pas utiliser le pooler, ne pas affaiblir le préflight et ne pas transmettre la chaîne dans le chat.

État de gouvernance observé : la branche de validation Neon est `ready`, non-default et enfant de `ci-validation`, mais son indicateur `protected` est actuellement **false**. Aucun paramètre de branche n'a été modifié. La branche par défaut `ci-validation` et toute branche Neon de production n'ont pas été modifiées.

Lien console de la branche de validation : https://console.neon.tech/app/projects/long-butterfly-24636550/branches/br-long-darkness-bh7m4yby

### Protection de la branche Neon — limite du plan

Une tentative de protection de la seule branche de validation `trader-pro-r120-saas-validation` a été refusée par Neon : le plan actuel `free_v3` ne permet pas les protected branches (HTTP 422). Aucun paramètre n'a donc changé ; la branche reste non protégée. Ne pas tenter de contourner cette restriction. Mesures compensatoires : conserver la branche isolée, ne jamais y placer de données de production, garder la vérification stricte du runner et contrôler l'identité de la branche avant migration. La protection native pourra être activée après évolution du plan si cela devient nécessaire.


## Résultat final de la CI R120 — 5 décembre 2026

Le run [47464029979 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47464029979), commit testé `517be5ac464321553a634303a34206e55133a3cc`, est maintenant terminé. Les trois jobs de la matrice PostgreSQL 16, 18 et 19 sont **success**.

- PostgreSQL 16 : migrations R120/R165 jusqu'à `9f120e3a2026`, contrôles de privilèges et FORCE RLS, smoke HTTP client, isolation de deux tenants, backup/restore avec tête Alembic `a120c0ffee01`, contrat API R210 **11 passed** ; job success.
- PostgreSQL 18 : mêmes contrôles et contrat API R210 **11 passed** ; job success.
- PostgreSQL 19 : mêmes contrôles et contrat API R210 **11 passed** ; job success. PostgreSQL 19 reste un canari, pas la version de production recommandée.
- Les tests R120 ont également confirmé que le rôle worker email n'accède pas aux hashes de mots de passe, tokens d'action, jobs d'export ni appartenances opérateur ; les contrôles RLS limitent les leases et résultats aux tâches propres au worker.
- L'inventaire statique R120-A s'est terminé sans erreur d'analyse : **343 fichiers**, **74 routes candidates**, **17 montages de routeur**, **27 candidats de modèles SQLAlchemy**, **431 candidats de sorties externes**, **0 erreur AST**. Ce sont des compteurs d'inventaire, pas une certification de sécurité exhaustive.
- Les artefacts de source reconstruite PostgreSQL 16 et 18 ont été publiés dans le run. Les preuves PostgreSQL 19 sont présentes dans le job réussi ; vérifier la liste d'artefacts du run avant toute distribution d'un paquet PG19.

### Interprétation exacte du succès du run

Le run GitHub est **SUCCESS**, mais l'étape facultative « Validate isolated Neon R120 branch online » a échoué avant connexion et migration : le préflight a refusé la DSN épinglée sur les champs `sslmode`, `host`, `database`, `username_present` et `password_present`. Comme cette étape est explicitement tolérée par le workflow (`continue-on-error`), son échec n'a pas fait échouer le job PostgreSQL 18. Il ne faut donc pas interpréter le statut vert global comme une validation Neon. La branche Neon reste à sa révision initiale `f19a6c3d8b42`, sans écriture de migration attestée. Corriger le secret GitHub `TRADER_PRO_R120_VALIDATION_DATABASE_URL` avec la DSN **Direct** épinglée du runbook, sans transmettre la DSN dans le chat et sans assouplir les contrôles.

Le dépôt testé est la branche `ci/r120-saas-readiness`. Le commit `main` reste inchangé et la PR #1 demeure non fusionnée ; aucun déploiement, aucun ordre Alpaca Paper/Live et aucune utilisation du holdout réel ne sont autorisés par ces résultats CI.


## R212 — durcissement de la frontière API Massive — 5 décembre 2026

- Le client historique Massive n'accepte désormais que HTTPS vers l'hôte exact `api.massive.com` (port standard 443, sans userinfo). L'alias `api.polygon.io` n'est plus accepté comme cible de pagination.
- L'ouverture HTTP par défaut utilise un gestionnaire de redirection qui refuse toute redirection hors de ce même hôte HTTPS avant de la suivre. Les redirections HTTPS sur le même hôte restent autorisées.
- Trois tests de régression ajoutés : rejet de l'ancien hôte Polygon, refus d'une redirection vers un domaine externe et acceptation d'une redirection interne HTTPS.
- Le workflow R120 a été élargi pour se déclencher lorsque le client Massive ou ses tests changent. Cela évite que ces fichiers importants restent hors du filtre de déclenchement CI.
- Preuve : [GitHub Actions run 47561746402](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47561746402), commit workflow `cec8a36cd3bd16942be9d979bef4fddec9a9dc90`. Les jobs PostgreSQL 16, 18 et 19 sont **SUCCESS**. Les tests continus incluant `test_massive_historical_adapter.py` font partie d'une suite de **90 tests réussis par lane** ; les tests R210 API comptent **11 réussis par lane**. Alembic, backup/restore et inventaire ont également réussi.
- Le contrôle Neon facultatif reste refusé au préflight sur la DSN (`sslmode`, `host`, `database`, présence username/password) avant connexion/migration. Son échec est toléré par le workflow ; **ce run ne valide toujours pas Neon**.
- Aucun appel API Massive réel n'a été exécuté par cette CI : les tests du client utilisent des réponses déterministes. Aucun historique OHLCV/FX supplémentaire, événement d'indice ou règlement de radiation n'est validé par ce patch.
- Aucun changement de `main`, aucun merge, aucune clé broker, aucun ordre Paper/Live et aucune écriture Neon.


## R120 #575 — validation consolidée PG16/18/19 (17 décembre 2026)

Le run [50148579703 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50148579703), commit testé `c5b2ab000f39e7418a7ca0a956ac66d3606af8f1`, est terminé. **Les cinq jobs sont réussis** :

- `linux-mount-namespace-isolation` : success.
- `holdout-isolation` : success.
- PostgreSQL 16 : success.
- PostgreSQL 18 : success.
- PostgreSQL 19 : success.

Sur chacune des trois versions PostgreSQL, le run valide la chaîne Alembic complète, les contrôles R219 (RLS worker, fencing et preuve de 50 writers concurrents), R221 (isolation du rôle dédié de contrôle Paper), backup/restore du schéma R120, contrat API du portefeuille continu R210, CAS/création concurrente R211, ainsi que les étapes R222, R223, R223.1 et R224. La reconstruction frontend standard, le typecheck/build, et la voie canari moderne sur PostgreSQL 18 sont également réussis. Les étapes Node 26 canari sont volontairement ignorées sur les lanes qui ne la portent pas.

**Neon n'a pas été validé en ligne dans ce run.** L'étape 78 « Validate isolated Neon R120 branch online (manual confirmation required, PostgreSQL 18 only) » est explicitement `skipped`; l'étape de synthèse associée est également ignorée sur les lanes où elle ne s'applique pas. Ce succès CI ne doit donc pas être présenté comme une migration ni comme une preuve de connexion Neon. Aucune migration Neon de production n'a été exécutée.

Le run produit notamment les artefacts de source reconstruite PostgreSQL 16 et les preuves de validation isolée. L'artefact PG16 a l'identifiant `17161535163` et le digest SHA-256 `bd6e5ccbf27af6b80fdc6c39a1363439840543c552906110050aed1119491ffd`. Les artefacts sont temporaires et doivent être vérifiés avant distribution.

Gouvernance inchangée : PR #1 reste ouverte, en brouillon et non fusionnée ; branche `ci/r120-saas-readiness`. Aucun changement de `main`, aucun déploiement hébergé, aucune clé broker réelle et aucun ordre Paper/Live ne sont autorisés par cette validation CI. Le rapprochement comptable Alpaca reste **inconclusif par conception** tant que l'ancre de solde d'ouverture, la fermeture du watermark d'activités tardives et la certification du cycle de vie des positions ne sont pas établies. PostHog reste opt-in et désactivé sans jeton configuré.


## R120 — revue ciblée de la frontière des routes (17 décembre 2026)

À partir de l'artefact source PG16 du run #575, l'inventaire actuel compte 373 fichiers, 76 routes de production candidates, 17 montages de routeur, 29 candidats de modèles SQLAlchemy et 555 candidats de sorties externes, sans erreur AST. La source a été inspectée sur les barrières de l'hôte client, le guard historique, le runtime client/RLS et l'identité opérateur.

Deux groupes de tests ont été rejoués sur cette source : **74 tests** (frontière et montage client, préflight, API/auth client, opérateur) et **47 tests** (routeurs historiques auth, ordres, dashboard, analytics, historique, portefeuille, stratégie, risque et registre), soit **121 tests réussis**.

La revue confirme les contrôles de code attendus : garde historique HTTPS/session/anti-CSRF, allowlist de l'hôte isolé qui bloque les routes legacy et opérateur, activation client opt-in avec rôle PostgreSQL runtime distinct, contexte RLS dérivé du principal, et authentification opérateur Basic+TOTP avec anti-rejeu. Cette revue est **partielle et non-certifiante** : la lecture exhaustive des 76 routes, 29 modèles et 555 sorties candidates n'est pas achevée ; reverse proxy/TLS/DNS, IP proxy, cookies et rollback réels exigent une recette sur un hébergement isolé.

Rapport détaillé : [R120-C route security review addendum — 17 décembre 2026](R120-C-ROUTE-SECURITY-REVIEW-ADDENDUM-2026-12-17.md). Aucun changement de code d'exécution n'a été apporté par cette revue ; aucune migration Neon, aucun déploiement, aucun secret réel et aucun ordre broker.


## R120 — workers et exports D6 : contre-vérification de la source (17 décembre 2026)

Sur l'artefact #575, les tests ciblés de l'entrypoint email, export D6, chiffrement, compteurs outbox, heartbeat E3, ledger D6 et runtime E5 donnent **62 passed**. Avec les 121 tests de frontière/route précédemment rejoués, cela fait 183 tests ciblés réussis sur la source extraite, répartis en trois groupes indépendants.

La configuration Compose contient bien des services worker dédiés sous profils opt-in, avec rôles/DSN dédiés, identifiant d'instance obligatoire, arrêt gracieux, healthcheck, filesystem read-only, capabilities supprimées et restart policy. Cela valide le packaging et les contrats de test, **pas l'existence d'un worker hébergé en exécution** : aucun déploiement, secret manager, fournisseur email réel, dashboard/alerte persistants ni exercice de redémarrage/rollback hébergé n'a été exécuté.

D6 reste volontairement interne : le constructeur d'export allowlisté et l'enveloppe AES-256-GCM sont présents et testés, mais le code indique explicitement qu'il n'existe pas encore de route HTTP, stockage d'archive, URL de téléchargement, politique de rétention ou opération de suppression. Une clé par export doit provenir d'un KMS/secret manager approuvé avant tout usage hors tests. Ne pas exposer de téléchargement ni créer de clé locale improvisée.

Prochain incrément sûr : terminer la revue des modèles/sorties, puis définir l'intégration KMS et le cycle de vie D6 avant tout endpoint public ; parallèlement, effectuer la recette de l'orchestrateur et du proxy sur un environnement isolé. Aucun secret réel, fournisseur email réel, déploiement, ordre broker ou migration Neon n'a été utilisé.


## R120 — revue des modèles et du moindre privilège worker (17 décembre 2026)

La revue de la source PG16 du run #575 a rapproché les 29 candidats ORM de `db/models.py`, des migrations RLS et des grants. Les 14 tables initiales de la frontière tenant, les tables outbox/export/Paper worker ajoutées ensuite et le ledger continu ont des politiques FORCE RLS explicites. Les tables d'authentification et de contrôle global ne sont pas accordées au rôle `trader_customer_runtime`.

Rejeu local des tests R120 ciblés : **197 passed**. Quatre tests de `test_r120_b2_e_rls.py` nécessitent une vraie `DATABASE_URL` et n'ont pas été exécutés localement ; la validation réelle de la RLS reste couverte par les lanes PostgreSQL 16/18/19 vertes de #575.

Un finding de moindre privilège a été documenté : le rôle `trader_customer_email_worker` possède SELECT/INSERT/UPDATE sur `customer_worker_heartbeats` sans politique RLS propre à l'instance. Cela ne donne pas accès aux données de trading, mais permet théoriquement à un worker compromis de falsifier les heartbeats d'une autre instance. Correction proposée R225 : migration additive avec FORCE RLS, contexte transaction-local `app.worker_id`, politiques self-only et tests PostgreSQL positifs/négatifs. Les migrations historiques ne seront pas réécrites.

Rapport : [R120 data-model and worker scope review](R120-DATA-MODEL-AND-WORKER-SCOPE-REVIEW-2026-12-17.md). Aucun changement d'exécution ou de schéma n'a été appliqué dans cette passe.


## R225 — heartbeat email à portée worker (17 décembre 2026)

Le finding de moindre privilège sur `customer_worker_heartbeats` a été traité par un correctif additif commité sur la branche :

- nouvelle migration `d225e3a12026`, enfant de la tête R221 `c221d7e4c801` ;
- FORCE RLS et politique self-row pour le rôle `trader_customer_email_worker` ;
- `record_customer_worker_heartbeat()` pose le contexte transaction-local `app.worker_id` avant son upsert ;
- le rôle `trader_legacy_operator_runtime` conserve une visibilité heartbeat en lecture seule ;
- quatre tests PostgreSQL A/B et refus sans contexte ajoutés au workflow après provision du rôle worker.

Le runner Neon est maintenant aligné sur `d225e3a12026` et 20 tables FORCE RLS ; le runbook précise la nouvelle tête. L'état initial Neon reste inchangé et aucune migration en ligne n'a été exécutée.

Contre-validation locale après le patch : **205 passed, 4 skipped** ; les 4 tests PostgreSQL R225 nécessitent les DSN admin et worker, donc ils attendent les lanes CI. Le premier run a exposé un défaut de chemin dans le test de garde du runner ; ce test a été corrigé pour inspecter le patch source reconstruit. Le run actuel est [50160098062](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50160098062) et doit encore terminer PG16/18/19.

Limite : `app.worker_id` reste un GUC que le même login SQL partagé peut définir. Ce R225 protège le chemin applicatif normal et les erreurs accidentelles, mais pas un processus compromis disposant du login worker partagé. Avant d'exécuter plusieurs workers non fiables, prévoir des identifiants PostgreSQL distincts par instance ou une authentification de worker équivalente, vérifiée côté base. Aucun worker réel n'est déployé.


## R120 — revue ciblée des sorties externes et des secrets (17 décembre 2026)

Rejeu local des tests de secrets, Alpaca Paper read-only, provisioning credentials, réconciliation, export chiffré, outbox et PostHog : **127 passed**.

La revue confirme les contrôles de code : API Alpaca Paper fixée en HTTPS, allowlist GET-only, redirections désactivées, pagination bornée et fail-closed ; provisioning exige un KMS et vérifie l'identité Paper ; enveloppes AES-256-GCM liées au compte par AAD ; outbox chiffrée et fenced ; export D6 allowlisté et chiffré ; PostHog personless, allowlisté et désactivé sans token.

Aucun KMS, secret Alpaca, fournisseur email, événement PostHog ou appel broker réel n'a été utilisé. D6 n'a pas encore de route, stockage ni téléchargement. La revue des 555 candidats de sorties externes n'est pas terminée.

Rapport : [R120 external sinks and secrets review](R120-EXTERNAL-SINKS-REVIEW-2026-12-17.md).


### R226 — durcissement des redirections des fournisseurs (finding, 17 décembre 2026)

La revue élargie des sorties HTTP a identifié quatre appels sans désactivation explicite des redirections : Alpaca Liquidity, Alpaca Corporate Actions, Twelve Data et Telegram notify. Ils transportent des clés API dans les en-têtes ou l'URL. Le client broker principal, le client Paper read-only et Massive bloquent déjà les redirections.

R226 doit ajouter `allow_redirects=False` et un refus explicite des réponses 3xx, puis des tests vérifiant qu'aucune redirection ne peut transférer les credentials. Aucun secret réel ni appel fournisseur n'a été utilisé. Finding documenté dans [la revue des sorties externes](R120-EXTERNAL-SINKS-REVIEW-2026-12-17.md). Ce correctif vient après la validation du R225 en cours.


### R225 — résultat détaillé et correction du contrôle backup/restore

Dans le run [50157332438](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50157332438), les étapes R225 de migration/policies et de contrôle RLS ont réussi sur PG16, PG18 et PG19. Les tests de régression du rôle email worker ont également passé sur PG16, PG18 et PG19 (**179 passed, 1 warning par lane**). Les deux jobs d'isolation holdout/Linux étaient verts.

Les trois jobs PostgreSQL ont ensuite échoué sur un contrôle backup/restore devenu obsolète : il attendait encore Alembic `c221d7e4c801` et comptait 15 tables FORCE RLS, alors que R225 ajoute une table et fait passer la tête à `d225e3a12026` (16 tables dans ce sous-ensemble de vérification). Le workflow a été corrigé pour vérifier la tête et le compteur R225, sans modifier la migration ni les données. Le nouveau run #50158262968 est en cours ; ne pas déclarer la CI complète verte avant sa fin.


R226 est préparé localement (non encore commité pour ne pas interrompre la validation R225) : les adaptateurs Alpaca Liquidity, Alpaca Corporate Actions, Twelve Data et Telegram refusent désormais les redirections HTTP et leurs tests couvrent les réponses 3xx. **41 tests ciblés passent localement** ; un groupe combiné R120/R225/R226 passe **246 tests, 4 ignorés** (les tests PostgreSQL R225 sans DSN locale). Ce patch attend la fin du run #501582 avant son ajout à la branche et sa validation CI.


### R225 — validation finale complète

Le run [#50158262968 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50158262968) est terminé : **5/5 jobs success**, dont PG16, PG18, PG19, holdout et namespace Linux. La nouvelle tête Alembic `d225e3a12026`, backup/restore, R210 et R211 sont verts. Les tests worker R225 comptent 179 passed + 1 warning par lane. Neon online demeure skipped par le garde de confirmation manuelle ; aucune migration Neon n'a été exécutée.

### R226 — blocage des redirections porteuses de credentials

Le patch R226 est maintenant commité et intégré au workflow : Alpaca Liquidity, Alpaca Corporate Actions, Twelve Data et Telegram refusent les redirections et réponses 3xx. Les tests ciblés avaient donné 41 passed en local. La validation GitHub Actions complète est en cours dans [#50159403747](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50159403747).


R226 : la première tentative #501594 a échoué au dry-run du patch, car les hunk offsets/counts du patch initial ne correspondaient pas à la source reconstruite. Aucun code n'a été appliqué par cette étape et aucun test fournisseur n'a été lancé. Le patch a été remplacé par le diff exact qui avait passé localement les tests (41 passed) et son dry-run local ; nouveau run #50160098062 en attente.


R226 : l'étape dédiée patch + tests est maintenant **success sur PG16, PG18 et PG19** dans le run #50160098062. Les jobs PG16 et PG18 sont complets avec succès ; PG19 a passé R225/R226 et termine encore Alembic/backup-restore. Le run global reste en cours.


## R226 — validation finale complète (17 décembre 2026)

Le run [#50160098062 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50160098062) est terminé : **5/5 jobs success** (PostgreSQL 16, 18, 19, holdout et namespace Linux). L'étape R226 de patch + tests a réussi sur les trois versions. Les tests locaux ciblés avaient donné 41 passed ; les tests CI rejouent les adaptateurs Alpaca Liquidity, Alpaca Corporate Actions, Twelve Data et Telegram avec refus des redirections 3xx. Aucun credential réel ni appel fournisseur réel n'a été utilisé.

R225 (FORCE RLS heartbeat email, tête Alembic `d225e3a12026`) reste également vert, avec backup/restore, R210 et R211 sur les trois versions. Neon online reste skipped par la confirmation manuelle ; aucune migration Neon, aucun changement de `main`, aucun déploiement et aucun ordre Paper/Live.


## R227 — prochaine porte : identité non forgeable des workers

R225 et R226 sont validés en CI. L'audit a documenté une limite du rôle worker partagé : `app.worker_id` est un GUC que ce même rôle peut définir. Un design R227 propose des logins PostgreSQL distincts par instance, un mapping control-plane protégé et une fonction `SECURITY DEFINER` basée sur `session_user`, avec tests A/B et révocation. Il n'est pas implémenté tant que le secret manager/KMS et le modèle d'orchestration par instance ne sont pas définis.

Rapport : [R227 worker instance principal design](R227-WORKER-INSTANCE-PRINCIPAL-DESIGN-2026-12-17.md). La prochaine priorité d'audit reste la revue exhaustive des sorties externes restantes et des modèles, sans déploiement réel.
