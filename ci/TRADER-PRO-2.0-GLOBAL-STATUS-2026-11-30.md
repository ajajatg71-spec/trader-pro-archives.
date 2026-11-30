# Trader Pro 2.0 — état global vérifié

Date de référence : **30 novembre 2026**  
Branche de travail : `ci/r120-saas-readiness`  
HEAD de référence : suivre le HEAD live de `ci/r120-saas-readiness` (actualisé à chaque lot)  
PR : [#1 — R120 SaaS tenant isolation](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1) — brouillon, ouvert, non fusionné.

## Synthèse exécutive

Le projet a dépassé le stade de prototype local. Les fondations backend, PostgreSQL/Alembic, la PWA React/TypeScript, l'image Docker, les sauvegardes/restaurations en CI, les contrôles d'authentification et une première frontière SaaS multi-tenant sont documentés et testés dans des environnements isolés.

**Les lots techniques R120 B1/C1/C2/B2-A à B2-G, D1 à D6 et E1 à E2 sont validés dans les environnements CI définis.** Les tests d'inscription/récupération et l'export interne sont validés en CI mais restent désactivés/non exposés en production. Cela ne représente pas le degré de préparation à une ouverture SaaS publique.

Je ne donne pas artificiellement un pourcentage global de 90 % au produit entier : les critères d'une mise en production SaaS, les opérations Paper réelles, l'activation réelle des parcours de récupération/inscription, le monitoring hébergé, les revues sécurité/confidentialité et le déploiement effectif ne sont pas validés. Les déclarer terminés serait inexact.

## Tableau des 12 phases

| Phase | État vérifié au 30/11/2026 | Éléments acquis | Ce qui reste réellement ouvert |
|---|---|---|---|
| 1 — Audit, sauvegarde, sécurité, non-régression | **Avancé, revue initiale validée** | Comparaison V1 de six modules financiers, contrôles auth/risk, audits R115/R120, sauvegarde/restauration en CI | L'archive V1 originale n'est pas disponible pour refaire une comparaison exhaustive ; revue indépendante complète des flux/sinks restante |
| 2 — Backend FastAPI modulaire | **Clos pour le périmètre défini** | Composition app, routers/services, dépendances injectées, six modules de calcul historiques conservés | Séparation complète des workers et exploitation distribuée relève de la phase 11 |
| 3 — PostgreSQL, SQLAlchemy, Alembic | **Validé en CI isolée** | PostgreSQL 16 et 18, migrations, tests d'intégration, backup/restore et vérification de contenu ; R120 atteint `7d120d1a2026` sur PG16 | Aucun schéma de Neon Production n'a été modifié ; migration sur l'environnement hébergé reste une opération contrôlée à part |
| 4 — Market Data Engine | **Implémenté, validation fournisseur incomplète** | Provider chain, pagination Alpaca, timestamps, calendrier XNYS, couverture de séances, contrôles de fraîcheur et diagnostics | Deuxième fournisseur réel/failover opérationnel, monitoring persistant et revue complète des données ajustées |
| 5 — Quantitative Engine | **Implémenté, validation empirique ouverte** | Parité historique, diagnostics multi-actifs, métriques de risque et calculs de recherche | Validation indépendante sur données historiques réelles, provenance, biais et robustesse multi-univers/régimes |
| 6 — Multi-strategy Engine | **Implémenté, exploitation Paper non certifiée** | Stratégies déterministes, registre, pipeline de propositions et garde-fous de sélection | Exécution multi-compte réelle, approbation et cycle complet Paper |
| 7 — Risk Management institutionnel | **Socle implémenté et testé** | Pause durable, barrières d'approbation, contrôles liquidité, partial fills, idempotence et durcissements concurrence | Exercices opérationnels sur compte Paper réel et validation de politiques sous données de marché réelles |
| 8 — Execution & reconciliation | **Socle logiciel avancé, cycle réel incomplet** | Ordres/fills persistés, inbox d'événements, retry/backoff, dead-letter, récupération ambiguë, réconciliation et protections Paper | Worker non déployé ; cycle authentifié d'ordre/fill/annulation/réconciliation Paper non exécuté dans le lot actuel |
| 9 — Backtesting & OOS | **Méthodes avancées présentes, preuve marché ouverte** | 7 stratégies portefeuille et 43 règles mono-actif, walk-forward, Newey-West/HAC, Bonferroni, stress coûts et attribution de régimes | Résultats sur historiques réels ajustés, survivorship/look-ahead, spread, liquidité, concentration et validation indépendante |
| 10 — Interface React/TypeScript/PWA | **Build de production validé** | `npm ci`, typecheck TypeScript, build Vite, artefact frontend, Docker et 8 espaces de travail | Tests utilisateurs, navigateurs mobiles/installabilité PWA et déploiement sur hébergement réel |
| 11 — Docker, workers, monitoring, backups | **Runtime et sauvegarde validés en CI** | Conteneur non-root, filesystem root read-only, health check, volume persistant, image Docker, backup/restore PG16/18 | Déploiement worker, dashboards, alertes, runbooks, rotation des secrets et exercices de restauration hébergés |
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
| D6 export interne | Service JSON allowlisté, scope propriétaire, secrets exclus, limites de volume ; aucun endpoint public |
| E1 readiness et logs sûrs | `/ready` fail-closed sur PostgreSQL ; compteurs worker sans PII |
| E2 santé outbox | Pending dû, âge du plus ancien message dû, baux expirés, dead-letter ; alertes agrégées sans PII |

**Preuve finale :** [GitHub Actions R120 run #133](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46496806690) — succès sur PostgreSQL 16, commit `8f477a28bf3fbc368dd78f8d08853521743ed0e2`.

- PostgreSQL 16 : chaîne Alembic jusqu'à `7d120d1a2026`, RLS FORCE, privilèges du rôle client et préservation des lignes legacy vérifiés.
- Suite ciblée R120 : **136 passed, 1 warning non bloquant, 0 failed**.
- Isolation HTTP : deux utilisateurs synthétiques, données privées séparées, accès inter-tenant par identifiant de compte/ordre masqué en 404.
- Inventaire statique : **298 fichiers, 73 routes, 17 montages, 25 candidats modèles, 400 candidats de sorties externes, 0 erreur AST**.
- Artefact source/inventaire #133 : ID `15415271742`, SHA-256 `3f68b369ea0e06a870ca39b97410bec7f64a193592105c3f0288912039432bf8`.

Les 400 sorties externes et les 73 routes restent des **candidats à revue**. Un inventaire AST sans erreur n'est pas un audit de sécurité exhaustif.

## Preuves de référence des lots précédents

- [R114 — validation complète PG16, Python, TypeScript/Vite, Docker](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46267512273).
- [PostgreSQL 18 — migrations, 12 tests d'intégration, backup/restore](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46266913986).
- [R115/R116 — durcissement sécurité et régression](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46269670415).
- [R119 — Portfolio Lab, régression, build frontend et Docker runtime](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46308194586).
- [R120 — isolation SaaS finale](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46350103839).

Les résultats de ces exécutions sont isolés CI. Ils ne constituent pas une preuve de fonctionnement de Neon Production, d'un hébergeur réel ou d'une connexion broker actuelle.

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


## Mise à jour livraison R120 — 30 novembre 2026 (validation CI en attente)

- Le modèle `.env.example` est ajouté à la reconstruction de la source, avec toutes les variables Compose et aucun secret réel.
- Les options client/lifecycle/email sont transmises à Compose mais restent à `false` par défaut.
- Le paquet de revue est assemblé depuis un staging temporaire et contrôlé pour exclure `.orig`, `history.jsonl`, `.tsbuildinfo`, les vrais fichiers `.env` et les variantes locales.
- Le workflow R120 est élargi à PostgreSQL 16 et 18. Chaque version utilise un service CI jetable et un artefact séparé.
- Ces changements sont en attente du résultat du workflow déclenché par le commit de livraison. Ils ne constituent pas encore une validation PG18 R120 ni une validation Neon.
