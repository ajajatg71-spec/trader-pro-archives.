"""Event-driven continuous portfolio orchestration over the R203 ledger.

This is the supported integration boundary for session events, native-currency
fills, point-in-time FX valuation and restart-safe decision checkpoints. It is
broker-independent and deliberately refuses missing marks/FX/settlement data.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from typing import Any, Mapping, Sequence

from research_v1.backtesting.continuous_portfolio_ledger import ContinuousPortfolioLedger


class ContinuousPortfolioEngine:
    """One atomic session boundary around the persistent multi-currency ledger."""

    def __init__(self, *, base_currency: str, cash_by_currency: Mapping[str, float],
                 active_symbols: Sequence[str], positions: Mapping[str, Any] | None = None,
                 state: Mapping[str, Any] | None = None, last_index: int = -1,
                 pending_intents=(), max_fx_age_seconds: int = 120, fx_fee_rate: float = 0.0):
        if isinstance(max_fx_age_seconds, bool) or not isinstance(max_fx_age_seconds, int) or max_fx_age_seconds < 0:
            raise ValueError("max_fx_age_seconds must be a non-negative integer")
        if isinstance(fx_fee_rate, bool) or not isinstance(fx_fee_rate, (int, float)) or not 0 <= fx_fee_rate < 1:
            raise ValueError("fx_fee_rate must be in [0, 1)")
        self.ledger = (ContinuousPortfolioLedger.from_dict(dict(state)) if state is not None else
                       ContinuousPortfolioLedger(base_currency=base_currency,
                           cash_by_currency=dict(cash_by_currency), active_symbols=list(active_symbols),
                           positions=dict(positions or {})))
        if isinstance(last_index, bool) or not isinstance(last_index, int) or last_index < -1:
            raise ValueError("last_index must be an integer >= -1")
        self._last_index = last_index
        self._pending_intents = deepcopy(list(pending_intents))
        self.max_fx_age_seconds = max_fx_age_seconds
        self.fx_fee_rate = float(fx_fee_rate)

    @classmethod
    def resume(cls, checkpoint: Mapping[str, Any], *, max_fx_age_seconds: int | None = None,
               fx_fee_rate: float | None = None) -> "ContinuousPortfolioEngine":
        if not isinstance(checkpoint, Mapping) or checkpoint.get("schema") != "trader-pro-continuous-engine/v1":
            raise ValueError("unsupported continuous engine checkpoint")
        saved_age = checkpoint.get("max_fx_age_seconds", 120)
        saved_fee = checkpoint.get("fx_fee_rate", 0.0)
        return cls(base_currency="USD", cash_by_currency={}, active_symbols=[],
                   state=checkpoint.get("ledger"), last_index=checkpoint.get("last_index", -1),
                   pending_intents=checkpoint.get("pending_intents", ()),
                   max_fx_age_seconds=saved_age if max_fx_age_seconds is None else max_fx_age_seconds,
                   fx_fee_rate=saved_fee if fx_fee_rate is None else fx_fee_rate)

    def open_session(self, *, session_date: date, session_timestamp: str,
                     corporate_action_events=(), membership_events=None, universe_id=None,
                     delisting_settlements=None) -> dict[str, Any]:
        """Apply split/dividend first, then point-in-time membership and sourced exits."""
        if not isinstance(session_date, date) or isinstance(session_date, datetime):
            raise ValueError("session_date must be a date")
        return self.ledger.advance_session(
            session_date=session_date, session_timestamp=session_timestamp,
            corporate_action_events=corporate_action_events,
            membership_events=membership_events, universe_id=universe_id,
            delisting_settlements=delisting_settlements)

    def execute_fill(self, fill: Mapping[str, Any], *, fx_quotes=()) -> bool:
        """Apply a stable, replay-safe fill; foreign buys require fresh direct FX."""
        return self.ledger.apply_fill(fill, fx_quotes=fx_quotes,
            max_fx_age_seconds=self.max_fx_age_seconds, fx_fee_rate=self.fx_fee_rate)

    def mark(self, prices: Mapping[str, float], *, decision_time: str, fx_quotes=()) -> dict[str, Any]:
        """Return base-currency equity; all cash and held assets require fresh FX."""
        return self.ledger.mark_to_market(prices, decision_time=decision_time,
            fx_quotes=fx_quotes, max_fx_age_seconds=self.max_fx_age_seconds)

    def seal_decision(self, pending_intents, *, last_index: int) -> bool:
        """Persist deterministic pending intents and absolute bar cursor.

        The cursor belongs to the engine envelope, not the R203 financial ledger
        schema. This keeps checkpoints compatible with the exact deployed R203
        ledger without adding undocumented fields to that contract.
        """
        if isinstance(last_index, bool) or not isinstance(last_index, int) or last_index < 0:
            raise ValueError("last_index must be an integer >= 0")
        rows = []
        for raw in pending_intents:
            if is_dataclass(raw) and not isinstance(raw, type):
                item = asdict(raw)
            elif isinstance(raw, Mapping):
                item = dict(raw)
            else:
                raise ValueError("pending intents must be mappings or dataclass instances")
            rows.append(deepcopy(item))
        previous_index = self._last_index
        if last_index == previous_index:
            if rows == self._pending_intents:
                return False
            raise ValueError("conflicting decision replay at an already checkpointed index")
        if last_index < previous_index:
            raise ValueError("decision index must increase across resumes")
        self._last_index = last_index
        self._pending_intents = rows
        return True

    def checkpoint(self) -> dict[str, Any]:
        """JSON-serializable state for a durable repository transaction."""
        return {"schema": "trader-pro-continuous-engine/v1", "ledger": self.ledger.to_dict(),
                "last_index": self._last_index, "pending_intents": deepcopy(self._pending_intents),
                "max_fx_age_seconds": self.max_fx_age_seconds,
                "fx_fee_rate": self.fx_fee_rate}

    def persist(self, repository, portfolio_id: str, *, owner_user_id: str,
                trading_account_id: str, expected_revision: int | None = None):
        """Atomically persist this checkpoint through a repository adapter."""
        if not hasattr(repository, "save"):
            raise TypeError("repository must expose save(owner_user_id, trading_account_id, portfolio_id, payload)")
        return repository.save(owner_user_id, trading_account_id, portfolio_id,
                               self.checkpoint(), expected_revision=expected_revision)

    @classmethod
    def restore_from_repository(cls, repository, portfolio_id: str, *,
                                owner_user_id: str, trading_account_id: str,
                                max_fx_age_seconds: int | None = None,
                                fx_fee_rate: float | None = None):
        """Restore only a stored, versioned checkpoint; missing state is explicit."""
        if not hasattr(repository, "load"):
            raise TypeError("repository must expose load(owner_user_id, trading_account_id, portfolio_id)")
        record = repository.load(owner_user_id, trading_account_id, portfolio_id)
        if record is None:
            raise KeyError(f"no continuous portfolio checkpoint for {portfolio_id}")
        engine = cls.resume(record["payload"], max_fx_age_seconds=max_fx_age_seconds,
                            fx_fee_rate=fx_fee_rate)
        return engine, record

    @property
    def state(self) -> dict[str, Any]:
        return self.ledger.to_dict()
