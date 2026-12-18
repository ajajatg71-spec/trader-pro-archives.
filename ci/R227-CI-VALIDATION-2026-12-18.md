# R120 / R227 — validation CI consolidée du 18 décembre 2026

## Décision

**Run GitHub Actions #50192646882 : SUCCESS global.**

- Branche : `ci/r227-worker-instance-principals`
- Commit testé : `3dd7b1301999707defa8276b6916cbbf7da9c8d6`
- Workflow : [R120-A SaaS source inventory](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50192646882)
- Conclusion API GitHub : `completed / success`
- Tous les six jobs ont terminé avec succès : PostgreSQL 16, PostgreSQL 18, PostgreSQL 19 (canari), holdout synthétique, namespace Linux et allocation minimale du runner.

## Résultats PostgreSQL — PG16, PG18 et PG19

Chaque matrice a terminé sans échec :

| Contrôle | PG16 | PG18 | PG19 |
|---|---:|---:|---:|
| Reconstruction et migrations Alembic jusqu'à `e227wip2026` | SUCCESS | SUCCESS | SUCCESS |
| R219 — RLS, fencing, leases et concurrence de 50 claims | 179 passed, 1 warning | 179 passed, 1 warning | 179 passed, 1 warning |
| R221 — rôle Paper dédié et isolation par compte | 1 passed | 1 passed | 1 passed |
| R227 — identité PostgreSQL authentifiée et anti-usurpation | 3 passed | 3 passed | 3 passed |
| Backup/restore complet du schéma R120 | SUCCESS | SUCCESS | SUCCESS |
| R210 — contrat API portefeuille continu | 11 passed, 1 warning | 11 passed, 1 warning | 11 passed, 1 warning |
| R211 — atomicité/CAS et création concurrente | 2 passed | 2 passed | 2 passed |

Le contrôle R227 vérifie l'identité basée sur `session_user`, la résistance à l'usurpation via GUC / `SET ROLE`, l'isolation des workers A/B et le comportement fail-closed d'un principal révoqué.

Le test R221 conserve la séparation des responsabilités : un contexte worker forgé doit masquer les comptes ; après restauration du contexte correspondant à l'identité SQL authentifiée, seul le compte A doit être visible. Les politiques RLS et les grants n'ont pas été affaiblis pour obtenir ce résultat.

## Autres contrôles validés dans les mêmes matrices

- R215 : compilation TypeScript/Vite, bundle PWA, shell client isolé et refus des routes historiques non autorisées.
- R217-A : 16 tests sur l'enveloppe d'identifiants, injection KMS, vérification Paper GET-only, rotation et révocation.
- R217-B1 : 53 tests et 12 sous-tests sur ownership des snapshots, identité fournisseur, rollback et isolation de deux comptes.
- R217-B2/B3 : 32 tests sur snapshots, ordres, fills, idempotence, précision et rollback atomique.
- R218 : frontière de provisioning/synchronisation opt-in, protégée par session/CSRF/rate-limit, scoppée au propriétaire et minimisant les secrets.
- R222/R223/R223.1 : contrôles de pagination d'activités, pont cash/equity/positions, rapprochement orders/fills, classification des types monétaires, traitement des frais une seule fois et refus fermé des événements inconnus.
- R224 : SDK PostHog optionnels installés et importables ; capture désactivée par défaut, événements allowlistés sans données personnelles, broker ou session replay.
- R228 : restrictions des destinations sortantes SEC et PostHog.
- Le contrôle d'isolation du volume holdout synthétique et le contrôle de namespace de montage Linux ont réussi.

## Limites non levées par cette CI

1. **Neon en ligne : SKIPPED volontairement.** Cette étape exige un déclenchement manuel, la confirmation explicite et la disponibilité de la branche de validation. Le run n'a effectué aucune migration Neon.
2. **KMS/secret manager réel : non connecté.** Le contrat/factory et les tests d'injection existent, mais aucun fournisseur KMS ou secret manager n'est configuré pour un déploiement réel.
3. **Déploiement réel : non attesté.** Les tests Linux et volumes sont exécutés dans des runners éphémères ; UID/GID, propriétaires, ACL, montages et workers sur l'hôte réel restent à contrôler.
4. **Réconciliation comptable Paper : toujours incomplète.** Le code reste fail-closed ; l'ancrage d'ouverture certifié, le watermark d'événements tardifs et la reconstruction complète du cycle de vie des positions ne sont pas prouvés.
5. **Compte Paper client réel : non provisionné.** Les tests PostgreSQL et les adaptateurs GET-only ne prouvent pas une synchronisation distante d'un compte client réel. Aucun ordre Paper ou Live n'a été envoyé.
6. **Licence des données : non acquise.** Massive reste opt-in désactivé ; les droits d'affichage/redistribution et la couverture exacte NBBO/BBO doivent être contractés.
7. **Holdout final : uniquement preuve synthétique.** Le vrai dataset final, son volume dédié, l'identité évaluateur et l'absence de montage par les workers restent à attester.

