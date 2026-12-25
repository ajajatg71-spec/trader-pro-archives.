# Trader Pro 2.0 — revue sécurité et robustesse quantitative R195
Date : 2 décembre 2026

## Périmètre réellement inspecté
Source de référence : archive reconstruite R280, sous `research_v1/`, `services/strategy_engine/`, et tests associés. Cette note distingue les constats de code des hypothèses de performance ; elle ne constitue pas un audit exhaustif ni une preuve de rentabilité.

## Constat sécurité — exception du cycle de recherche
Le moteur `research_v1/strategies/cycle.py` capturait une exception de stratégie et renvoyait directement le texte de l'exception dans `result["errors"]`. Ce chemin est distinct du moteur `services/strategy_engine` déjà couvert par le correctif R120 de redaction. Une exception issue d'un adaptateur, d'une bibliothèque ou d'une couche de données peut contenir un secret, une URL, une requête ou des détails internes.

Correction R195 :
- message stable : `Erreur interne de stratégie` ;
- code stable : `STRATEGY_INTERNAL_ERROR` ;
- type de classe conservé pour le diagnostic ;
- texte brut de l'exception exclu du résultat ;
- test injectant `api_key=TOP-SECRET` et `database=private`, et vérifiant l'absence de fuite ainsi que l'absence d'ordre.

La correction ne supprime pas le besoin d'une journalisation interne sécurisée, avec accès restreint et rétention limitée. Elle ne modifie ni l'arbitrage ni l'exécution.

## Revue quantitative — état existant
- Catalogue isolé `research_v1` : 43 stratégies par titre et 7 stratégies d'univers. Sorties d'intentions uniquement, pas d'accès courtier.
- Backtest multi-actifs : décision à la clôture t, exécution à l'ouverture t+1 ; barres synchronisées, horodatages timezone-aware, OHLCV contrôlés.
- Fondamentaux : snapshots `available_at` alignés point-in-time ; un snapshot n'est pas utilisable avant sa disponibilité.
- Walk-forward : sélection sur une queue de validation interne au préfixe d'entraînement ; paramètres gelés sur la fenêtre OOS suivante ; comparateur fixe ; pénalité de changement de paramètres ; fenêtres OOS indépendantes avec capital réinitialisé.
- La documentation R48/R49/R50 confirme que ces fenêtres ne forment pas encore un portefeuille continu et que la comparaison adaptative/fixe ne prouve pas une supériorité.

## Risques méthodologiques qui restent à fermer
1. Multiplicité / data snooping : le nombre de variantes testées et le nombre total d'essais doivent être enregistrés ; les choix finaux doivent être évalués sur un holdout final verrouillé, jamais réutilisé.
2. OOS non continu : les folds réinitialisent le capital. Avant toute conclusion, ajouter une simulation chronologique continue avec positions, cash, frais, slippage, corporate actions, financement et événements de marché cohérents entre folds.
3. Coûts : frais et slippage sont des constantes utilisateur. Ajouter scénarios par actif/liquidité, spread, impact, commissions minimales, FX, borrow/funding lorsque pertinent, et stress de coûts x1.5/x2.
4. Survivorship / univers : reconstruire les constituants historiques et radiations ; éviter les univers actuels appliqués rétroactivement.
5. Corporate actions : vérifier dividendes, splits, symbol changes, delistings et ajustement OHLCV sans double comptage.
6. Robustesse : rapporter expectancy nette, profit factor, hit rate, turnover, exposure, max drawdown, downside deviation, CVaR, durée de récupération, concentration et performance par régime ; présenter les intervalles d'incertitude et le nombre de trades.
7. Stabilité : évaluer la sensibilité aux paramètres et aux dates, et comparer à buy-and-hold, cash/T-bills et benchmarks pertinents après coûts.
8. Dépendance des stratégies : mesurer corrélation des rendements et concentration des facteurs ; 50 stratégies ne représentent pas 50 sources d'alpha indépendantes.
9. Exécution : modéliser gaps, partial fills, latence, ordres rejetés, limites de liquidité et disponibilité réelle des données. Les stops ne garantissent pas le prix de sortie.
10. Sélection : interdire tout réglage sur le holdout ; garder un registre des hypothèses, versions, graines, datasets et hash des résultats.

## Plan de recherche recommandé
A. Geler les données, univers, calendriers, corporate actions et hypothèses de coûts par expérience.
B. Construire un benchmark naïf et des baselines simples avant d'ajouter de nouvelles stratégies.
C. Réaliser walk-forward imbriqué, puis holdout final unique, avec correction/contrôle de la multiplicité et intervalles d'incertitude.
D. Construire le portefeuille continu et le moteur de coûts réalistes ; publier résultats bruts et nets.
E. Effectuer des tests de stress : coûts x2, retards d'exécution, gaps, données manquantes, dégradation de signal, régimes baissiers et choc corrélé.
F. Garder la stratégie en observation si l'avantage disparaît après coûts, si la stabilité est faible ou si le drawdown dépasse le budget.
G. Paper trading prolongé avec comparaison prédiction/fill et réconciliation ; aucun passage Live automatique.

## Critères minimaux avant toute affirmation de rentabilité
- Résultat net positif après coûts conservateurs sur plusieurs périodes et actifs, sans dépendance à un seul trade ou régime.
- Holdout final non touché, suffisamment d'observations et intervalles d'incertitude publiés.
- Drawdown, CVaR, concentration, turnover et pertes extrêmes sous limites approuvées.
- Résultat Paper reproductible et cohérent avec le backtest, sans ordre réel.
- Validation humaine explicite et capital strictement séparé de l'argent nécessaire aux dépenses essentielles ou au remboursement des dettes.

## Statut
Le correctif R195 est localement validé sur la source R280 reconstruite : patch dry-run/application, `py_compile` et test de régression ciblé réussis. La validation GitHub CI post-push reste à attendre. La revue quantitative ci-dessus est une analyse de méthode et un plan de fermeture des risques, pas une validation de performances. Aucune migration Neon, aucun changement `main`, aucun ordre Paper/Live, aucun capital réel autorisé.
