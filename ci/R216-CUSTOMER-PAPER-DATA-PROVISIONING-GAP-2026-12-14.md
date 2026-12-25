# R216 — Audit du provisionnement client et du flux de données Paper
Date : 14 décembre 2026  
Branche : `ci/r120-saas-readiness`  
Base de code : source reconstruite et testée par R120 #488/#491, plus overlays applicatifs R215  
PR : [#1 — ouverte, brouillon, non fusionnée](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1)

## 1. Décision

Le frontend client R215 est désormais construit et testé en CI, et la frontière d'hôte a été durcie pour refuser les anciens assets `/assets/`. Toutefois, **la chaîne de données multi-tenant vers ce frontend n'est pas encore opérationnelle de bout en bout**.

L'API client ne lit que les enregistrements associés explicitement au `trading_account_id` du compte détenu par l'utilisateur. En revanche, la réconciliation et le worker Paper actuels continuent d'écrire/consommer un contexte broker global, sans associer les snapshots au compte SaaS. Le schéma de credentials chiffrés existe, mais aucun lecteur/déchiffreur runtime de ces credentials par compte n'a été trouvé dans le code examiné.

Le frontend peut afficher les données de fixtures ou des lignes déjà correctement associées à un compte ; cela ne prouve pas qu'un compte Alpaca réel d'un client sera provisionné et alimentera les pages. **Ne pas présenter R120/R215 comme une application SaaS client pleinement connectée avant le chantier R217 ci-dessous.**

## 2. Contrat de lecture client vérifié

Dans `routers/customer_api_v1.py` :
- `GET /api/customer/v1/accounts` ne renvoie que les comptes actifs du propriétaire authentifié, en Paper et Alpaca.
- `GET /accounts/{account_id}/orders` ne retourne que les ordres du `context.trading_account_id`.
- `GET /accounts/{account_id}/positions` utilise `PositionSnapshotRepository.list(context)`, qui applique la même portée compte.
- `GET /accounts/{account_id}/equity-history` filtre explicitement `AccountSnapshotRecord.trading_account_id == context.trading_account_id`.
- Les filtres serveur établissent l'identité du compte ; le client ne peut pas fournir librement le propriétaire ou contourner le scope.

Ces filtres sont correctement conservateurs. Ils signifient aussi qu'un snapshot avec `trading_account_id=NULL` n'apparaîtra pas sur les vues client.

## 3. Rupture identifiée dans l'écriture des snapshots

Dans `db/order_repository.py` :
- `record_reconciliation_snapshot(account, positions, source, captured_at)` valide l'équité, le cash, le buying power et les positions puis les enregistre dans une transaction.
- La création de `AccountSnapshotRecord` et de chaque `PositionSnapshotRecord` ne renseigne pas `trading_account_id`.
- La méthode `record_account_snapshot(...)` écrit elle aussi un snapshot sans identifiant de compte.

Dans `services/reconciliation.py`, `ReconciliationService.run()` appelle cette méthode avec seulement le compte distant, les positions et la source ; aucun contexte `TradingAccountRecord` n'est transmis. Les snapshots sont donc non attribués à un compte SaaS dans le chemin examiné.

Dans le schéma, `trading_account_id` est nullable sur les snapshots pour conserver les données historiques/legacy. Ce choix de migration n'autorise pas à considérer une ligne NULL comme appartenant à un client.

## 4. Worker et credentials : modèle actuel non multi-tenant

Dans `scripts/run_broker_event_worker.py` :
- le worker exige `BROKER=alpaca`, PostgreSQL, l'URL officielle Alpaca Paper et `APCA_API_KEY_ID` + `APCA_API_SECRET_KEY` issus de l'environnement du processus ;
- il construit un seul `broker` importé du module partagé et un seul `ReconciliationService` ;
- il exécute une réconciliation immédiatement au démarrage puis à intervalle (300 secondes par défaut), indépendamment des notifications.

Le listener `scripts/run_alpaca_trade_updates_listener.py` utilise également une paire de clés au niveau du processus pour le WebSocket Paper.

Le modèle `BrokerCredentialRecord` prévoit bien un envelope chiffré (ciphertext, nonce, clé de données enveloppée, version de clé). Cependant, la recherche dans le code runtime de la source reconstruite n'a trouvé aucun chemin qui lise puis déchiffre `BrokerCredentialRecord` pour construire un client Alpaca par `trading_account_id`. Les occurrences observées sont le modèle, la migration et les tests de schéma/fixtures.

Enfin, aucun endpoint/service de provisioning client de production créant et activant un `TradingAccountRecord` avec un credential envelope n'a été trouvé. Les constructions explicites de `TradingAccountRecord` repérées sont dans les tests et le script synthétique d'isolation.

## 5. Conséquences fonctionnelles

- Les lignes legacy/snapshot sans `trading_account_id` ne peuvent pas être exposées par l'API client — c'est le comportement d'isolation attendu.
- Les snapshots créés par la réconciliation courante ne satisfont pas le filtre compte et n'alimenteront donc pas les positions et l'historique du frontend client.
- Le worker partagé ne sait pas isoler plusieurs identifiants/credentials de clients ni attribuer ses événements, ordres, fills et snapshots au bon compte.
- Les tests actuels de l'API client insèrent directement des enregistrements synthétiques déjà associés aux comptes. Ils valident l'isolation et la forme des réponses, pas l'intégration de bout en bout avec le worker Alpaca.
- Les pages client peuvent être visibles et correctement authentifiées tout en restant sans données. Cela ne doit pas être interprété comme une connexion broker réussie.

## 6. R217 — travaux requis avant une recette client réelle

1. **Provisionnement contrôlé du compte** : établir le parcours d'association d'un utilisateur à un compte Paper Alpaca vérifié, créer le `TradingAccountRecord` et enregistrer les credentials uniquement au format envelope chiffré. Le provisioning doit être audité, idempotent, révocable et interdit au rôle SQL client.
2. **Résolution de credentials** : ajouter un composant runtime explicite qui charge un envelope autorisé par compte, demande le déchiffrement à un gestionnaire de clés/KMS configuré, valide la version et construit un adaptateur Paper lié à cet identifiant. Pas de fallback vers des clés globales pour une session SaaS multi-tenant.
3. **Réconciliation par compte** : accepter un contexte de compte explicite, vérifier l'identifiant distant Alpaca attendu et effectuer les lectures Paper dans ce seul scope. Écrire compte, positions, ordres, fills et preuves avec le même `trading_account_id`.
4. **Worker partitionné** : boucler sur les comptes actifs de façon bornée, appliquer quotas/timeouts/backoff isolés par compte, empêcher les doubles réconciliations concurrentes sur le même compte, et persister un état de synchronisation visible sans divulguer les credentials. Une panne sur le compte A ne doit jamais provoquer une réattribution ou un mélange avec B.
5. **Tests d'intégration** : deux utilisateurs, deux comptes Paper factices et deux clients broker simulés avec des valeurs disjointes ; démontrer l'association correcte des snapshots/ordres/fills, l'absence de fuite croisée sous PostgreSQL RLS, les retries/idempotence, la révocation de credentials et l'échec fermé si le déchiffrement ou le scope échoue.
6. **Recette frontend** : le client n'affiche des données que pour les snapshots appartenant au compte actif ; les états « aucun compte », « synchronisation en attente » et « synchronisation en erreur » doivent être distincts. Aucune action de placement, modification ou annulation d'ordre n'est introduite.

### Ordre de livraison proposé

R217-A provisioning et key resolver ; R217-B repository/reconciliation account-scoped ; R217-C worker multi-account Paper read-only ; R217-D tests PostgreSQL/RLS et recette UI. Tant que A à C ne sont pas validés, conserver le frontend en préproduction.

## 7. Garde-fous

- Aucun secret broker n'a été lu, exporté ou modifié.
- Aucun credential n'a été déchiffré ni ajouté au dépôt.
- Aucun compte réel/client n'a été provisionné.
- Aucun ordre Paper ou Live n'a été soumis.
- Aucun changement Neon Production ; aucune migration distante.
- La branche `ci/r120-saas-readiness` reste isolée ; PR #1 reste ouverte en brouillon.

## 8. Preuves à date

- [R120 #491](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49382218720) : succès complet du frontend client initial (TypeScript, build Vite, tests host/API/assets) et des lanes PG16/18/19, isolation synthétique et namespace.
- [R120 #493](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49383263834) : échec limité au patch de durcissement de l'allowlist, syntaxe de diff invalide détectée avant exécution des tests client ; ne pas compter comme preuve de succès.
- [R120 #494](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49383822770) : étapes R215 frontend et refus des assets legacy réussies sur les trois lanes au dernier contrôle ; les validations complètes de migrations/fin de job restent à confirmer.

**Conclusion :** la frontière frontend SaaS est maintenant beaucoup mieux définie et testée, mais la connexion broker multi-tenant et l'alimentation des snapshots ne sont pas encore implémentées. Priorité suivante : R217, lecture seule et Paper uniquement, avant toute recette utilisateur.
