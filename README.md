# edge-bench

A local, PyBroker-native research bench for multi-symbol, long/short studies.
It keeps the execution model, walkforward/Optuna search, costs, and decisions in
one place so a setup can be rejected before it reaches paper trading.

## What it does

- Loads the local Parquet bar store in `data/bars`.
- Runs `ema_cross`, `ema_cross_ls` (long/short), and `rsi_reversion` through PyBroker.
- Supports multiple symbols, long/short position modes, configurable position caps,
  and PyBroker order/fill controls.
- Uses PyBroker's `backtest`, `walkforward`, and `optimize` primitives.
- Models spread, slippage, commission, and carry explicitly per symbol.
- Optimizes on an editable training fraction and scores an editable number of
  chronological test folds.
- Applies sample, coverage, concentration, cost, expectancy, and drawdown guards.
- Stores runs in `runs/` and writes a self-contained HTML report in `reports/`.

## Commands

```powershell
.\.venv\Scripts\python.exe -m edgebench serve
.\.venv\Scripts\python.exe -m edgebench data
.\.venv\Scripts\python.exe -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --start 2024-01-01 --end 2024-12-31
.\.venv\Scripts\python.exe -m edgebench optimize --symbol BTCUSDT --symbol XAUUSD --timeframe 1h --strategy ema_cross --start 2024-01-01 --end 2026-06-30 --trials 100 --folds 3 --train-fraction 0.25
.\.venv\Scripts\python.exe -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross_ls --position-mode default --max-long 1 --max-short 1 --size-mode amount --size-amount 0.01
.\.venv\Scripts\python.exe -m edgebench walkforward --symbol BTCUSDT --timeframe 4h --strategy ema_cross --windows 3
.\.venv\Scripts\python.exe -m edgebench list
.\.venv\Scripts\python.exe -m edgebench show <run-id>
.\.venv\Scripts\python.exe -m edgebench report <run-id>
```

`serve` launches the Streamlit research desk at `http://127.0.0.1:8501`.
The UI uses the dark neon palette and layout language of Stockview: `#070A12`
background, `#00E5FF`/`#A855F7` accents, translucent cards, a sidebar, run
history, a run form, and per-run evidence pages.

The UI has a **Language** switch in the sidebar. Persian is the default; English
is available without restarting. Settings is split into **Simple** and
**Advanced** tabs.

Native execution controls:

- `--position-mode default|long_only|short_only`
- `--max-long N` and `--max-short N` (omit for no cap)
- `--size-mode target_percent|value|amount`
- `--size-percent N`, `--size-value N`, or `--size-amount N`
- `--notional N` is kept as a legacy alias for `value` sizing
- `--leverage N` and `--interest-rate N`
- `--rotation`, `--no-rotation`, `--worst-rank-held N`
- `--stop-loss PCT`, `--take-profit PCT`, `--trailing-stop PCT`, `--hold-bars N`
- `--entry-order market|limit`, `--exit-order market|limit`
- `--limit-offset-bps N`, `--timeout-bars N`
- `--folds N`, `--train-fraction F`, `--score NAME`, `--opt-windows N` for Optimize

Every run can also save PyBroker signals, stops, orders, portfolio bars, and
position bars as CSV artifacts alongside the canonical trade ledger.

Multi-symbol runs share one portfolio. If symbols have different quote
currencies, the run is allowed but the P&L is flagged as mixed-currency.

Parameters are passed with `--param`, for example:

```powershell
.\.venv\Scripts\python.exe -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --param fast=9 --param slow=20
```

## Configuration

The UI's **Settings** page edits the global defaults and writes them atomically
to `config/settings.json`, `config/costs.json`, and `config/strategies.json`.
A timestamped backup is written under `config/backups/` before each save.
Existing runs keep their own settings snapshot.

- `config/settings.json`: sizing, execution/risk/order defaults, validation
  thresholds, optimization and walkforward defaults.
- `config/costs.json`: per-instrument cost inputs and material flags.
- `config/strategies.json`: strategy parameter ranges.
- `config/instruments.json`: display metadata and quantity precision.

## Data

Bar files are named `<SYMBOL>_<slug>.parquet`, where the Windows-safe slugs are
`1min` for 1 minute and `1mon` for 1 month. Required columns are `timestamp`,
`open`, `high`, `low`, `close`; `volume` is optional.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

The old VectorBT implementation and its Git history were intentionally removed.
