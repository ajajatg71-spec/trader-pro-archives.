# Trader Pro 2.0

Projet de refonte institutionnelle du moteur Trader Pro V1 vers une architecture modulaire, PostgreSQL, moteur de marché/quantitatif/stratégies/risque/exécution et interface React/PWA.

## État de référence

- **État consolidé au 30 novembre 2026 :** [rapport global des 12 phases](ci/TRADER-PRO-2.0-GLOBAL-STATUS-2026-11-30.md).
- **Architecture SaaS et sécurité :** [R120 — architecture, décisions et portes de sortie](ci/R120-SAAS-READINESS-ARCHITECTURE.md).
- **Revue de routes :** [R120-C — classification et limites de sécurité](ci/R120-C-ROUTE-SECURITY-REVIEW.md).
- **Prévol de déploiement client :** [R120-B2-G — rapport de validation](ci/R120-B2-G-DEPLOYMENT-PREFLIGHT.md).
- **Cycle de vie client :** [R120-D — conception](ci/R120-D-ACCOUNT-LIFECYCLE-DESIGN.md), [D1/D2 — jetons et outbox chiffrée](ci/R120-D1-D2-IMPLEMENTATION.md), [D3/D4/D5 — routes, worker et transitions](ci/R120-D3-D4-D5-LIFECYCLE.md) et [D6 — export et suppression contrôlée](ci/R120-D6-EXPORT-AND-DELETION-DESIGN.md).
- **Dernière mise à jour D6/E3 :** [ledger d'export D6, rôle worker dédié, RLS et adaptateur SIGTERM/SIGINT, validation #274](ci/R120-D6-E3-INCREMENT-2026-11-30.md).
- **Restauration et frontend :** [R120 #160 — PG16/18, sauvegarde/restauration complète, 23 tests React/PWA par version](ci/R120-R160-RESTORE-FRONTEND-VALIDATION-2026-11-30.md).
- **Dernière progression parallèle :** [R165 — sécurité des routes, supervision worker et export D6](ci/R120-R165-THREE-TRACKS-2026-12-01.md).
- **Observabilité :** [R120-E1 — readiness et logs sûrs](ci/R120-E1-READINESS-AND-WORKER-LOGGING.md) et [R120-E2 — santé de l'outbox et runbooks](ci/R120-E2-OUTBOX-HEALTH-AND-RUNBOOKS.md).

## Preuves CI récentes

- [R114 — intégration PostgreSQL, frontend et Docker](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46267512273).
- [PostgreSQL 18 — compatibilité et sauvegarde/restauration](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46266913986).
- [R119 #2 — 1 081 tests de régression, PostgreSQL, npm typecheck/build, Docker et Portfolio Lab](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46308194586).
- [R120 #121 — identité, sessions, séparation client, RLS, isolation HTTP et prévol](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46350103839).
- [R120 #125 — jetons HMAC, outbox chiffrée, PostgreSQL 16 et 123 tests](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46437587892).
- [R120 #126 — cycle de vie client, worker email, transitions et 129 tests](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46490983770).
- [R120 #127 — readiness, logs sûrs et 131 tests](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46492431428).
- [R120 #128 — export interne D6, PostgreSQL 16 et 133 tests](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46493131725).
- [R120 #133 — outbox health E2, due-retry SLA et 136 tests](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46496806690).
- [R120 #140 — matrice PostgreSQL 16/18, migrations, RLS, isolation HTTP, template `.env.example` et archive assainie (136 tests par version)](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46523852839).
- [R120 #141 — paquet développeur complet et archive de revue assainie](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46524599802).
- [R120 #158 — restauration complète du schéma PG16/18 après correction du contrôle de tables](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46531037044).
- [R120 #160 — 154 tests R120 et 23 tests frontend/PWA par version, restauration complète et inventaire assaini](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46531914394).
- [R120 #164 — heartbeat périodique E3 pendant les appels fournisseur, 155 tests R120 et restauration complète PG16/18](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46534185764).
- [R120 #268 — rôle worker dédié, transitions outbox RLS, ledger D6 et restauration complète PG16/18](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46547421668).
- [R120 #274 — adaptateur SIGTERM/SIGINT, identité d'instance, 37 tests D6/E5/E3 par version et restauration PG16/18](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46548508354).

Branche active : `ci/r120-saas-readiness`. Les travaux restent isolés dans la PR brouillon #1 vers `main`.

Dernière preuve CI de référence : **R120 #274 — PG16 et PG18 SUCCESS**. Le résultat ne signifie pas que le service client, le worker email ou l'export D6 sont déployés en production.

## Frontières de sécurité non négociables

- Ne pas fusionner la PR ni modifier `main` sans décision explicite distincte.
- Ne pas modifier Neon Production pendant les validations.
- Garder `TRADER_CUSTOMER_API_ENABLED=false` tant que le déploiement réel, les secrets et le proxy de confiance n'ont pas été validés.
- Alpaca Paper uniquement ; aucun ordre de trading n'est couvert par R120.
- Le mode Live reste désactivé et hors du périmètre actuel.

## Règle de reprise

Lire le rapport global daté et les preuves CI avant toute intervention. Ne pas rejouer une phase déjà validée sans régression ou changement de code justifié. Les résultats d'un environnement CI jetable ne doivent jamais être présentés comme une validation de production.