## Garde-fous

- Aucun changement sur `main`, aucune fusion de PR.
- Aucune migration ou écriture sur Neon.
- Aucun secret réel ajouté au dépôt.
- Aucun ordre Paper ou Live soumis ; Live reste verrouillé.
- Aucun état `reconciliation_complete=true` n'est déclaré.

## Conclusion de progression

La porte **CI multi-PostgreSQL et sécurité de l'identité worker** est franchie. Cela valide les incréments R219 à R228 dans le périmètre synthétique automatisé. Cela ne vaut pas validation de production.

Le seuil de **85 % du projet global n'est pas déclaré atteint** : aucun dénominateur de livraison pondéré commun n'est défini dans le dépôt, et les éléments externes ci-dessus restent des conditions de livraison, pas de simples tests à relancer. Le statut de livraison SaaS réelle doit rester distinct du statut de code/CI.


## Estimation indicative des 12 phases

Pour répondre au seuil demandé, l'estimation ci-dessous utilise les 12 phases de la feuille de route avec un poids égal par phase. Le score de chaque phase reflète les livrables présents et les preuves disponibles ; ce n'est pas un pourcentage de tests réussis ni une certification de production.

| Phase | État estimé | Justification principale |
|---|---:|---|
| 1. Audit, sécurité, sauvegardes et tests | 100 % | Revue de source, CI multi-PG, isolation, migrations et backup/restore testés. |
| 2. Backend FastAPI modulaire | 100 % | API et services intégrés, tests de contrats, sessions, isolation client. |
| 3. PostgreSQL / SQLAlchemy / Alembic | 95 % | Chaîne complète sur PG16/18/19 ; validation Neon distante encore manuelle et non exécutée. |
| 4. Market Data Engine | 75 % | Adaptateurs et contrôles de fraîcheur intégrés ; licence commerciale, profondeur/univers complet et NBBO/BBO restent ouverts. |
| 5. Quantitative Engine | 100 % | Moteurs quantitatifs, stress et validations logicielles présents et testés. |
| 6. Strategy Engine multi-stratégies | 95 % | Bridge stratégie/API présent et testé ; recette de bout en bout avec données licenciées et courtier réel non faite. |
| 7. Risk Management | 90 % | Limites et métriques de risque implémentées/testées ; calibration empirique complète encore à confirmer. |
| 8. Execution Engine et rapprochement broker | 70 % | Coûts/liquidité et synchronisation Paper GET-only testés ; réconciliation complète et exécution réelle non validées. |
| 9. Backtesting avancé et OOS | 85 % | Portefeuille continu, stress et validation OOS testés ; vrai holdout physique et univers historique complet non attestés. |
| 10. Interface React/TypeScript/PWA | 90 % | Build, typecheck et shell client isolé réussis ; déploiement navigateur hébergé non attesté. |
| 11. Infrastructure, workers, monitoring, sauvegardes | 60 % | Compose, queue, rôles, health et tests synthétiques présents ; KMS, hôte réel, volumes réels et services supervisés non attestés. |
| 12. Validation Paper et autorisation Live | 50 % | Tests Paper read-only et contrats PostgreSQL réussis ; compte client réel, réconciliation finale, recette hébergée et autorisation Live absents. |

**Calcul :** somme des 12 scores / 12 = **84,2 % indicatifs**. Le seuil de 85 % n'est donc pas atteint de façon défendable dans cette grille. Les points restants sont majoritairement des conditions externes : droits fournisseurs, secret manager/KMS, hôte de déploiement et attestation des volumes, vrai holdout et ancrage comptable Paper. Les déclarer terminés sur la seule base de CI synthétique serait inexact.
