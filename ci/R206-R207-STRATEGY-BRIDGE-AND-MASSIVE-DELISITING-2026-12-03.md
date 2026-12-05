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
