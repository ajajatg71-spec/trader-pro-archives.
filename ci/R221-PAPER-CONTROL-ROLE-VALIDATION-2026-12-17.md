# R221 — validation du rôle de contrôle du worker Paper client

Date : 17 décembre 2026  
Branche : `ci/r120-saas-readiness`  
Commit validé : `28b27f431998647bb5ceb509f629ba343bf20b5f`  
Workflow : [R120 run #554](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49944870022)  
PR : [#1 — ouverte, brouillon, non fusionnée](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1)

## Décision

**R221 validé par la matrice PostgreSQL 16, 18 et 19.** Le worker de synchronisation Paper dispose maintenant d'une identité de contrôle distincte du rôle de file et des identités d'application/administration. Le rôle de contrôle est limité aux opérations de lecture et d'écriture nécessaires à la synchronisation d'un compte explicitement lié à un job et à son bail courant. Les contrôles RLS, fencing, grants et refus d'accès croisé ont réussi dans les trois lanes.

Ce résultat valide le contrat PostgreSQL synthétique et la reconstruction du code dans la CI. Il ne valide pas encore un déploiement hébergé, un KMS réel, des identifiants client, ni une synchronisation distante de compte réel.

## Résultats CI #554

Les cinq jobs sont terminés avec succès :
- PostgreSQL 16 : succès ;
- PostgreSQL 18 : succès ;
- PostgreSQL 19 : succès (canari de compatibilité) ;
- isolation du volume holdout synthétique : succès ;
- isolation du namespace Linux et des identités/montages : succès.

Dans chaque lane PostgreSQL :
- tests de régression R120 ciblés : **174 réussis**, un avertissement non bloquant ;
- tests PostgreSQL R219 : **5 réussis**, un avertissement non bloquant ;
- test PostgreSQL R221 du rôle de contrôle et de l'isolation par compte : **1 réussi** ;
- contrats R210 : **11 réussis**, un avertissement non bloquant ;
- atomicité/concurrence R211 : **2 réussis** ;
- sauvegarde/restauration du schéma complet : succès ;
- inventaire statique : contrôle d'intégrité réussi ;
- modèle d'environnement/Compose et prévol fail-closed : succès.

La chaîne Alembic se termine sur `c221d7e4c801`. La sauvegarde/restauration confirme la conservation des données legacy, des checkpoints de portefeuille continu, des politiques FORCE RLS, des triggers de fencing, des index et des politiques des tables de file et heartbeat Paper.

## Contrôles de sécurité R221

- Le login worker dédié n'hérite pas automatiquement des privilèges du rôle de contrôle ; l'adhésion est utilisable par `SET ROLE` uniquement.
- Le rôle de contrôle est NOLOGIN, non-superuser, sans création de rôles/base, sans héritage et sans BYPASSRLS.
- Le rôle de contrôle ne peut résoudre qu'une enveloppe d'identifiants rattachée au compte demandé et actif.
- Les lectures d'identité, de credentials et les écritures de snapshots/ordres/fills/audit sont filtrées par le compte, le job, l'identité worker et le jeton de bail.
- Le worker ne reçoit pas les permissions d'administration, les colonnes de secrets en clair, les hashes d'authentification, les comptes étrangers ou les mutations de courtage.
- Les invariants d'ordre/fill et les transitions de job restent vérifiés côté base ; les baux périmés et les jetons de fencing invalides sont refusés.
- Le service Compose reste opt-in, profil `paper-sync-worker`, avec système de fichiers en lecture seule, capacités supprimées, `no-new-privileges`, et sans transmission des clés Alpaca globales.

## Limites restantes — aucune mise en production déclarée

1. **KMS/secret manager** : le contrat d'adaptateur est défini, mais aucune implémentation réelle n'a été sélectionnée ni connectée. Le factory reste externe et fail-closed.
2. **Identité workload et déploiement** : aucun fournisseur cloud, gestionnaire de secrets, DNS, certificat TLS, proxy inverse, orchestrateur ou service persistant hébergé n'a été configuré/recetté.
3. **Provisionnement client** : aucun compte client réel ni secret Alpaca n'a été ajouté. Aucun appel de synchronisation authentifié à un compte client réel n'a été effectué.
4. **Réconciliation comptable** : `reconciliation_complete` reste explicitement faux. Les soldes/equity, cash, positions, ordres, fills, frais, activités, pagination et événements tardifs ne sont pas encore rapprochés avec une preuve de complétude.
5. **Frontend** : le bundle client et ses tests sont validés en CI isolée, pas dans un navigateur sur un déploiement hébergé.
6. **Données fournisseurs** : aucune licence commerciale/redistribution supplémentaire n'a été achetée ou attestée. Massive reste désactivé par défaut ; ne pas exposer de données brutes à des clients sans droits documentés.
7. **Neon** : l'étape online reste non exécutée/manuelle. Aucun projet ou compute Neon n'a été activé ni facturé par ce run.

## Garde-fous

- Aucun ordre Paper, annulation ou remplacement n'a été envoyé.
- Aucun ordre Live, aucune activation Live, aucun changement de compte de courtage.
- Aucun accès Neon en ligne ni dépense.
- `main` n'a pas été modifiée ; la PR #1 reste ouverte en brouillon et non fusionnée.

**Prochaine porte technique :** compléter la réconciliation comptable read-only des comptes Paper (avec pagination et fraîcheur explicites), ajouter les tests de cohérence à deux comptes, puis seulement relier l'adaptateur KMS et l'identité workload du déploiement.