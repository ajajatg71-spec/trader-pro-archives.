# Trader Pro 2.0 — audit maître de l'existant et état de référence

Date de contrôle : **9 décembre 2026**
Branche : `ci/r120-saas-readiness`
HEAD audité avant corrections : `9da89d35aec4dcc22c6dce03d2e43c00c029c2fa`
PR : [#1 — ouverte, brouillon, non fusionnée](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1)

## 1. Résultat exécutif

Les chantiers de recherche continue, de risque, de multi-devises, de bridge stratégie/API, d'isolation synthétique et de SaaS R120 existent déjà et disposent de preuves CI. Ils ne doivent pas être reconstruits ni retestés sans changement de code ou régression identifiée.

Le défaut concret détecté est une dérive du runner Neon et de sa documentation : le runner visait une tête Alembic antérieure à l'intégration R205. Ce point a été corrigé dans ce lot. La migration Neon distante reste manuelle et n'a pas été tentée depuis le correctif.

## 2. Inventaire et déduplication

- 357 entrées dans l'arbre Git, dont **326 blobs** suivis.
- **326 empreintes uniques sur 326** : aucun doublon de fichier strictement identique octet pour octet.
- 325 fichiers modifiés dans la PR, 20 708 additions et 1 suppression au snapshot audité.
- 802 commits d'avance sur `main`, 0 commit de retard au snapshot.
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

Les constats R202 sur l'absence de ledger multi-devises et de bridge décrivent l'état avant R203/R205/R206/R210 ; ils sont dépassés et ne doivent plus être inscrits comme tâches ouvertes.

## 4. CI #473 — preuve et réserve

[GitHub Actions — run #473](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/48213645303), commit `9da89d35aec4dcc22c6dce03d2e43c00c029c2fa` :

| Job | Conclusion |
|---|---|
| Isolation synthétique volume Docker / identités | SUCCESS |
| Namespace de montage Linux | SUCCESS |
| PostgreSQL 16 | SUCCESS |
| PostgreSQL 18 | SUCCESS |
| PostgreSQL 19 | SUCCESS — canari expérimental |

Le canari Node 26 / React 19.3 / Vite 8.4 / TypeScript 7 a réussi dans la lane PG18. Le test offline du runner Neon a exécuté 17 tests de garde dans cette même lane.

### Réserve Neon : le job vert ne signifiait pas migration réussie

Les logs du job PostgreSQL 18 contiennent `Refusing migration: pinned Neon DSN preflight mismatch (sslmode, host, database, username_present, password_present)`. L'étape était en `continue-on-error: true`, ce qui permettait au job global d'être vert malgré l'échec réel de ce sous-contrôle.

Le runner vérifie la chaîne avant de créer le moteur SQLAlchemy ; aucun accès SQL, aucune connexion à la base, aucune migration et aucune écriture Neon n'ont eu lieu.

### Dérive de version trouvée

Le workflow reconstruit la source et exécute Alembic jusqu'à `a120c0ffee01`, enfant de `9f120e3a2026`. Le runner en ligne attendait encore `9f120e3a2026` comme tête finale et ne contrôlait que les 14 tables B2-E.

Trois tables plus récentes étaient oubliées dans son postflight FORCE RLS : `customer_email_outbox`, `customer_export_jobs` et `research_continuous_portfolio_states`. Ce défaut est corrigé dans le commit d'audit : nouvelle tête `a120c0ffee01`, 17 tables, migration a120 exigée et test anti-dérive ajouté.

Le projet Neon de validation `trader-pro-ci-validation-2026-11-26` a atteint 4 172 secondes d'active time sur la période du 1 décembre 2026 au 1 janvier 2027, contre un quota Free précédemment vérifié de 3 600 secondes. Aucun upgrade n'a été acheté et aucun secret GitHub n'a été changé.

## 5. Correctifs apportés par cet audit

1. Runner Neon aligné sur la tête Alembic `a120c0ffee01` et les 17 tables FORCE RLS.
2. Test anti-dérive ajouté : la tête attendue, la migration a120 et les trois tables ajoutées après B2-E doivent rester cohérentes.
3. Contact Neon distant bloqué sur push ; désormais il exige workflow_dispatch, la branche R120 exacte, PostgreSQL 18 et `confirm_neon_validation_migration=true`.
4. Résumé de job ajouté pour afficher le vrai `steps.neon_validation.outcome` : SUCCESS, FAILED ou SKIPPED, même si les tests jetables continuent après échec externe.
5. README et runbook Neon actualisés ; les anciens rapports restent disponibles comme historique et ne sont pas supprimés.

Ce lot ne modifie aucun secret GitHub, ne récupère aucun mot de passe et ne lance aucune migration Neon. Le nouveau correctif devra passer la CI sur le prochain commit.

## 6. Vrais chantiers encore ouverts — sans doublons

| Priorité | Blocage | Condition de clôture |
|---|---|---|
| P0 | Données historiques OHLCV actions, FX intraday et bid/ask de qualité | Choisir un fournisseur/plan et vérifier couverture, qualité, licences et provenance avant de développer un adaptateur supplémentaire |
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
