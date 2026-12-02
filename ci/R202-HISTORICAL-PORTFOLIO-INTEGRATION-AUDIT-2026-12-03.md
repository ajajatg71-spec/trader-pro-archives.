# R202 — Audit d'intégration historique au portefeuille — 3 décembre 2026

## Périmètre et méthode
Audit de l'archive complète R280 reconstruite depuis l'artefact GitHub R120, checksum du tar.gz vérifié. Inspection statique des modules du portefeuille, de l'état sérialisé, des contrats corporate actions, du registre de révisions, de l'ingestion Alpaca et des tests existants. Exécution locale des tests ciblés existants.

Ce rapport distingue explicitement les fonctions présentes des fonctions réellement raccordées au moteur principal. Les tests utilisés reposent sur fixtures et ne certifient pas un fournisseur ni un historique de marché réel.

## Résultat par chantier

### A. Corporate actions — composants substantiels déjà livrés, intégration portefeuille non démontrée
Présents dans R280 :
- `research_v1/quant/corporate_actions.py` : événements typés, disponibilité point-in-time, ajustement split, indice total-return avec réinvestissement des dividendes, réconciliation.
- `research_v1/quant/corporate_action_ledger.py` : registre append-only de révisions/annulations et snapshots as-of.
- `services/corporate_actions_ingestion.py`, `services/providers/alpaca_corporate_actions.py`, `db/corporate_action_repository.py` : ingestion Alpaca paginée, persistance, révisions et résolution explicite de devise manquante.
- `research_v1/backtesting/backtest.py` : `evaluate_total_return_history`, wrappers batch et ledger.
- `research_v1/backtesting/portfolio_scoreboard.py` : benchmark total-return optionnel.

Limite observée :
- `research_v1/backtesting/portfolio_backtest.py::simulate_portfolio` ne prend pas de paramètre corporate-actions et ne traite pas de split/dividende au niveau des positions détenues et du cash.
- R78/R79 sont des calculs total-return historiques dédiés ; R80 porte sur le benchmark du scoreboard. Ils ne prouvent pas le traitement des événements sur les positions du portefeuille multi-stratégies continu.

### B. FX / multi-devises — contrat de sélection ajouté, comptabilité multi-devises absente
Présents :
- Contrat FX point-in-time R201/R202 dans `ci/r120-saas-readiness/payload/historical_data_contract.py`, avec paire directe, observed_at, available_at, fraîcheur, source, refus des taux ambigus et conversion unitaire.
- Corporate actions valident la devise des dividendes et l'ingestion Alpaca exige un resolver explicite lorsque la devise est absente.

Limites observées :
- `simulate_portfolio` ne reçoit ni devise de portefeuille, ni devises par instrument, ni FX quotes.
- `PortfolioState` expose un scalaire `cash`, sans soldes par devise ni ledger de conversions.
- Aucune conversion FX n'est appliquée aux fills, positions, dividendes, frais et equity curve du moteur principal.
- Le contrat FX actuel est un utilitaire ; il n'est pas encore un moteur FX connecté.

### C. Univers historique / survivorship — contrat d'événements ajouté, reconstruction moteur absente
Présents :
- Le backtest multi-actifs valide un univers fourni par l'appelant, les calendriers et les horodatages synchronisés.
- Les fondamentaux ont des snapshots point-in-time avec `available_at`.
- Contrat R202 `point_in_time_universe` reconstruit ADD/REMOVE à partir de `effective_at` et `available_at`, refuse les transitions contradictoires et les suppressions sans ajout antérieur.

Limites observées :
- `simulate_portfolio` fixe `symbols` à partir de `bars_by_symbol` et exige des historiques synchronisés de même longueur.
- `PortfolioState.universe` est une liste fixe ; la reprise refuse un univers différent.
- Le contrat ADD/REMOVE n'est pas encore raccordé à l'éligibilité des stratégies, aux sorties forcées, aux rendements de radiation et à l'évolution du portefeuille.
- Aucun historique fournisseur complet de constituants, symboles remplacés, radiations et delisting returns n'a été validé dans cet audit.

## Preuves de tests
- Tests ciblés sur portefeuille continu et corporate actions R280 : **108 passed, 3 subtests passed** en local.
- GitHub Actions R120 #393 : **SUCCESS PostgreSQL 16, 18 et 19** pour le commit `98959ef882ada9d7e1a676f1277c0eab936629e1`. Cette CI valide le payload R202 FX/univers et la matrice R120 ; elle ne constitue pas une preuve d'intégration des trois contrats au portefeuille principal.
- Fixtures synthétiques uniquement pour les nouveaux contrats. Pas de test sur un historique de marché fournisseur complet dans cette passe.

## Ordre de travail suivant — incréments séparés, développés en parallèle
1. Corporate actions : introduire un adaptateur d'événements au portefeuille continu, commencer par splits/dividendes à devise identique, garantir idempotence par symbole/événement/ex-date et tests de non-double application ; conserver le total-return benchmark distinct.
2. FX : faire évoluer le modèle d'état vers un ledger de cash par devise et des conversions horodatées, puis raccorder fills, mark-to-market, dividendes et frais ; pas de conversion implicite ni de taux périmé.
3. Univers historique : connecter les événements ADD/REMOVE à l'éligibilité des stratégies et au cycle de vie des positions ; définir le traitement de radiation et l'absence de cotation ; ne pas assimiler un symbole manquant à une sortie à zéro.
4. Intégration conjointe : test d'invariance sur split, dividende, conversion devise, changement d'indice et radiation sur un portefeuille continu synthétique ; ensuite seulement validation sur données réelles.

## Garde-fous
- Ne pas réimplémenter R76–R94 ; les réutiliser.
- Ne pas fusionner PR #1 ni modifier `main`.
- Ne pas écrire dans Neon.
- Aucun secret Alpaca, ordre Paper/Live ni capital réel.
- Ne pas déclarer la validation quantitative complète avant dataset fournisseur audité et holdout physiquement isolé.
