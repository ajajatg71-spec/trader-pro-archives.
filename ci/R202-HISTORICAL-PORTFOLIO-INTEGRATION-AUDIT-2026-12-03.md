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

## Mise à jour de statut — intégration R205/R206/R210 (4–5 décembre 2026)

Les constats d'intégration ci-dessus décrivent l'état au moment de l'audit R202. Ils ont été partiellement dépassés par les incréments R205, R206 et R210 ; il ne faut plus présenter l'absence de raccordement au moteur continu comme un blocage actuel.

### A. Corporate actions — raccordement au moteur continu livré

R205 intègre au moteur continu le traitement de session du ledger existant : splits avant dividendes, disponibilité point-in-time et idempotence par identifiant stable d'événement. R206 fait appliquer les événements à la frontière de session dans le pont stratégie. Le scénario de cycle de vie R204 couvre conjointement split, dividende, financement FX, retrait d'univers, règlement de radiation sourcé, valorisation FX, rejeu idempotent et reprise.

La limite demeure pour le chemin legacy `simulate_portfolio`, qui n'est pas remplacé par le moteur continu. Les tests R204 sont déterministes et synthétiques ; ils ne prouvent pas la qualité ou l'exhaustivité d'un historique corporate actions réel.

### B. FX / multi-devises — ledger continu livré, flux fournisseur incomplet

R203/R205 exposent au moteur continu le cash natif par devise, les financements par paire directe, les contrôles de fraîcheur, les frais de conversion et la valorisation en devise de base. R206 transmet les quotes FX au contrôle point-in-time du ledger. R123 corrige l'exposition brute pour sommer les valeurs absolues des positions marquées en devise de base, sans compensation entre positions longues et vendeuses.

Le chemin legacy `PortfolioState` / `simulate_portfolio` reste distinct. Le ledger continu n'autorise ni inversion implicite, ni cross-rate improvisé, ni taux périmé. Le point non résolu est l'accès à des quotes intraday suffisamment granulaires et autorisées : le plan Massive testé n'a pas fourni l'historique FX intraday requis ; les barres quotidiennes ne satisfont pas le contrat de fraîcheur.

### C. Univers historique / radiations — transitions et règlement intégrés, provenance incomplète

R205 raccorde les transitions d'univers point-in-time au cycle continu et exige un règlement de radiation sourcé lorsqu'une position reste ouverte. R207 expose les tickers Massive inactifs et leur métadonnée `delisted_utc`, sans inventer prix de règlement, rendement de radiation ou appartenance historique à un indice. Le cycle combiné R204 couvre le retrait d'un constituant et la clôture par règlement fourni.

Limite : les snapshots de tickers historiques sont des reconstructions rétrospectives, pas une preuve de l'instant de publication de l'appartenance. Aucune source complète et indépendante d'événements d'indice, de symboles remplacés et de rendements de radiation n'a été validée sur une période historique réelle.

### D. Route API — raccordement R210 confirmé

Le pont stratégie/moteur continu a été raccordé à la route API de backtest par R210. La preuve [R120 run 47255478343](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47255478343) montre l'étape d'intégration R210 et **11 tests de contrat API réussis par lane** sur PostgreSQL 16, 18 et 19 après migration/restauration. R123 a ensuite passé sa matrice dédiée sur les trois versions dans [run 47332528407](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47332528407), avec **54 tests ciblés par lane**. PostgreSQL 19 reste un canari expérimental.

Ces validations s'exécutent sur des bases CI jetables. Elles ne démontrent ni déploiement API hébergé, ni connexion Massive en production, ni exécution Paper.

### Portes restantes réelles

1. Obtenir et auditer une source autorisée d'OHLCV actions et de quotes FX suffisamment granulaires ; Massive n'a pas démontré les droits/entitlements nécessaires sur le plan testé.
2. Obtenir des événements d'appartenance d'indice et des règlements de radiation indépendamment sourcés, datés selon leur disponibilité réelle.
3. Rejouer le portefeuille continu sur un historique multi-actifs complet, avec corporate actions, FX, radiations, reprises et contrôles de survivorship.
4. Garder le véritable holdout hors d'accès des workers de recherche ; le coffre et les tests CI restent synthétiques jusqu'à mise en place d'un volume dédié sur un hôte réel.
5. Conserver le parcours legacy explicitement séparé jusqu'à décision et tests de migration ; ne pas le présenter comme équivalent au parcours continu.

Aucune clé broker, aucun ordre Paper/Live, aucune écriture Neon et aucune modification de `main` ne sont impliqués par ces mises à jour.

