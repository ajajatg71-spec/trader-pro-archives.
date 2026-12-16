# R220 — injection fail-closed des services Alpaca Paper client

Date : 16 décembre 2026  
Branche : `ci/r120-saas-readiness`  
Base reconstruite : artefact source PostgreSQL 18 du run R120 #528  
PR : #1, ouverte, en brouillon, non fusionnée

## Décision

R217–R219 disposent désormais de preuves de tests unitaires, d'intégration PostgreSQL, de RLS/fencing et de concurrence dans la matrice R120 #528. Cela ne suffit pas à rendre le parcours client opérationnel : l'application ne construisait toujours pas les deux services de contrôle attendus par le routeur Paper.

R220 ajoute un point de composition fail-closed pour cette intégration. Il ne configure aucun KMS fournisseur, ne crée aucune clé et n'active aucun service Paper par défaut.

## Changements R220-A

- Nouveau `customer_paper_runtime.py` : charge exclusivement un adaptateur `EnvelopeKeyManager` via `TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY=module:factory` ; le factory reçoit uniquement une copie immuable des paramètres `TRADER_CUSTOMER_PAPER_KMS_*` et doit fournir `generate_data_key` et `decrypt_data_key`.
- Aucun repli sur `APCA_API_KEY_ID`, `APCA_API_SECRET_KEY`, fichier local, clé en clair ou broker global. Les identifiants Alpaca, DSN et autres variables de l'application ne sont pas transmis comme arguments au factory KMS.
- Le constructeur du control plane assemble `CustomerBrokerCredentialService` avec le vérificateur Alpaca Paper GET-only et le dispatcher de la file durable R219.
- Un factory compatible avec l'entrypoint R219 construit le `CustomerPaperReadOnlySyncService` à partir d'une session de contrôle fournie par l'orchestrateur.
- `app.py` lit `TRADER_CUSTOMER_PAPER_SERVICES_ENABLED`, désactivé par défaut. Toute valeur invalide fait échouer le démarrage. L'activation est refusée si l'API client isolée n'est pas activée. Lorsque la fonction est activée, le credential service et le dispatcher sont injectés ensemble ; sinon, les routes de provisionnement et de synchronisation restent non montées.
- `compose.yaml` transmet le flag et la référence KMS au seul service client isolé, avec `false` et vide par défaut. Le patch ne modifie pas `.env.example`, dont le contenu a déjà évolué dans les incréments antérieurs.

## Validation locale ciblée

Sur l'artefact reconstruit de R120 #528 :

- compilation Python des fichiers R220 : réussie ;
- tests R220 dédiés : 12 réussis ;
- tests groupés Paper/R217/R219, contrats client et préflight : 94 réussis.

Ces résultats locaux ne remplacent pas la nouvelle matrice GitHub Actions déclenchée par le patch R220. La validation CI de ce nouvel incrément doit être lue séparément après le push.

## Garde-fous et limites restantes

- Le flag reste `false` ; aucun KMS réel n'a été choisi ou connecté.
- Aucun secret Alpaca n'a été lu, ajouté ou communiqué ; aucune opération d'écriture broker n'a été effectuée.
- Aucun compte client n'a été provisionné et aucune synchronisation distante n'a été lancée.
- Aucun worker Paper n'est ajouté au Compose à ce stade. Le worker R219 a besoin d'une session de contrôle distincte de son login de file ; l'architecture actuelle ne fournit pas encore un rôle SQL runtime dédié, limité aux lectures d'identité/enveloppes et aux écritures Paper scoppées. Réutiliser l'identité owner/administrateur de l'application pour un worker persistant n'est pas accepté comme fermeture de sécurité.
- Aucun véritable parcours d'association de compte client n'est déclaré opérationnel par ce changement. La création contrôlée du `TradingAccountRecord`, le worker supervisé hébergé et la recette frontend restent à intégrer.
- `reconciliation_complete` reste explicitement `false` : la réconciliation financière comptable complète (cash, equity, positions, ordres, fills, frais, pagination et événements tardifs) n'est pas démontrée.
- Neon reste hors de portée ; aucune migration, activation ou écriture n'a été tentée.
- PR #1 reste en brouillon et non fusionnée ; `main` n'est pas modifiée ; Paper/Live mutation reste interdit.

## Portes R220-B / R221

1. Définir et tester un rôle SQL dédié pour le worker de données Paper, sans rôle owner, sans BYPASSRLS et avec une portée de compte explicitement vérifiable pour chaque job.
2. Sélectionner un KMS/secret manager réel avec identité workload, encryption context compte, permissions minimales, rotation/révocation et tests d'indisponibilité.
3. Ajouter le service worker au déploiement seulement après preuve des rôles SQL et du KMS, puis valider le cycle complet sur deux comptes synthétiques PostgreSQL 16/18 : provisionnement, chiffrement, lecture GET-only, queue, fencing, snapshots/ordres/fills et absence de fuite croisée.
4. Ajouter le parcours frontend de connexion/synchronisation avec état « en attente / en erreur / snapshot daté », sans exposer de secrets ni présenter les snapshots comme temps réel.
5. Rejouer la CI complète et maintenir le trading Live verrouillé.

**Conclusion :** R220 ferme le trou de composition de l'API Paper de manière opt-in et refuse le démarrage si le KMS manque. Cela rapproche les composants d'une intégration runtime, mais ne constitue pas encore une mise en service client de bout en bout.
