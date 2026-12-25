# R206 validation scope

Exercise the strategy-catalogue bridge against the R205 continuous ledger, including causal close-to-next-open execution, point-in-time fundamentals alignment, recurring membership events, currency/FX routing, and restart-safe intent checkpoints. No broker or live order path is enabled.

Execution order in the strategy bridge is sell-before-buy, matching the legacy cash-release policy.

The malformed-bar fixture has three sessions so validation reaches the timestamp contract before the insufficient-history guard.
