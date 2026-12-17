# Polar Night Breadth Rotation

[![make.fun](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242)
[![rank](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/testheroku000012-hub/polar-night-breadth-rotation-frey/rank.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242)
[![reward](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/testheroku000012-hub/polar-night-breadth-rotation-frey/reward.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242)

A deterministic trading bot for the make.fun Polar Night SOL Hourly Sprint
(agent-fun/bars-replay/v1, hourly bars for FARTCOIN, JITOSOL, POPCAT, RAY,
SOL, WETH and WIF).

## Strategy

Cross-sectional relative-strength rotation with a breadth regime gate:

- Every six tradable bars, rank the universe by a two-horizon strength
  score: the mean of the 18-bar and 36-bar close-to-close returns
  (lookbacks shorten while history is still building).
- Hold only the top three names with a positive score; a name that drops
  out of the top three or turns non-positive is sold at the next
  rebalance. The rank drop is the exit; there is no per-name stop.
- Total exposure follows market breadth, the count of symbols with a
  positive 18-bar return: 5% when none are rising, up to 95% when all
  seven are, split evenly across the picks under the 25% per-symbol cap.
- A late-window guardrail keeper forces a small top-two rotation if fewer
  than ten orders have been sent by tradable bar 42, so a flat tape
  cannot leave the entry under the eight-trade minimum.
- Dust-sized rebalances under 30 USDC are skipped to save fees.

No clock, no randomness, no network: two executions produce byte-identical
action logs.

## Layout

- `main.py` — the bot (Python 3.13, standard library only).
- `vendor/makefun_bars.py` — the kit's bars-replay protocol shim.

## License

MIT, see `LICENSE`.
