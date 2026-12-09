# R206–R207 — Strategy bridge, Massive delisted reference and validation

Date: 2026-12-03

## Delivery

R206 adds `research_v1/backtesting/continuous_strategy_bridge.py` and a dedicated test suite. It routes the existing strategy catalogue into the R205 continuous ledger without replacing or mutating the legacy `simulate_portfolio` implementation.

The bridge preserves the research execution chronology:
- session events are applied at the session boundary;
- previous-close strategy intents are executed at the next session open;
- exits are processed before entries so sale proceeds can be reused;
- FX quotes are passed to the existing point-in-time ledger validation;
- positions are marked at the close;
- strategy intents and the absolute bar cursor are sealed into the restart checkpoint;
- point-in-time fundamentals use the existing historical availability alignment helper.

The bridge rejects unsynchronized/naive bars, out-of-universe intents, missing held-position marks and invalid cursor transitions. It has no broker or order-submission path.

R207 adds `MassiveHistoricalClient.delisted_snapshot(as_of=...)`. It exposes inactive ticker records and sourced `delisted_utc`, identifiers, currency and exchange metadata. It deliberately does not infer a delisting return, settlement price or historical index membership.

## CI evidence

GitHub Actions run `47050895129` completed successfully on PostgreSQL 16, 18 and 19:
- R205/R206/R207 continuous portfolio and provider validation: 76 passed in each PostgreSQL lane.
- Full Alembic chain: success in all three lanes.
- Tenant FORCE RLS, policies/grants and backup/restore validation: success in all three lanes.
- No failed steps.

Run: https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47050895129

## Live Massive connector checks and plan limits

The connected Massive API was queried directly during this increment:
- Stock splits for AAPL returned historical execution dates and split ratios.
- AAPL dividend records returned declaration, ex-dividend, record and pay dates, cash amount and currency.
- The ticker reference endpoint returned date-scoped active and inactive ticker records, including `delisted_utc` for inactive names.

The current connected Massive plan did **not** entitle the requested US-equity aggregate OHLCV history endpoint or historical forex tick endpoint. Daily EUR/USD aggregate bars were available, but daily bars are not a substitute for fresh intraday FX quotes under the portfolio ledger's strict freshness contract; the tested hourly query returned no records. No unavailable data has been fabricated or silently substituted.

Therefore Massive is currently verified for ticker reference and corporate-action metadata, but not verified as the complete price/FX feed for institutional backtests on this plan. A plan with the required entitlements or a separately licensed OHLCV/FX provider is still needed.

## Remaining integration boundary

The new bridge is a tested callable research entry point. The legacy `simulate_portfolio` remains unchanged; the default application/API backtest route has not yet been switched to the continuous engine. Before calling the overall backtest pipeline production-ready, route the intended workflow through this bridge, wire an entitled OHLCV and sufficiently granular FX source, and supply independently sourced index membership events and delisting settlements.

No Neon migration or write was performed. No Alpaca Paper or Live order was submitted. `main` was not modified and PR #1 was not merged.

## Mise à jour R210 — route API intégrée (4 décembre 2026)

La phrase de la section « Remaining integration boundary » indiquant que la route API par défaut n'était pas encore basculée décrit l'état avant R210 et est désormais obsolète.

Le pont R206 est maintenant appelé par la route API de backtest :
- [R120 run 47255478343](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47255478343) : étapes d'intégration R210 réussies sur PostgreSQL 16, 18 et 19.
- Contrat API R210 après migrations et restauration : **11 tests réussis par lane**.
- R123 a ensuite validé l'exposition brute long/short multi-devises sur les trois lanes dans [run 47332528407](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47332528407), avec **54 tests ciblés par lane**.

La limite n'est donc plus le raccordement logiciel de la route. Les portes encore ouvertes sont la provenance et les entitlements OHLCV/FX réels, la disponibilité point-in-time des événements d'indice, les règlements de radiation sourcés, la validation sur historique fournisseur complet, l'isolation physique du holdout réel et l'exploitation hébergée. Massive a fourni des métadonnées de référence et corporate actions, mais le plan testé n'a pas donné accès à l'historique OHLCV actions ni aux quotes FX intraday nécessaires. Les validations de route et de portefeuille restent CI/synthétiques ; elles ne certifient pas un déploiement ou un compte Paper.



## R212 — durcissement de la frontière API Massive — 5 décembre 2026

