# Trader Pro 2.0 — R197 : coûts d'exécution et registre de recherche inviolable
Date : 2 décembre 2026

## Chantier 1 — coût d'exécution dans le portefeuille OOS
Le modèle historique appliquait une commission proportionnelle et un slippage proportionnel, sans spread ni impact de marché. R197 ajoute `research_v1.backtesting.execution_costs` et un paramètre optionnel `execution_cost_model` à `simulate_portfolio`.

Paramètres :
- `spread_bps` : spread bid/ask en points de base ; la moitié du spread est imputée à chaque côté.
- `impact_bps` : impact de marché stylisé suivant une loi racine carrée de la participation (quantité / volume de la barre).
- `min_commission` : commission minimale par fill.
- `max_participation` : plafond strict de participation au volume de la barre ; un ordre au-delà est refusé plutôt que rempli fictivement.

Les fills et le ledger publient le coût du spread, l'impact, la participation et l'ajustement de commission minimum. Le rendement des transactions clôturées utilise maintenant la commission réellement facturée, y compris le minimum, au lieu de supposer uniquement le taux proportionnel.

Le modèle reste un proxy conservateur de recherche : OHLCV journalier ne donne pas le spread réellement coté ni la profondeur intrabar. Aucun modèle de queue, d'exécution partielle, d'annulation, de latence, de borrow, de financement, de conversion FX ou de commission propre au courtier n'est encore fourni. Le plafond de participation provoque un refus de simulation ; il ne prétend pas simuler un fill partiel.

## Chantier 2 — replay continu et coûts de stress
Le moteur OOS continu R196 est désormais connecté au modèle d'exécution R197. Pour chaque multiplicateur, il transmet un état portefeuille persistant entre folds et applique le même jeu de paramètres gelés par fold. Les taux de spread, impact et commission minimum sont stressés avec les coûts proportionnels.

La sélection reste issue de la validation interne walk-forward ; les fenêtres test ne sont pas réutilisées pour choisir les paramètres. Les résultats restent diagnostics historiques sans autorisation de trading.

## Chantier 3 — registre des essais et verrouillage du holdout
Ajout de `research_v1.validation.experiment_registry.ResearchExperimentRegistry`, un registre SQLite append-only :
- chaque essai conserve l'identifiant de famille, stratégie, hash des paramètres, fingerprint du dataset de développement et score de validation ;
- le nombre total d'essais de la famille est consultable ;
- le fingerprint du holdout ne peut pas être identique à un dataset de développement déjà enregistré ;
- un seul claim final de holdout est permis par famille ;
- dès que le holdout est revendiqué, la famille est gelée : aucun nouvel essai ne peut être enregistré ;
- les résultats finaux sont enregistrés une seule fois avec hash, et les triggers SQLite empêchent update/delete ;
- aucun résultat ne déclenche l'activation d'une stratégie.

Limite : ce registre est une preuve d'audit locale, pas une frontière de sécurité empêchant un développeur d'accéder physiquement aux données. Le holdout doit aussi être stocké séparément, inaccessible aux tâches de recherche et exploité uniquement par un processus d'évaluation contrôlé. Les essais manuels/non enregistrés peuvent encore sous-estimer le nombre réel de comparaisons.

## Validation
- Tests locaux sur source R280 reconstruite et patch R197 : **51 tests réussis** (coûts, registre, continuité OOS, walk-forward, portefeuille et scoreboard).
- Rejeu exact des étapes CI R197 sur une reconstruction propre de l'archive de base : patch dry-run/application, installation des payloads et **34 tests réussis**.
- GitHub Actions R120 #367 (run `46918119648`) déclenché sur le commit `5c17abceabf38dfd2e6800e0ae9539f01b3fc0e7` ; statut `in_progress` à la dernière vérification. Les runs #365 et #366 ont été annulés par les pushes successifs avant d'achever la matrice. Ne pas annoncer CI verte avant le résultat #367.

## Portes restantes
1. Fournir des données de spread et volume de meilleure granularité (intraday/quote), et calibrer l'impact sur fills réels Paper sans envoyer d'ordres.
2. Ajouter la modélisation des fills partiels/latence/rejets et réconciliation, sans ouvrir l'accès Live.
3. Déployer le registre dans le workflow de recherche pour que chaque essai de stratégie/paramètre soit automatiquement compté ; conserver les fingerprints et versions de données.
4. Mettre les données holdout dans un emplacement distinct avec accès limité et journalisé ; la contrainte SQLite seule ne suffit pas.
5. Après gel des candidats, lancer une unique évaluation finale multi-actifs et comparer aux benchmarks, avec distribution de drawdown/CVaR et stabilité par régime.

## Sécurité opérationnelle
Aucun accès broker, aucun ordre, aucun capital autorisé. Aucun changement de `main`, aucune migration ou écriture Neon, aucun passage Paper/Live.