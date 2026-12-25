# Trader Pro 2.0 — audit maître de l'existant et état de référence

Date de contrôle : **9 décembre 2026**
Branche : `ci/r120-saas-readiness`
Commit du code validé par la CI #488 : `4579b7bc6e9dee29489b7e0d9454c3bba630e3b0`
PR : [#1 — ouverte, brouillon, non fusionnée](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1)

## 1. Résultat exécutif

Les chantiers de recherche continue, de risque, de multi-devises, de bridge stratégie/API, d'isolation synthétique et de SaaS R120 existent déjà et disposent de preuves CI. Ils ne doivent pas être reconstruits ni retestés sans changement de code ou régression identifiée.

Le défaut concret détecté est une dérive du runner Neon et de sa documentation : le runner visait une tête Alembic antérieure à l'intégration R205. Ce point a été corrigé dans ce lot. La migration Neon distante reste manuelle et n'a pas été tentée depuis le correctif.

## 2. Inventaire et déduplication

- 360 entrées dans l'arbre Git, dont **329 blobs** suivis.
- **329 empreintes uniques sur 329** : aucun doublon de fichier strictement identique octet pour octet.
- PR #1 : **328 fichiers modifiés**, 21 514 additions et 1 suppression.
- **826 commits d'avance sur `main`, 0 commit de retard** au moment de cette mise à jour documentaire.
- Neuf workflows présents. R120 est le workflow de la branche active ; R113/R114/R119 restent ciblés sur leurs branches historiques dédiées. Le workflow Alpaca Paper est séparé et manuel.

### Décision de déduplication

**Aucun fichier n'a été supprimé.** Les patches, fragments base64, archives et rapports portent des empreintes distinctes et servent à reconstruire/tester la source issue de l'archive V1 et des incréments R113–R120. Les supprimer par ressemblance de nom risquerait de casser la reconstruction et la traçabilité.

Les rapports datés sont des pièces justificatives incrémentales, pas des copies octet pour octet. Ce document devient le point d'entrée courant ; les rapports précédents restent conservés comme historique. Le README renvoie désormais vers ce rapport maître.

## 3. Travaux déjà réalisés — ne pas recommencer

| Domaine | Travaux attestés | Limite réelle |
|---|---|---|
| SaaS R120 | B1, C1/C2, B2-A à B2-G, identité, sessions, API client, FORCE RLS, runtime et prévol | Validés en CI ; pas de déploiement client réel, drapeau API désactivé |
| Cycle de vie client | Jetons HMAC, outbox chiffrée, D3-D5, ledger D6, heartbeat E3 | Pas de fournisseur email/KMS/stockage objet réellement configuré |
| Workers | Claims séquentiels, monitoring API, métriques outbox, Compose, SIGTERM/SIGINT | Code et tests livrés ; pas de worker email ou superviseur hébergé en service réel |
| Recherche OOS | R196 : portefeuille continu entre folds, stress 1x/1,5x/2x, bootstrap circulaire | Implémenté et testé ; les résultats restent conditionnels aux hypothèses et aux données |
| Coûts et risque | R197/R199 : spread/impact/commissions proxy, participation max, drawdown, VaR/CVaR 95 %, bootstrap | Implémenté et testé ; pas de carnet complet, partial fills ou calibration institutionnelle empirique |
| Registre / holdout logiciel | Registre d'expériences, empreintes, verrouillage des familles, anti-réutilisation | Verrou logique présent ; pas d'isolation physique du véritable dataset final |
| Portefeuille continu multi-devises | R203 : cash par devise, conversions FX horodatées, valorisation, checkpoints et reprise | Implémenté et testé en moteur continu |
| Corporate actions / univers | R202/R205 : splits, dividendes, idempotence, contrats point-in-time, référence active/inactive Massive | Intégration synthétique testée ; membres historiques complets et prix de règlement de radiation restent à sourcer |
| Bridge stratégie / API | R206/R207/R210 : catalogue de stratégies relié au moteur continu et route API de backtest | Contrat API validé en CI ; pas encore de validation quantitative sur historique complet licencié |
| Atomicité / isolation CI | R211 : 50 écritures CAS, course de création, volume synthétique, identités séparées, namespace Linux | Validé sur runners CI éphémères ; pas une attestation de l'hôte réel |
| Sécurité Massive | R212 : garde HTTPS de l'hôte et des redirections de pagination | Correctif et régressions documentés dans le rapport R206/R207 |
| Intégration fournisseur Massive | R213 : agrégats actions OHLCV, agrégats FX explicitement non-volume, lecteur quotidien `ProviderChain` optionnel et contrôle de fraîcheur XNYS | Intégration CI réussie ; couverture du plan partielle, pas de NBBO actions ni BBO FX, flag désactivé par défaut |

Les constats R202 sur l'absence de ledger multi-devises et de bridge décrivent l'état avant R203/R205/R206/R210 ; ils sont dépassés et ne doivent plus être inscrits comme tâches ouvertes.

## 4. CI #488 — preuve de référence actuelle

[GitHub Actions — run #488](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/48220020658), commit `4579b7bc6e9dee29489b7e0d9454c3bba630e3b0` : **SUCCESS** pour les cinq jobs.

| Job | Conclusion |
|---|---|
| PostgreSQL 16 | SUCCESS |
| PostgreSQL 18 | SUCCESS |
| PostgreSQL 19 | SUCCESS — canari expérimental |
| Isolation synthétique volume Docker / identités | SUCCESS |
| Namespace de montage Linux | SUCCESS |

Dans chaque lane PG16, PG18 et PG19, le bloc ciblé qui rassemble le moteur continu, le ledger multi-devises, le repository/checkpoints, le bridge stratégie et l'adaptateur Massive a exécuté **112 tests réussis**. Le contrôle R211 50 writers CAS + concurrent create a exécuté **2 tests réussis par lane**. Le canari frontend Node 26 / React 19.3 / Vite 8.4 / TypeScript 7 est également SUCCESS dans PG18.

La lane PG18 a terminé la chaîne Alembic complète. Les étapes Neon distantes ont été **SKIPPED**, conformément au garde manuel : le run a été déclenché par push, sans `workflow_dispatch` ni confirmation explicite. Aucun accès SQL à Neon n'a été tenté pendant #488.

### Neon : statut séparé de la CI PostgreSQL

Le run #473 a précédemment refusé la DSN épinglée avant connexion (`sslmode`, `host`, `database`, `username_present`, `password_present`). Le runner a depuis été aligné sur la tête `a120c0ffee01` et 17 tables FORCE RLS, avec tests offline et migration distante manuelle uniquement. La branche de validation Neon n'est toujours pas migrée/validée ; le quota Free précédemment relevé dépassait l'active-time inclus. **Un job CI vert ne doit pas être interprété comme une validation Neon.**

Le canari PG19 est expérimental ; la cible opérationnelle principale reste PG16/PG18. Les tests de volumes et d'identités sont effectués sur runners éphémères, non sur l'hôte réel.

### R213 : adaptateur Massive et fraîcheur XNYS

- Le client Massive expose des agrégats historiques actions et FX avec pagination, validation des champs et contrôle des dates/timestamps. Les nombres FX issus des agrégats ne sont jamais présentés comme volume négocié.
- Le lecteur quotidien est raccordé au `ProviderChain` existant, comme source secondaire **opt-in** ; le démarrage applicatif garde `TRADER_MARKET_DATA_MASSIVE_ENABLED=false` par défaut. La source n'est pas activée et aucune clé Massive n'est configurée dans l'environnement de l'application.
- Les barres quotidiennes Massive datées 21:00 ET la veille de la séance utilisent leur étiquette de séance XNYS documentée pour le contrôle de fraîcheur ; le timestamp brut du fournisseur reste inchangé. La séance incomplète est rejetée avant clôture ; les timestamps des autres fournisseurs ne sont pas modifiés.
- Contrôles de données par échantillons : SPY daily a répondu sur des dates échantillons 2020, 2024 et 2025 ; SPY 5 minutes et EURUSD 1/5 minutes ont répondu sur des échantillons du 8 décembre 2025. Ce n'est pas une preuve de couverture complète de l'univers ou de toute la profondeur historique.
- Limites du plan confirmées : SPY daily 2015, les quotes historiques NBBO actions et les quotes BBO FX ont renvoyé NOT_ENTITLED ; une autre requête SPY intraday a rencontré une limite de débit. Les agrégats FX ne remplacent donc pas les quotes bid/ask exécutables et point-in-time nécessaires à l'exécution et à la calibration des spreads.

### R214 : licence fournisseur et coût d'exploitation

[Revue R214 des prix, endpoints et licences](ci/R214-MARKET-DATA-VENDOR-LICENSING-REVIEW-2026-12-09.md). Elle confirme que les plans individuels ou internes à 50–100 USD/mois ne constituent pas une licence de redistribution pour un SaaS client. Les options publiques de commercialisation observées commencent beaucoup plus haut (par exemple Twelve Data Venture à 499 USD/mois ou Massive Stocks Business à 2 499 USD/mois ; l'offre Business FX Massive doit être chiffrée séparément). EODHD indique 399 USD/mois pour l'usage commercial interne et 2 499 USD/mois pour Enterprise, avec un Custom plan nécessaire pour certains partages clients. Ces offres ne prouvent pas à elles seules la couverture NBBO/BBO ou la qualité d'exécution recherchée.

Décision : ne pas acheter, ne pas configurer de secret et ne pas activer un fournisseur avant d'avoir choisi explicitement l'usage (R&D interne ou affichage client), obtenu la licence écrite et vérifié la matrice de couverture des données.

## 5. Correctifs apportés par cet audit

1. Runner Neon aligné sur la tête Alembic `a120c0ffee01` et les 17 tables FORCE RLS.
2. Test anti-dérive ajouté : la tête attendue, la migration a120 et les trois tables ajoutées après B2-E doivent rester cohérentes.
3. Contact Neon distant bloqué sur push ; désormais il exige workflow_dispatch, la branche R120 exacte, PostgreSQL 18 et `confirm_neon_validation_migration=true`.
4. Résumé de job ajouté pour afficher le vrai `steps.neon_validation.outcome` : SUCCESS, FAILED ou SKIPPED, même si les tests jetables continuent après échec externe.
5. README et runbook Neon actualisés ; les anciens rapports restent disponibles comme historique et ne sont pas supprimés.
6. R213 intégré au `ProviderChain` existant, avec activation opt-in, défaut désactivé et garde de fraîcheur XNYS spécifique aux agrégats Massive.
7. R214 documente les prix publics, les licences et les limites de couverture des fournisseurs ; aucune souscription ni activation n'est faite par l'audit.

Aucun secret GitHub n'a été modifié, aucun mot de passe n'a été récupéré et aucune migration Neon n'a été lancée. Les changements de code R213 ont passé les validations #488 ; les commits documentaires ultérieurs ne changent pas le code exécuté.

## 6. Vrais chantiers encore ouverts — sans doublons

| Priorité | Blocage | Condition de clôture |
|---|---|---|
| P0 | Couverture de marché + licence commerciale | R213 fournit déjà le lecteur Massive optionnel. R214 montre qu'aucun forfait public de 50–100 USD/mois ne prouve à la fois les droits SaaS, la profondeur historique et les quotes NBBO/BBO requises. Confirmer l'usage interne vs affichage client, obtenir un devis/licence écrit et vérifier la couverture avant toute activation |
| P0 | Holdout final réellement isolé | Dataset réel, volume distinct, identité évaluateur dédiée et preuve que les workers/research ne le montent pas |
| P1 | Univers historique et règlement de radiation | Source complète des membres historiques, dates d'annonce et prix de règlement des titres radiés |
| P1 | Hôte de déploiement et volumes réels | UID/GID effectifs, ownership, volumes persistants et mountinfo vérifiés sur l'hôte réel |
| P1 | Worker email exploité | Fournisseur concret, idempotence contractuelle, secrets/KMS, superviseur, dashboards, alertes et exercices arrêt/reprise |
| P1 | Connexion Alpaca Paper | Smoke read-only exécuté manuellement avec secrets configurés ; aucun ordre nécessaire |
| P1 | Neon validation distante | DSN GitHub incorrect et quota du projet validation dépassé ; correctif offline prêt, migration distante non autorisée/validée |

## 7. Garde-fous et règle de reprise

- PR #1 reste ouverte en brouillon ; `main` n'est ni modifiée ni fusionnée.
- Neon Production n'est ni migrée ni modifiée ; runner distant limité à la branche validation, avec confirmation manuelle.
- Aucun ordre Paper ou Live n'a été soumis. Le mode Live reste désactivé.
- Ne pas reconstruire R196/R197/R199/R203/R205/R206/R210/R211.
- Ne pas relancer des tests verts sans changement source justifié.
- Avant tout nouvel incrément, vérifier code, patches, rapports, commits et dernière preuve CI ; ne coder qu'un défaut concret ou un blocage réellement ouvert.
- Un contrôle synthétique de CI n'est jamais présenté comme une validation de production.


## 8. Vérification du 18 décembre 2026 — R120/R227

La preuve CI la plus récente remplace #488 comme référence pour la matrice R120/R227 :

- Run [#50192646882](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50192646882), commit `3dd7b1301999707defa8276b6916cbbf7da9c8d6` : **SUCCESS global**.
- Les six jobs ont réussi : PostgreSQL 16, PostgreSQL 18, canari PostgreSQL 19, isolation du holdout synthétique, isolation du namespace Linux et allocation minimale du runner.
- Dans chaque matrice PG16/18/19 : Alembic jusqu'à `e227wip2026`, R219 (**179 passed, 1 warning**), R221 (**1 passed**), R227 (**3 passed**), backup/restore, R210 (**11 passed, 1 warning**) et R211 (**2 passed**) sont réussis.
- R215/R217/R218/R219/R220/R222/R223/R223.1/R224/R228 ont également franchi leurs contrôles de source, de tests ou d'intégration synthétique indiqués dans le [rapport R227 du 18 décembre](R227-CI-VALIDATION-2026-12-18.md).

### Statut qui ne change pas malgré le vert CI

- Neon en ligne reste **SKIPPED** (validation manuelle/confirmation explicite et branche/quota disponibles requis). Aucune migration Neon n'a été exécutée.
- Aucun KMS/secret manager réel, compte Paper client réel, worker supervisé hébergé ou hôte de production n'est attesté.
- `reconciliation_complete` reste faux tant que solde d'ouverture certifié, watermark tardif et cycle de vie des positions ne sont pas prouvés.
- Le holdout validé est synthétique ; le dataset réel et son volume isolé ne sont pas encore attestés.
- Les licences commerciales et les droits des données de marché restent à confirmer avant l'affichage client.

La validation CI multi-PostgreSQL et l'anti-usurpation R227 sont donc terminées dans leur périmètre automatisé. Cela ne doit pas être confondu avec la mise en service SaaS réelle. L'estimation indicative selon les 12 phases pondérées également est de 84,2 % ; la méthode et les raisons de chaque score sont consignées dans [le rapport R227 du 18 décembre](R227-CI-VALIDATION-2026-12-18.md). Le seuil demandé de 85 % n'est donc pas atteint de façon défendable ; plusieurs portes de livraison externes restent ouvertes.
