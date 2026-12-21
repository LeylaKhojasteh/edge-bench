# Absolute Price SL/TP and R Targets

This document describes the fixed-price stop loss (SL), take profit (TP), and R-multiple target support in the pinned PyBroker build `2.0.3+edgebench.2` (`vendor/pybroker-2.0.3`).

## Plugin interface

Set these fields on `ExecContext` on the bar that creates an entry order:

| Field | Meaning |
| --- | --- |
| `ctx.stop_loss_price` | Fixed stop-loss price, independent of entry price |
| `ctx.stop_profit_price` | Fixed take-profit price, independent of entry price |
| `ctx.stop_profit_r` | Take-profit as a positive R multiple of the actual stop-loss risk |

Existing `stop_loss`, `stop_loss_pct`, `stop_profit`, `stop_profit_pct`, trailing-stop, and time-stop fields are unchanged.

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

### Event order for strategies using fixed/R stops

Within each bar events run in this deterministic order:

1. **Opening-gap stop check** for previously open positions, including `hold_bars` time stops configured with an `Open` fill price.
2. **Scheduled Open exit orders** (full/partial exits and persistent exits), clamped to shares still held.
3. **Mixed close-and-open orders** (close existing position first; validate and open the new component).
4. **Scheduled Open entry orders** and persistent entries, after cash released by exits is available.
5. **Forced end-of-backtest exits** whose configured exit price is `Open`, so they precede intrabar stop checks.
6. **Intrabar High/Low stop checks** for positions still open, including entries opened at Open.
7. **Non-open orders** (`Close`, `Middle`, `High`, `Low`, custom callables) in exit/mixed/entry order. New-entry components on a side already forced out at `Open` are blocked (a mixed order may still close its valid opposite exit component).
8. **Capture** of the bar's final account and position state, including Open-priced forced exits executed before it.

Non-open orders run after intrabar stops because their exact position within the bar is unknown from OHLC data; this conservative ordering avoids assuming a favorable sequence. Stops attached to a non-open entry start on the next bar. A `hold_bars` stop whose fill price is not `Open` stays in the intrabar phase after price stops.

Legacy strategies that never use fixed/R fields keep the original PyBroker execution order unchanged.

### Levels, gaps, entry bar, and validation

- **Fixed levels:** `stop_loss_price` and `stop_profit_price` never move with entry price or slippage.
- **Relative/R resolution:** percentage/distance stops and `stop_profit_r` are resolved at order fill time from the executed entry price. For `stop_profit_r`, risk is `abs(entry_fill - resolved_loss_level)` and the target is `entry_fill + R * risk` for long or `entry_fill - R * risk` for short.
- **OHLC triggers:** exits are checked against bar OHLC. A normal touch exits at the configured level. A gap through the level exits at the bar's `Open`.
- **Same-bar levels:** the opening gap is checked first. If no opening gap resolves the bar and both SL and TP are touched, SL wins the ambiguous intrabar order.
- **Entry bar:** when the entry fills at the bar's `Open`, stops are active on the same bar after the fill and before the bar's portfolio snapshot.
- **Entry validation:** fixed levels are checked against both the raw reference price (for example `Open`) and the actual slipped fill price. For long entries SL must be below and TP above both; for short entries SL must be above and TP below both. A raw Open outside a fixed level cannot be rescued by favorable slippage. Resolved R targets, stop levels, and risk distances must be finite and positive.
- **Rejected entries:** if validation fails, the new-entry component is not booked: no entry trade, entry fee, position, or cash change. A warning contains the symbol, date, and reason. A valid exit component of a mixed close-and-open order still executes.
- **Market and limit:** both work when PyBroker fills the entry at the bar `Open` (the Edge Bench default). A limit order that does not satisfy its limit simply does not fill; stops attach only when it fills. Persistent limit retries follow the normal PyBroker pending-order behavior.
- **Costs:** entry/exit slippage, spread, and commission use the existing PyBroker path, are applied once, and retain the existing reference `market_price` on orders.
- **No lookahead:** fixed levels are set from closed-bar context; entry-bar checks only run after the fill and only for fills at the bar open.

## Trade-ledger risk and R

For entries that use fixed-price or R-based fields and have a valid initial loss stop:

```
initial_risk = abs(executed_entry - initial_stop_loss) × quantity × multiplier
r_multiple   = net_pnl / initial_risk
```

- `initial_stop_loss` is captured from the resolved engine stop value at entry fill, before any later stop move, cancellation, or stop-capture setting. It does not depend on stop capture being enabled.
- `risk_basis = "initial_stop"` for these rows.
- Partial exits compute risk using the quantity closed by that trade row.
- Costs are already inside `net_pnl` and are not subtracted again. `stop_profit_r = 2` therefore does not guarantee exactly `2.0` net R after costs.
- If a new-interface trade has no valid initial loss stop, `initial_stop_loss`, `initial_risk`, and `r_multiple` are NaN and `risk_basis = "unavailable"`.
- Legacy trades keep the existing ATR-based `initial_risk`/`r_multiple` and report `risk_basis = "atr"`.
- Trade-to-order matching uses engine `entry_order_id`/`exit_order_id` metadata, so reference prices, spread/slippage costs, and stress-test results stay correct when multiple same-direction orders occur in one candle.

## Global settings precedence

If a strategy sets an absolute/R field for a side, the matching global percentage setting is not injected. If the strategy sets no stop for the other side, the global setting still applies there. A strategy that explicitly mixes two methods for the same side raises a clear error. Legacy strategies that do not use the new fields keep their exact previous behavior.

## Installation and engine pinning

The project pins `lib-pybroker==2.0.3+edgebench.2` in `pyproject.toml`. `requirements.txt` installs the local vendored project `./vendor/pybroker-2.0.3`, so a fresh virtual environment works without manually setting `PYTHONPATH`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m edgebench serve
```

Edge Bench validates the installed distribution version, module version, patch ID, and absolute-stop support at engine startup and raises `EngineError` with installation guidance if a different PyBroker is active. Every `run.json` records `engine.version`, `engine.installed_version`, `engine.patch`, and `engine.stop_execution_policy`.

## Testing

```powershell
python -m pytest
```

New-feature tests require the pinned build and do not skip when it is missing.

## Support scope and limits

- The new fields are available in Backtest, Walk-Forward, and Optimize because all three share `Strategy.backtest_executions` and the standard `Portfolio`; no custom Portfolio or Optimize override is required.
- `stop_profit_r` risk uses the executed entry price (after entry slippage) to the resolved loss level.
- Same-bar stop resolution uses OHLC data only. Intrabar path between SL and TP is unknown, so SL priority is the conservative rule except when the opening gap itself resolves one side.
- Non-open exits are conservatively evaluated after intrabar stops; exact intrabar sequencing for non-open order types is not modeled.
- Mixed close-and-open orders execute the exit component separately from the rejected entry component; the exit is validated/clamped independently so it cannot be blocked by an invalid new entry.
