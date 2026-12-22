"""Strategy-to-ledger bridge for continuous, event-driven research backtests.

The legacy simulator remains unchanged. This adapter makes the existing strategy
catalogue drive the R205 event/FX/persistent ledger while preserving close-t
decision to next-session-open fill timing. It has no broker/network side effects.
"""
from __future__ import annotations
from datetime import date, datetime
from math import isfinite
from typing import Callable, Mapping, Sequence
from research_v1.quant.features import Features
from research_v1.strategies.catalog import make
from research_v1.strategies.types import Context, SymbolData
from research_v1.backtesting.portfolio_backtest import _prepare_point_in_time_fundamentals
from research_v1.backtesting.execution_costs import quote_execution_with_partials, validate_execution_cost_model

def _aware(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("bar timestamp must include a timezone")
    return parsed

def _validate_bars(bars_by_symbol: Mapping[str, Sequence], warmup: int):
    if not isinstance(bars_by_symbol, Mapping) or len(bars_by_symbol) < 2:
        raise ValueError("at least two synchronized symbol histories are required")
    if isinstance(warmup, bool) or not isinstance(warmup, int) or warmup < 1:
        raise ValueError("warmup must be a positive integer")
    symbols = sorted(str(s).strip().upper() for s in bars_by_symbol)
    if len(set(symbols)) != len(symbols) or any(not s for s in symbols):
        raise ValueError("symbols must be unique normalized identifiers")
    normalized = {str(s).strip().upper(): list(rows) for s, rows in bars_by_symbol.items()}
    if len({len(rows) for rows in normalized.values()}) != 1:
        raise ValueError("bar histories must have identical lengths")
    n = len(next(iter(normalized.values())))
    if n < warmup + 2:
        raise ValueError("insufficient bars for warmup and next-open execution")
    sessions = []
    for symbol in symbols:
        rows = normalized[symbol]
        parsed = [_aware(row.ts) for row in rows]
        if any(b <= a for a, b in zip(parsed, parsed[1:])):
            raise ValueError(f"timestamps must strictly increase for {symbol}")
        sessions.append([p.isoformat() for p in parsed])
        for row in rows:
            values = [float(row.o), float(row.h), float(row.l), float(row.c), float(row.v)]
            if any(not isfinite(x) for x in values) or min(values[:4]) <= 0 or values[4] < 0:
                raise ValueError(f"invalid OHLCV values for {symbol}")
            if float(row.h) < max(float(row.o), float(row.c), float(row.l)) or float(row.l) > min(float(row.o), float(row.c), float(row.h)):
                raise ValueError(f"inconsistent OHLC values for {symbol}")
    if any(row != sessions[0] for row in sessions[1:]):
        raise ValueError("bar histories must share identical timestamps")
    parsed_sessions = [_aware(x) for x in sessions[0]]
    session_dates = [value.date() for value in parsed_sessions]
    if len(set(session_dates)) != len(session_dates):
        raise ValueError("continuous ledger requires exactly one bar per symbol per session date")
    return symbols, normalized, parsed_sessions

def simulate_continuous_strategy(kind: str, bars_by_symbol: Mapping[str, Sequence], *,
    engine, params: dict | None = None, benchmarks: Mapping[str, Sequence] | None = None,
    fundamentals: Mapping[str, Sequence] | None = None, currencies: Mapping[str, str] | None = None,
    fx_quotes_at: Callable[[datetime], Sequence[dict]] | None = None,
    corporate_actions_by_date: Mapping[date, Sequence] | None = None,
    membership_events: Sequence[dict] | None = None, universe_id: str | None = None,
    delisting_settlements_by_date: Mapping[date, Mapping] | None = None,
    fee: float = 0.0005, slippage: float = 0.0005, warmup: int = 60,
    start_index: int | None = None, end_index: int | None = None,
    execution_cost_model: dict | None = None):
    """Run the catalogue against the continuous ledger with causal next-open fills."""
    for name, value in (("fee", fee), ("slippage", slippage)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not 0 <= value <= .02:
            raise ValueError(f"{name} must be finite and between 0 and 2 percent")
    cost_model = validate_execution_cost_model(execution_cost_model) if execution_cost_model is not None else None
    symbols, bars, sessions = _validate_bars(bars_by_symbol, warmup)
    n = len(sessions)
    start = engine.checkpoint()["last_index"] + 1 if start_index is None else start_index
    stop = n if end_index is None else end_index
    if isinstance(start, bool) or not isinstance(start, int):
        raise ValueError("start_index must be an integer")
    if isinstance(stop, bool) or not isinstance(stop, int):
        raise ValueError("end_index must be an integer")
    if not 0 <= start < stop <= n:
        raise ValueError("invalid continuous simulation index range")
    if engine.checkpoint()["last_index"] != start - 1:
        raise ValueError("engine checkpoint cursor must immediately precede start_index")
    currency_map = {s: str((currencies or {}).get(s, engine.ledger.base_currency)).upper() for s in symbols}
    if any(len(v) != 3 or not v.isalpha() for v in currency_map.values()):
        raise ValueError("every symbol currency must be a three-letter ISO code")
    features = {s: Features(bars[s], (benchmarks or {}).get(s)) for s in symbols}
    fundamentals_history = (_prepare_point_in_time_fundamentals(fundamentals, symbols, bars, n)
        if fundamentals is not None else None)
    strategy = make(kind, f"continuous-{kind}", dict(params or {}), symbols)
    curve, returns, fills, decisions, exposures = [], [], [], [], []
    previous_equity = None
    for index in range(start, stop):
        now = sessions[index]
        session_date = now.date()
        fx_now = list(fx_quotes_at(now) if fx_quotes_at else ())
        engine.open_session(session_date=session_date, session_timestamp=now.isoformat(),
            corporate_action_events=(corporate_actions_by_date or {}).get(session_date, ()),
            membership_events=membership_events or (), universe_id=universe_id,
            delisting_settlements=(delisting_settlements_by_date or {}).get(session_date, {}))
        active = list(engine.state.get("active_symbols", ()))
        strategy.universe = [s for s in active if s in bars]
        open_prices = {s: float(bars[s][index].o) for s in strategy.universe}
        pending = list(engine.checkpoint().get("pending_intents", ()))
        # Execute exits first so proceeds can fund same-session entries.
        pending.sort(key=lambda row: 0 if row.get("side") == "sell" else 1)
        equity_before = engine.mark(open_prices, decision_time=now.isoformat(), fx_quotes=fx_now)["equity"]
        carry = []
        for pending_ordinal, intent in enumerate(pending):
            intent = dict(intent)
            intent.setdefault("_intent_id", f"research:{kind}:pending:{index}:{pending_ordinal}:{intent.get('symbol')}:{intent.get('side')}")
            symbol = str(intent["symbol"]).upper()
            position = engine.state.get("positions", {}).get(symbol)
            if symbol not in open_prices:
                if intent["side"] == "sell" and not position:
                    continue
                raise ValueError(f"pending intent has no executable open bar for {symbol}")
            side = intent["side"]
            if side == "sell" and not position:
                continue
            open_price = open_prices[symbol]
            fill_price = open_price * (1 + slippage if side == "buy" else 1 - slippage)
            if side == "buy":
                target = max(0.0, min(1.0, float(intent.get("weight", 1.0)))) * equity_before
                notional = min(target, float(intent["notional"])) if intent.get("notional") is not None else target
                qty = float(intent.get('_remaining_qty', notional * (1 - fee) / fill_price if notional > 0 else 0.0))
            else:
                held_qty = float(position["qty"])
                qty = min(held_qty, float(intent.get('_remaining_qty', float(intent["notional"]) / fill_price if intent.get("notional") is not None else held_qty)))
                notional = qty * fill_price
            if qty <= 1e-12:
                continue
            remaining_qty = 0.0
            fee_amount = notional * fee
            if cost_model is not None:
                quote = quote_execution_with_partials(side=side, reference_price=open_price, quantity=qty,
                    volume=float(bars[symbol][index].v), fee_rate=fee, base_slippage=slippage, model=cost_model)
                qty, fill_price = quote['filled_quantity'], quote['fill_price']
                notional = quote['notional']
                remaining_qty = quote['remaining_quantity']
                prior_proportional = float(intent.get('_proportional_commission_paid', 0.0))
                prior_commission = float(intent.get('_commission_paid', 0.0))
                cumulative_proportional = prior_proportional + quote['proportional_commission']
                # Assess the minimum once when the simulated order completes.
                cumulative_due = (max(quote['minimum_commission'], cumulative_proportional)
                    if remaining_qty <= 1e-12 else cumulative_proportional)
                fee_amount = max(0.0, cumulative_due - prior_commission)
            if qty <= 1e-12:
                continue
            fill = {"fill_id": str(intent["_intent_id"]) + ":fill:" + str(index), "side": side,
                "symbol": symbol, "qty": qty, "price": fill_price, "currency": currency_map[symbol],
                "fees": fee_amount, "timestamp": now.isoformat(), "source": "continuous_strategy_bridge"}
            applied = engine.execute_fill(fill, fx_quotes=fx_now)
            if not applied:
                raise RuntimeError(f"ledger refused fill {fill['fill_id']}; simulation stopped fail-closed")
            fills.append(fill)
            if remaining_qty > 1e-12:
                next_intent = dict(intent, _remaining_qty=remaining_qty)
                if cost_model is not None:
                    next_intent['_proportional_commission_paid'] = cumulative_proportional
                    next_intent['_commission_paid'] = prior_commission + fee_amount
                carry.append(next_intent)
        close_prices = {s: float(bars[s][index].c) for s in engine.state.get("active_symbols", ()) if s in bars}
        for symbol in engine.state.get("positions", {}):
            if symbol not in close_prices:
                raise ValueError(f"held position {symbol} has no close mark or sourced delisting settlement")
        mark = engine.mark(close_prices, decision_time=now.isoformat(), fx_quotes=fx_now)
        equity = float(mark["equity"])
        curve.append(equity)
        if previous_equity is not None:
            returns.append(equity / previous_equity - 1 if previous_equity else 0.0)
        previous_equity = equity
        gross = equity - sum(float(v) for v in engine.state["cash_by_currency"].values())
        exposures.append(gross / equity if equity > 0 else 0.0)
        if index < n - 1 and index >= warmup:
            current_positions = {}
            for symbol, position in engine.state["positions"].items():
                current_positions[symbol] = {"qty": float(position["qty"]), "avg": float(position["avg"]),
                    "value": float(position["qty"]) * float(bars[symbol][index].c),
                    "held_since": position["held_since"], "price": float(bars[symbol][index].c)}
            data = {s: SymbolData(s, bars[s], fundamentals=(fundamentals_history[s][index] if fundamentals_history is not None else None),
                bench=(benchmarks or {}).get(s), injected=features[s].at(index)) for s in strategy.universe}
            intents = strategy.evaluate(Context(now.isoformat(), data, current_positions, equity))
            valid = []
            for item in intents:
                row = item.__dict__ if hasattr(item, "__dict__") else dict(item)
                symbol = str(row.get("symbol", "")).upper()
                if symbol not in strategy.universe or row.get("side") not in {"buy", "sell"}:
                    raise ValueError("strategy emitted an intent outside the active point-in-time universe")
                row_ordinal = len(valid)
                row.setdefault("_intent_id", f"research:{kind}:decision:{index}:{row_ordinal}:{symbol}:{row['side']}")
                valid.append(dict(row, symbol=symbol))
            engine.seal_decision(carry + valid, last_index=index)
            decisions.append({"index": index, "timestamp": now.isoformat(), "intents": valid,
                "carried_partial_intents": len(carry)})
        else:
            engine.seal_decision(carry, last_index=index)
            decisions.append({"index": index, "timestamp": now.isoformat(), "intents": [],
                "carried_partial_intents": len(carry)})
    return {"mode": "RESEARCH_CONTINUOUS_LEDGER", "strategy": kind, "params": strategy.params,
        "symbols": symbols, "bars": stop-start, "start_index": start, "end_index": stop,
        "equity_curve": curve, "returns": returns, "exposure_curve": exposures,
        "final_equity": curve[-1], "portfolio_state": engine.checkpoint(), "fills": fills,
        "decisions": decisions, "broker_access": False, "orders_created": 0}
