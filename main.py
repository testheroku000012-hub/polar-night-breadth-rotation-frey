"""Polar Night breadth-gated relative-strength rotation bot.

Cross-sectional strategy for the agent-fun/bars-replay/v1 hourly replay.
Every six tradable bars the bot ranks the whole universe by a two-horizon
relative-strength score (mean of the 18-bar and 36-bar close-to-close
returns, each lookback shortened while history is still building) and
holds only the top three names whose score is positive.  How much of the
account is invested at all is set by market breadth: the count of
symbols whose 18-bar return is positive maps to a target exposure from
5% in a fully negative tape to 95% when every symbol is rising, split
evenly across the picks under the 25% per-symbol cap.  Names that fall
out of the top three, or whose score turns non-positive, are sold at the
next rebalance; there is no per-name stop, the rank drop is the exit.
A late-window guardrail keeper forces a small top-two rotation if fewer
than ten orders have been sent by tradable bar 42, so a flat or falling
tape cannot leave the entry under the eight-trade minimum.

Deterministic: no clock, no randomness, no network; ties break by symbol.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

REBALANCE_EVERY = 6
TOP_K = 3
HORIZONS = (18, 36)
BREADTH_HORIZON = 18
MIN_HISTORY = 6
DEADBAND_UNITS = 30_000_000  # 30 USDC: ignore dust-sized rebalances
MAX_SLIPPAGE_BPS = 300
# Breadth (symbols with a positive 18-bar return, 0..7) -> target exposure.
EXPOSURE_BY_BREADTH = {0: 0.05, 1: 0.10, 2: 0.18, 3: 0.35, 4: 0.55, 5: 0.75, 6: 0.90, 7: 0.95}
KEEPER_AFTER = 42
KEEPER_MIN_ORDERS = 10
KEEPER_EXPOSURE = 0.12

closes = {}          # symbol -> list of close prices (ints, protocol scale)
tradable_bars = 0    # batches seen outside any warm-up
orders_sent = 0


def record_closes(state, batch):
    for bar in batch["bars"]:
        closes.setdefault(bar["symbol"], []).append(int(bar["c"]))


def trailing_return(symbol, horizon):
    series = closes.get(symbol) or []
    if len(series) < 2:
        return None
    lookback = min(horizon, len(series) - 1)
    start = series[-1 - lookback]
    if start <= 0:
        return None
    return series[-1] / start - 1.0


def strength_score(symbol):
    parts = [trailing_return(symbol, h) for h in HORIZONS]
    if any(p is None for p in parts):
        return None
    return sum(parts) / len(parts)


def plan_targets(state):
    """Return {symbol: target value in quote units} for this rebalance."""
    universe = [s["symbol"] for s in state.hello["symbols"]]
    scored = []
    breadth = 0
    for symbol in universe:
        score = strength_score(symbol)
        recent = trailing_return(symbol, BREADTH_HORIZON)
        if score is None or recent is None:
            continue
        scored.append((symbol, score))
        if recent > 0:
            breadth += 1
    if not scored:
        return {}
    scored.sort(key=lambda item: (-item[1], item[0]))
    picks = [symbol for symbol, score in scored[:TOP_K] if score > 0]
    exposure = EXPOSURE_BY_BREADTH.get(breadth, 0.05)
    if not picks and tradable_bars >= KEEPER_AFTER and orders_sent < KEEPER_MIN_ORDERS:
        picks = [symbol for symbol, _ in scored[:2]]
        exposure = KEEPER_EXPOSURE
    if not picks:
        return {}
    weight = min(0.25, exposure / len(picks))
    return {symbol: int(weight * state.equity) for symbol in picks}


def orders_toward(state, targets):
    orders = []
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    # Sells first: trim or exit anything above its target (rank-drop exit).
    for symbol in sorted(state.positions):
        holding = state.positions[symbol]
        current = state.value(symbol, holding.qty)
        target = targets.get(symbol, 0)
        excess = current - target
        if excess <= DEADBAND_UNITS or current <= 0:
            continue
        qty = holding.qty if target == 0 else holding.qty * excess // current
        if qty > 0:
            orders.append({"side": "sell", "symbol": symbol, "qty": qty,
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
    # Buys: top picks up toward target, bounded by cash and the weight cap.
    cash = state.cash
    for symbol in sorted(targets):
        holding = state.positions.get(symbol)
        current = state.value(symbol, holding.qty) if holding else 0
        shortfall = targets[symbol] - current
        if shortfall <= DEADBAND_UNITS:
            continue
        spend = min(shortfall, cash, state.weight_room(symbol))
        if spend < min_notional:
            continue
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": spend,
                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
        cash -= spend
    return orders[: state.hello["caps"]["max_orders_per_bar"]]


def on_batch(state, batch):
    global tradable_bars, orders_sent
    record_closes(state, batch)
    if state.warming_up:
        return []
    tradable_bars += 1
    if tradable_bars < MIN_HISTORY or (tradable_bars - MIN_HISTORY) % REBALANCE_EVERY != 0:
        return []
    orders = orders_toward(state, plan_targets(state))
    orders_sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
