# Trader Pro 2.0

Projet de refonte institutionnelle du moteur Trader Pro V1 vers une architecture modulaire, PostgreSQL, moteur de marché/quantitatif/stratégies/risque/exécution et interface React/PWA.

## Intégration moteur externe

- **NautilusTrader :** [ADR d'intégration isolée, backtesting prioritaire, aucune exécution broker](ci/ADR-NAUTILUS-TRADER-INTEGRATION-2026-12-22.md). Proposition sur une branche dédiée; aucun déploiement ni changement de production.

## État de référence

- **R222 — réconciliation comptable Paper (17 décembre 2026) :** [rapport de la première passe](ci/R222-PAPER-ACCOUNTING-RECONCILIATION-2026-12-17.md). Les contrôles restent inconclusifs tant que le solde d’ouverture, le watermark des événements tardifs et le cycle de vie des positions ne sont pas démontrés.
- **R223 / quatre chantiers simultanés (17 décembre 2026) :** [checkpoint Alpaca Paper, Neon, PostHog et CI](ci/R223-FOUR-TRACK-CHECKPOINT-2026-12-17.md). Le nouveau patch R223 renforce la comptabilité des activités Paper ; migration Neon et SDK PostHog restent bloqués par quota/accès registres et sélection de projet.
- **État de référence vérifié le 9 décembre 2026 :** [rapport maître d'audit, preuves, déduplication et blocages](ci/TRADER-PRO-2.0-CURRENT-STATE-2026-12-09.md).
- **Audit frontend SaaS client du 14 décembre 2026 :** [R215 — incompatibilité du terminal historique avec l'API client, inventaire et travaux de raccordement](ci/R215-CUSTOMER-FRONTEND-BOUNDARY-AUDIT-2026-12-14.md).
- **Flux de données client Paper du 14 décembre 2026 :** [R216 — snapshots non rattachés aux comptes, absence de résolveur credentials multi-tenant et plan R217](ci/R216-CUSTOMER-PAPER-DATA-PROVISIONING-GAP-2026-12-14.md).
- **Historique des 12 phases au 1 décembre 2026 :** [rapport global historique conservé](ci/TRADER-PRO-2.0-GLOBAL-STATUS-2026-11-30.md).
- **Fournisseurs de données et licences commerciales :** [R214 — comparaison des prix, de la couverture et des droits d'utilisation](ci/R214-MARKET-DATA-VENDOR-LICENSING-REVIEW-2026-12-09.md).
- **Architecture SaaS et sécurité :** [R120 — architecture, décisions et portes de sortie](ci/R120-SAAS-READINESS-ARCHITECTURE.md).
- **Revue de routes :** [R120-C — classification et limites de sécurité](ci/R120-C-ROUTE-SECURITY-REVIEW.md).
- **Prévol de déploiement client :** [R120-B2-G — rapport de validation](ci/R120-B2-G-DEPLOYMENT-PREFLIGHT.md).
- **Cycle de vie client :** [R120-D — conception](ci/R120-D-ACCOUNT-LIFECYCLE-DESIGN.md), [D1/D2 — jetons et outbox chiffrée](ci/R120-D1-D2-IMPLEMENTATION.md), [D3/D4/D5 — routes, worker et transitions](ci/R120-D3-D4-D5-LIFECYCLE.md) et [D6 — export et suppression contrôlée](ci/R120-D6-EXPORT-AND-DELETION-DESIGN.md).
- **Dernière mise à jour D6/E3 :** [ledger d'export D6, rôle worker dédié, RLS et adaptateur SIGTERM/SIGINT, validation #274](ci/R120-D6-E3-INCREMENT-2026-11-30.md).
- **Restauration et frontend :** [R120 #160 — PG16/18, sauvegarde/restauration complète, 23 tests React/PWA par version](ci/R120-R160-RESTORE-FRONTEND-VALIDATION-2026-11-30.md).
- **Dernière progression parallèle :** [R165 — sécurité des routes, supervision worker et export D6](ci/R120-R165-THREE-TRACKS-2026-12-01.md).
- **Observabilité :** [R120-E1 — readiness et logs sûrs](ci/R120-E1-READINESS-AND-WORKER-LOGGING.md) et [R120-E2 — santé de l'outbox et runbooks](ci/R120-E2-OUTBOX-HEALTH-AND-RUNBOOKS.md).

## Preuve CI de référence

- [R120 run #488 — PostgreSQL 16/18/19, isolation synthétique du holdout et namespace Linux](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/48220020658) : cinq jobs terminés avec succès.
- Bloc moteur continu / ledger / bridge / Massive : **112 tests réussis par lane** PG16, PG18 et PG19 ; R211 atomicité : **2 tests réussis par lane**.
- Canari frontend Node 26 / React 19.3 / Vite 8.4 / TypeScript 7 : SUCCESS dans PG18. PostgreSQL 19 reste un canari expérimental.
- Le contrôle Neon a été SKIPPED comme prévu sur un événement push ; la migration Neon distante reste non validée et requiert le déclenchement manuel confirmé.

Branche active : `ci/r120-saas-readiness`. Les travaux restent isolés dans la PR brouillon #1 vers `main`.

Preuve CI courante : **R120 #488 — PG16, PG18, PG19, isolation synthétique du holdout et namespace Linux SUCCESS**. Neon distant reste distinct et non validé. Le résultat ne signifie pas que le service client, le worker email ou l'export D6 sont déployés en production.

## Frontières de sécurité non négociables

- Ne pas fusionner la PR ni modifier `main` sans décision explicite distincte.
- Ne pas modifier Neon Production pendant les validations.
- Garder `TRADER_CUSTOMER_API_ENABLED=false` tant que le déploiement réel, les secrets et le proxy de confiance n'ont pas été validés.
- Alpaca Paper uniquement ; aucun ordre de trading n'est couvert par R120.
- Le mode Live reste désactivé et hors du périmètre actuel.

## Règle de reprise

Lire le rapport global daté et les preuves CI avant toute intervention. Ne pas rejouer une phase déjà validée sans régression ou changement de code justifié. Les résultats d'un environnement CI jetable ne doivent jamais être présentés comme une validation de production.
