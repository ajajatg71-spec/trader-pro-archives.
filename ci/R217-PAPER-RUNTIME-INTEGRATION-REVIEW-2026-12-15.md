# R217 — revue de l’intégration Paper client

Date : 15 décembre 2026  
Branche : `ci/r120-saas-readiness`  
Tête vérifiée : `ecfe71c49a7957fbdda095cfacfc664aa685d76e`  
Preuve CI : [R120 #506](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49396114307)

## 1. État de la preuve

Le run R120 #506 a terminé avec succès sur la tête actuelle. Les cinq jobs sont verts :

- PostgreSQL 16 ;
- PostgreSQL 18 ;
- PostgreSQL 19 (matrice canari) ;
- isolation du holdout synthétique ;
- isolation du namespace de montage Linux.

Sur PostgreSQL 18, les nouveaux tests ciblés R217 donnent :

- R217-B1 — snapshots Paper, identité du fournisseur, rollback et isolation de deux comptes : **53 tests + 12 sous-tests réussis** ;
- R217-A — enveloppe d’identifiants, injection KMS, vérification Paper, rotation/révocation et adaptateur GET-only : **16 tests réussis** ;
- R217-B2/B3 — snapshots, ordres et fills isolés par compte, parent exact, idempotence, précision et rollback atomique : **32 tests réussis**.

La suite ciblée générale du lot a également rapporté **171 tests réussis et 1 avertissement**. Le journal de CI précise explicitement que la réconciliation comptable complète reste inachevée.

L’étape « Validate isolated Neon R120 branch online » a été **skipped**. Le run #506 ne prouve donc aucune migration, connexion ou écriture Neon. Cette étape manuelle reste séparée des jobs PostgreSQL jetables.

## 2. Source reconstruite examinée

Artefact PostgreSQL 18 du run #506 : `trader-pro-r120-complete-source-pg18`.

Inventaire statique de cet artefact :

| Indicateur | Valeur |
|---|---:|
| Fichiers dans le paquet source complet | 604 |
| Fichiers source recensés | 350 |
| Routes candidates | 74 |
| Montages de routeur | 17 |
| Candidats de modèles SQLAlchemy | 27 |
| Candidats de sorties externes | 509 |
| Erreurs de parsing AST | 0 |

Les 509 sorties externes sont des candidats statiques à classifier, pas des vulnérabilités établies. La hausse par rapport à l’artefact antérieur doit être traitée comme une extension de l’inventaire et non comme un score de risque.

## 3. Ce qui est présent et validé dans R217

Les modules suivants existent dans la source reconstruite :

- `customer_broker_credentials.py` : provisionnement et résolution d’identifiants Alpaca Paper chiffrés par enveloppe AES-256-GCM ; vérification d’identité via le endpoint Paper fixe ; adapter fournisseur limité à des lectures GET ;
- `customer_paper_sync.py` : lecture du compte, des positions, des ordres et des fills ; validation de l’identité du compte ; écriture transactionnelle ; rattachement exact des fills à leurs ordres ; contrôles d’isolation, d’idempotence et de rollback ;
- tests ciblés R217-A, R217-B1 et R217-B2/B3.

Le chemin fournisseur R217 n’expose pas de méthodes de placement, d’annulation ou de remplacement d’ordres. Les redirections HTTP sont refusées et les timeouts sont bornés. Les pages d’ordres/fills ont des plafonds de sécurité et doivent échouer si la pagination atteint ces plafonds sans être terminée.

## 4. Finding principal — intégration runtime absente

Les tests valident actuellement les modules R217 de façon isolée ; ils ne prouvent pas que le parcours est opérationnel depuis l’application :

1. `app.py` ne construit ni n’importe `CustomerBrokerCredentialService` ou `CustomerPaperReadOnlySyncService`.
2. `routers/customer_api_v1.py` expose les lectures client (comptes, ordres, positions, historique d’equity) et le pré-enregistrement de recherche, mais aucune route de connexion/provisionnement d’un compte Paper ni de déclenchement de synchronisation.
3. `customer_frontend/src/api.ts` consomme ces routes de lecture ; l’interface affiche les derniers snapshots persistés et indique qu’ils ne sont pas des cotations temps réel. Elle ne contient pas encore de parcours de connexion d’un compte broker ni de commande de synchronisation.
4. `EnvelopeKeyManager` est un contrat `Protocol`, pas une implémentation KMS. Le service refuse le provisionnement si aucun gestionnaire de clés n’est injecté. Aucun fallback vers les variables globales Alpaca n’est prévu, ce qui est le comportement sûr.

**Conclusion : R217 a une base technique testée, mais pas un parcours client exploitable de bout en bout.** Aucun identifiant Alpaca réel n’a été injecté dans cette validation et aucune synchronisation client n’a été démontrée depuis l’application déployée.

## 5. Limite comptable à conserver ouverte

La synchronisation marque explicitement `reconciliation_complete: false`. Elle persiste des snapshots et des projections d’ordres/fills ; cela ne constitue pas encore une réconciliation financière complète du compte.

Avant de revendiquer une réconciliation complète, il faut rapprocher, avec une fenêtre temporelle et une preuve de complétude, au minimum les soldes/equity, cash, positions, ordres, fills, frais et événements de compte pertinents. Les cas de pagination incomplète, corrections/annulations, exécutions partielles et événements arrivant en retard doivent être traités sans masquer un trou d’historique.

## 6. Prochaines étapes obligatoires

1. **KMS réel et politique de clés** : choisir un KMS/secret manager approuvé ; implémenter l’adaptateur, les permissions minimales, l’encryption context lié au compte, la rotation et la révocation ; tester les erreurs et la disponibilité. Ne pas activer un stockage en clair ou un fallback d’environnement.
2. **Provisionnement contrôlé** : créer le parcours d’association du compte Paper, avec session client persistée, réauthentification, CSRF, TLS/origine vérifiés, validation de propriétaire et compte, secret jamais renvoyé ni journalisé. Le contrôle distant reste un GET Paper.
3. **Orchestration de synchronisation** : raccorder le service au control plane avec un worker supervisé, identité d’instance, verrouillage/concurrence, fréquence bornée, backoff, idempotence, métriques, statut de dernière réussite et gestion explicite des historiques tronqués.
4. **Interface client** : présenter l’état de connexion, la date du dernier snapshot, l’ancienneté des données et les erreurs sûres ; ne jamais qualifier un snapshot persistant de donnée temps réel.
5. **Réconciliation et tests de release** : définir les invariants comptables ; tester deux tenants et plusieurs comptes, rollback, doublons, fills tardifs/partiels, pagination complète/incomplète, révocation/rotation, interruptions worker et récupération. Rejouer sur PostgreSQL 16 et 18 ; conserver PostgreSQL 19 comme canari si la matrice le prévoit.

## 7. Garde-fous

- Ne pas fusionner la PR #1 ; elle reste ouverte et en brouillon.
- Ne pas modifier `main`, Neon production ou une base hébergée dans le cadre de cette revue.
- Ne pas activer les drapeaux customer par défaut.
- Aucun ordre Paper ou Live ne doit être envoyé dans ces validations ; l’adapter R217 reste en lecture seule.
- Ne pas déclarer la Phase 12 opérationnelle avant le KMS, le provisionnement contrôlé, l’orchestration et une réconciliation comptable démontrée.

**Décision de revue :** tests R217 isolés acceptés ; intégration runtime, KMS de production et réconciliation comptable restent bloquants.
