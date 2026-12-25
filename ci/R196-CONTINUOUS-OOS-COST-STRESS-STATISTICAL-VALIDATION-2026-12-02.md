# Trader Pro 2.0 — R196 : validation OOS continue, stress de coûts et bootstrap
Date : 2 décembre 2026

## 1. Portefeuille OOS continu
Le walk-forward existant sélectionne les paramètres sur la queue de validation du préfixe d'entraînement et évalue les fenêtres OOS indépendamment avec réinitialisation du capital. La fonction de reprise de `PortfolioState` permet déjà une simulation segmentée sans perte des positions, intentions en attente, frais ou fills.

R196 ajoute `research_v1.backtesting.continuous_validation.run_continuous_oos` comme couche de recherche distincte. Elle prend les paramètres sélectionnés par les folds walk-forward, exige des fenêtres OOS contiguës et non chevauchantes, initialise un seul état portefeuille au début du premier OOS, puis transmet cet état d'un fold au suivant. Une intention décidée à la dernière clôture d'un fold reste donc en attente et peut être exécutée à l'ouverture du fold suivant ; les positions, le cash, les frais et les fills persistent.

Le calcul continu ne réutilise pas les fenêtres OOS pour sélectionner les paramètres. Il ne transforme pas les résultats en autorisation d'exécution.

## 2. Stress des coûts
Le replay exécute des scénarios de coûts 1.0x, 1.5x et 2.0x (configurables, jusqu'à 4x), en multipliant les taux proportionnels existants de frais et de slippage. Les rapports publient les taux utilisés, frais et slippage cumulés, rendement total, CAGR, drawdown, Sharpe, nombre d'observations et trades.

Limite explicite : ce stress ne modélise pas encore le spread bid/ask observé, l'impact dépendant de la liquidité/du volume, les commissions minimales, FX, borrow ou funding. Les scénarios majorés sont une sensibilité du modèle existant, pas encore un modèle institutionnel complet d'exécution.

## 3. Incertitude statistique
Un bootstrap circulaire par blocs mobiles est ajouté sur les rendements quotidiens du replay continu. Taille de bloc, nombre de tirages et graine sont explicites ; le calcul est reproductible et renvoie des intervalles à 95 % du rendement terminal et du rendement journalier moyen. Moins de 20 observations donne `INSUFFICIENT_OBSERVATIONS` plutôt qu'un intervalle trompeur.

Les intervalles restent conditionnels aux données, à la stratégie et aux hypothèses de coûts fournies. Ils ne corrigent pas à eux seuls le data snooping, le survivorship bias, la sélection répétée ou les erreurs de provenance. Le holdout final doit rester gelé et non consulté pendant le développement.

## Tests et preuve
- 4 tests R196 : continuité de portefeuille, scénarios de coûts, reproductibilité du bootstrap, refus de folds non contigus.
- 26 tests ciblés en local sur le module R196, le walk-forward et le backtest de portefeuille : réussis.
- Avec la régression R195 de redaction du cycle de recherche appliquée localement : 27 tests ciblés réussis.
- La validation GitHub CI post-publication reste à attendre ; les résultats locaux ne sont pas présentés comme une validation CI.

## Étapes encore ouvertes
1. Ajouter des coûts d'exécution basés sur spread bid/ask, participation au volume, volatilité et liquidité, plus frais minimums et FX.
2. Rejouer le portefeuille continu sur données historiques complètes, incluant la disponibilité réelle des constituants, radiations, corporate actions et devises.
3. Ajouter un holdout final verrouillé, registre de toutes les expériences/candidats et contrôle explicite du nombre de tests de stratégies/paramètres.
4. Rapporter des intervalles et distributions de drawdown/CVaR, stabilité par régime, concentration et dépendance des stratégies.
5. Comparer à des benchmarks cohérents sur mêmes dates, univers, devise et coûts.
6. Faire valider les résultats Paper sur une durée suffisante, sans ordre Live.

## Garde-fous
Mode recherche uniquement, aucun accès broker, aucun ordre créé, aucun capital autorisé. Aucun changement de `main`, aucune migration ou écriture Neon, aucun ordre Paper/Live.
