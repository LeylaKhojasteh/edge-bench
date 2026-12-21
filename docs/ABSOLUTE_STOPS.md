# Absolute Price SL/TP and R Targets

This document describes the experimental fixed-price stop loss (SL), take profit (TP), and R-multiple target support added to the vendored PyBroker 2.0.3 build. The main project dependency is unchanged until the change is approved.

## Plugin interface

Set these fields on `ExecContext` on the bar that creates an entry order:

| Field | Meaning |
| --- | --- |
| `ctx.stop_loss_price` | Fixed stop-loss price, independent of entry price |
| `ctx.stop_profit_price` | Fixed take-profit price, independent of entry price |
| `ctx.stop_profit_r` | Take-profit as a positive R multiple of the actual stop-loss risk |

Existing `stop_loss`, `stop_loss_pct`, `stop_profit`, `stop_profit_pct`, and trailing-stop fields are unchanged.

Valid combinations:

- One loss method: `stop_loss`, `stop_loss_pct`, or `stop_loss_price`.
- One profit method: `stop_profit`, `stop_profit_pct`, `stop_profit_price`, or `stop_profit_r`.
- `stop_profit_r` requires a configured loss stop. It may be combined with `stop_loss_price` or with a percentage/distance loss stop.
- Examples: fixed SL + R target, fixed SL + fixed TP, fixed SL + percent TP, percent SL + fixed TP.

Invalid combinations raise `ValueError` with an explicit message:

- Two loss methods or two profit methods at once.
- `stop_profit_r` without a loss stop.
- Absolute/R stops with `stop_loss_limit`, `stop_loss_exit_price`, `stop_profit_limit`, or `stop_profit_exit_price`.
- Non-finite, zero, or negative fixed prices; non-positive R; fixed levels on the wrong side of each other.

## Execution semantics

- **Fixed levels:** `stop_loss_price` and `stop_profit_price` never move with entry price or slippage.
- **Relative/R resolution:** percentage/distance stops and `stop_profit_r` are resolved at order fill time from the executed entry price. For `stop_profit_r`, risk is `abs(entry_fill - resolved_loss_level)` and the target is `entry_fill + R * risk` for long or `entry_fill - R * risk` for short.
- **OHLC triggers:** exits are checked against bar OHLC. A normal touch exits at the configured level. A gap through the level exits at the bar's `Open`.
- **Same-bar levels:** the opening gap is checked first. If no opening gap resolves the bar and both SL and TP are touched, SL wins the ambiguous intrabar order.
- **Entry bar:** when the entry fills at the bar's `Open`, stops are active on the same bar after the fill and before the bar's portfolio snapshot. For non-open fills (for example `Close`, `Middle`, or a custom callable), stops start on the next bar because the intrabar order is unknown.
- **Invalid entry price:** if the actual entry fill price is already on the wrong side of a fixed SL/TP level (long SL must be below entry and TP above; short SL above entry and TP below), the order is rejected before any trade is booked and a warning contains the reason. This also covers gap-through entries.
- **Market and limit:** both work when PyBroker fills the entry at the bar `Open` (the Edge Bench default). A limit order that does not satisfy its limit simply does not fill; stops attach only when it fills. Persistent limit retries follow the normal PyBroker pending-order behavior.
- **Costs:** entry/exit slippage, spread, and commission use the existing PyBroker path, are applied once, and retain the existing reference `market_price` on orders.
- **No lookahead:** fixed levels are set from closed-bar context; entry-bar checks only run after the fill and only for fills at the bar open.
- **Output schemas:** `stops.csv`, `orders.csv`, `trades.csv`, `portfolio.csv`, and `positions.csv` keep their existing columns. Stop records keep the resolved level in `curr_value`.

## Global settings precedence

If a strategy sets an absolute/R field for a side, the matching global percentage setting is not injected. If the strategy sets no stop for the other side, the global setting still applies there. A strategy that explicitly mixes two methods for the same side raises a clear error. Legacy strategies that do not use the new fields keep their exact previous behavior, including `stop_loss_exit_price = OPEN` injection from global percentage settings.

## Running with the experimental PyBroker

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = "$PWD\vendor\pybroker-2.0.3;$PWD"
python -m edgebench backtest --help
python -m pytest
python -m pytest tests/test_absolute_stops_pybroker.py tests/test_absolute_stops_edgebench.py
```

On POSIX shells use `PYTHONPATH=vendor/pybroker-2.0.3:.`. Running `pytest` without the vendored path keeps using the installed PyBroker 2.0.3 and the new tests skip cleanly.

## Support scope and limits

- The new fields are available in Backtest, Walk-Forward, and Optimize because all three share `Strategy.backtest_executions` and the standard `Portfolio`; no custom Portfolio or Optimize override is required.
- `stop_profit_r` risk uses the executed entry price (after entry slippage) to the resolved loss level.
- Same-bar stop resolution uses OHLC data only. Intrabar path between SL and TP is unknown, so SL priority is the conservative rule except when the opening gap itself resolves one side.
- The new rules apply only to entries with at least one fixed-price or R-based stop. Entries using only legacy percentage/distance/trailing stops use the old code path unchanged.
