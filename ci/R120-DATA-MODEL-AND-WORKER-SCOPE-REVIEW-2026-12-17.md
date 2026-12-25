# R120 — revue des modèles de données et du périmètre des workers

Date : 17 décembre 2026  
Source : artefact `trader-pro-r120-complete-source-pg16` du run GitHub Actions #575, commit `c5b2ab000f39e7418a7ca0a956ac66d3606af8f1`. Archive vérifiée par SHA-256 : `bd6e5ccbf27af6b80fdc6c39a1363439840543c552906110050aed1119491ffd`.

## Portée et résultat des tests

L'inventaire AST contient 29 candidats de classes ORM (dont la classe déclarative `Base`), 0 erreur d'analyse. La revue a rapproché les modèles de `db/models.py`, des migrations RLS et des grants des rôles runtime.

Tests locaux sur la source extraite :
- Groupe de tests R120 identité, ownership, repositories, auth, host isolation, deployment preflight, D6, email worker, E5, E2, E3, Paper sync/reconciliation et opérateur : **205 passed, 4 skipped**. Les 4 tests PostgreSQL R225 sont ignorés localement faute des DSN admin et worker ; ils doivent passer dans les lanes CI.
- Les 4 tests PostgreSQL de `test_r120_b2_e_rls.py` n'ont pas pu être lancés localement : aucun `DATABASE_URL` n'est configuré dans cet environnement. Ils ne sont pas déclarés passés localement. Les preuves PostgreSQL réelles restent celles du run #575 : PG16, PG18 et PG19 réussis.

## Couverture de cloisonnement identifiée

La migration `5e120b2e2026_customer_data_rls.py` active FORCE RLS sur les 14 tables de la première frontière tenant :

- identité et comptes : `users`, `trading_accounts` ;
- secrets et données de compte : `broker_credentials`, `strategy_configs`, `orders`, `fills`, `account_snapshots`, `position_snapshots`, `strategy_proposals`, `risk_events`, `broker_event_inbox`, `reconciliation_runs`, `audit_events` ;
- recherche privée : `research_hypothesis_families`.

Les migrations ultérieures ajoutent FORCE RLS à `customer_email_outbox`, `customer_export_jobs`, `customer_paper_sync_jobs` et `customer_paper_worker_heartbeats`. La table `research_continuous_portfolio_states`, définie dans sa propre migration, possède également FORCE RLS et une politique combinant utilisateur propriétaire, compte courant et compte actif.

Les tables d'authentification, de contrôle global et de métadonnées qui ne relèvent pas de la frontière client ne sont pas accordées au rôle `trader_customer_runtime` dans la migration B2-E. Elles doivent rester accessibles uniquement par leurs rôles/services de contrôle dédiés.

## Finding — portée trop large du rôle email sur les heartbeats

La table `customer_worker_heartbeats` (heartbeat E3 du worker email, distincte de `customer_paper_worker_heartbeats`) reçoit dans la migration `9f120e3a2026_worker_runtime_and_export_jobs.py` les privilèges `SELECT, INSERT, UPDATE` pour le rôle `trader_customer_email_worker`, sans politique RLS propre à cette table.

Le service `record_customer_worker_heartbeat()` recherche et met à jour une ligne à partir du `worker_id` fourni. Le worker exige bien un identifiant technique stable et non personnel, mais le rôle SQL partagé peut théoriquement lire ou modifier les lignes d'autres instances si un processus compromis exécute du SQL direct ou usurpe un autre identifiant. Ce point ne donne pas accès aux données de trading client ; il permet en revanche de falsifier les signaux de supervision et de disponibilité.

**Sévérité proposée : moyenne, intégrité de la supervision / moindre privilège.** Pas de preuve d'exploitation ; finding statique à corriger avant d'utiliser plusieurs workers réels.

### R225 — correctif additif commité, validation CI en cours

1. Nouvelle migration `d225e3a12026`, enfant de la tête R221 `c221d7e4c801` ; aucune migration historique n'a été réécrite.
2. FORCE RLS activé sur `customer_worker_heartbeats`.
3. Le rôle opérateur historique reçoit un grant SELECT dédié pour le tableau de santé, révoqué lors du downgrade ; le rôle email worker reçoit une politique self-row fondée sur `app.worker_id`.
4. `record_customer_worker_heartbeat()` définit désormais `app.worker_id` en contexte transactionnel local avant le read/upsert.
5. Quatre tests PostgreSQL couvrent visibilité A/B, refus des écritures sans contexte, intégration du service et visibilité opérateur.
6. Le runner Neon est aligné sur la tête `d225e3a12026` et 20 tables FORCE RLS ; le runbook est actualisé. Aucune migration Neon n'a été lancée.

**Limite de sécurité importante :** `app.worker_id` est un GUC PostgreSQL personnalisé que le même rôle SQL peut lui-même définir. R225 protège le chemin applicatif normal et les erreurs de programmation, mais ne constitue pas une identité inviolable face à un worker compromis qui détient le login SQL partagé. Avant plusieurs workers non fiables en production, il faudra des identifiants PostgreSQL distincts par instance (ou un mécanisme équivalent de credential par instance validé par une fonction DB) et une politique fondée sur cette identité non forgeable.

## Autres observations de schéma

- Les colonnes `trading_account_id` des modèles historiques restent nullable pour compatibilité avec les anciennes lignes ; les repositories tenant-scoped et les politiques RLS excluent explicitement les lignes sans compte.
- Les contraintes `unique=True` historiques sur `client_order_id`, `broker_order_id`, `broker_fill_id`, `event_id` et `strategy_configs.name` sont globales. Elles ne constituent pas une fuite d'accès, mais elles peuvent imposer une unicité inter-comptes ; à examiner avant d'ouvrir ces objets à l'API SaaS en écriture. Aucun changement de contrainte n'est recommandé sans étude de migration des données legacy.
- `risk_control_state`, `system_safety_state`, les tentatives/TOTP d'authentification, `corporate_action_revisions`, les sessions et les jetons d'action restent des tables de contrôle/authentification ; elles ne doivent pas être ajoutées aux grants du rôle client par commodité.

## Décision

La séparation client principale est cohérente dans les migrations et la CI PG16/18/19. Le correctif R225 est maintenant inclus dans la branche, mais sa validation CI PostgreSQL 16/18/19 est encore en cours ; aucun succès n'est revendiqué à ce stade. La dette d'unicité globale héritée reste à documenter avant l'ouverture d'écritures multi-tenant. Aucun secret, fournisseur email réel, ordre broker, déploiement ou changement de base Neon n'a été utilisé.


## Résultat CI R225 — 17 décembre 2026

Le run #501573 a appliqué la migration R225 et passé les contrôles RLS sur les trois lanes PG16/PG18/PG19. Le groupe de régression du rôle email worker, incluant les tests A/B, a terminé avec **179 passed et 1 warning par lane**. Le job global a ensuite échoué sur un assertion backup/restore obsolète. Le workflow a été corrigé pour la tête `d225e3a12026` et le compteur de 16 tables dans le sous-ensemble testé. Le run [#50158262968 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50158262968) a ensuite validé **5/5 jobs**, dont backup/restore, R210 et R211 sur PG16/18/19, plus holdout et namespace Linux. La migration Neon en ligne est restée skipped par le garde manuel.