- Le client historique Massive n'accepte désormais que HTTPS vers l'hôte exact `api.massive.com` (port standard 443, sans userinfo). L'alias `api.polygon.io` n'est plus accepté comme cible de pagination.
- L'ouverture HTTP par défaut utilise un gestionnaire de redirection qui refuse toute redirection hors de ce même hôte HTTPS avant de la suivre. Les redirections HTTPS sur le même hôte restent autorisées.
- Trois tests de régression ajoutés : rejet de l'ancien hôte Polygon, refus d'une redirection vers un domaine externe et acceptation d'une redirection interne HTTPS.
- Le workflow R120 a été élargi pour se déclencher lorsque le client Massive ou ses tests changent. Cela évite que ces fichiers importants restent hors du filtre de déclenchement CI.
- Preuve : [GitHub Actions run 47561746402](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47561746402), commit workflow `cec8a36cd3bd16942be9d979bef4fddec9a9dc90`. Les jobs PostgreSQL 16, 18 et 19 sont **SUCCESS**. Les tests continus incluant `test_massive_historical_adapter.py` font partie d'une suite de **90 tests réussis par lane** ; les tests R210 API comptent **11 réussis par lane**. Alembic, backup/restore et inventaire ont également réussi.
- Le contrôle Neon facultatif reste refusé au préflight sur la DSN (`sslmode`, `host`, `database`, présence username/password) avant connexion/migration. Son échec est toléré par le workflow ; **ce run ne valide toujours pas Neon**.
- Aucun appel API Massive réel n'a été exécuté par cette CI : les tests du client utilisent des réponses déterministes. Aucun historique OHLCV/FX supplémentaire, événement d'indice ou règlement de radiation n'est validé par ce patch.
- Aucun changement de `main`, aucun merge, aucune clé broker, aucun ordre Paper/Live et aucune écriture Neon.


## R213 — agrégats Massive, ProviderChain et fraîcheur XNYS — 9 décembre 2026

Le nouvel incrément ne crée pas une deuxième chaîne de données : il ajoute un lecteur quotidien Massive au `ProviderChain` déjà utilisé par Alpaca et Twelve Data.

- `stock_bars()` récupère les agrégats OHLCV actions, avec pagination, validation des champs et dates bornées.
- `forex_bars()` récupère les agrégats FX issus de mises à jour bid/ask ; leurs compteurs source restent informatifs et `volume` est explicitement `None`, car il ne s'agit pas de volume négocié.
- `stock_history_reader()` fournit le contrat timestamps/closes/volumes attendu par le `ProviderChain`, split-adjusted par défaut comme Alpaca, avec recalcul de la fenêtre quotidienne à chaque lecture et validation XNYS.
- La source Massive reste strictement opt-in : `TRADER_MARKET_DATA_MASSIVE_ENABLED=false` par défaut. La clé `MASSIVE_API_KEY` n'est exigée qu'en cas d'activation explicite ; l'application n'a pas été activée et aucune clé n'a été configurée.
- Les barres Massive quotidiennes datées 21:00 ET la veille de leur séance portent un timestamp de début de session overnight. Pour le contrôle XNYS, le lecteur utilise l'étiquette de séance suivante, sans modifier le timestamp brut. Une barre de séance en cours reste rejetée avant clôture et les règles de timestamp des autres fournisseurs demeurent inchangées.

### Validation R120 #488

[Run #488](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/48220020658) : PG16, PG18, PG19, isolation synthétique du holdout et namespace Linux **SUCCESS**.

Le bloc ciblé qui exécute `test_continuous_portfolio_engine.py`, `test_continuous_portfolio_ledger.py`, `test_continuous_portfolio_repository.py`, `test_continuous_strategy_bridge.py`, `test_massive_historical_adapter.py`, `test_portfolio_event_overlay_r202.py`, `test_historical_data_contract.py` et les tests de portefeuille associés donne **112 passed par lane** (PG16, PG18, PG19). Le contrôle R211 50 writers + concurrent create donne **2 passed par lane**. La validation complète Alembic est également réussie dans chacune de ces lanes.

### Entitlements et limites de données mesurées

Le plan Massive connecté a répondu sur les échantillons SPY daily 2020-12-08, 2024-12-12 et 2025-12-08, SPY 5 minutes 2025-12-08, et EURUSD 1/5 minutes 2025-12-08. Ces échantillons prouvent un accès partiel aux agrégats, pas une couverture complète des actions, des séances ni de la profondeur historique.

SPY daily 2015-12-08, les quotes historiques NBBO actions (`/v3/quotes/SPY`) et les quotes BBO FX (`/v3/quotes/C:EURUSD`) ont renvoyé NOT_ENTITLED sur le plan courant. Une autre demande SPY intraday a rencontré une limite de débit ; son absence de résultat n'est pas utilisée pour conclure à l'absence d'entitlement. Les agrégats FX ne remplacent pas des quotes bid/ask exécutables, synchronisées et point-in-time.

La limite restante est donc l'approvisionnement d'un historique complet licencié, de quotes bid/ask FX/actions et de l'univers historique avec événements de radiation/règlement. Le lecteur est testé et intégré, mais le flag reste désactivé tant que ces prérequis opérationnels ne sont pas satisfaits. Aucun ordre Paper/Live, aucun secret Massive d'application, aucune migration Neon et aucun déploiement n'ont été effectués.
