# edge-bench

A local, long-only research bench built on **PyBroker**. It keeps the execution
model, walkforward/Optuna search, costs, and verdicts in one place so a setup can
be rejected before it reaches paper trading.

## What it does

- Loads the local Parquet bar store in `data/bars`.
- Runs `ema_cross` and `rsi_reversion` through PyBroker.
- Uses PyBroker's `backtest`, `walkforward`, and `optimize` primitives.
- Models spread, slippage, commission, and carry explicitly.
- Optimizes on the first 25% of the selected history and scores three
  chronological test folds.
- Applies sample, coverage, concentration, cost, expectancy, and drawdown guards.
- Stores runs in `runs/` and writes a self-contained HTML report in `reports/`.

## Commands

```powershell
.\.venv\Scripts\python.exe -m edgebench serve
.\.venv\Scripts\python.exe -m edgebench data
.\.venv\Scripts\python.exe -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --start 2024-01-01 --end 2024-12-31
.\.venv\Scripts\python.exe -m edgebench optimize --symbol BTCUSDT --timeframe 1h --strategy ema_cross --trials 50
.\.venv\Scripts\python.exe -m edgebench walkforward --symbol BTCUSDT --timeframe 4h --strategy ema_cross --windows 3
.\.venv\Scripts\python.exe -m edgebench list
.\.venv\Scripts\python.exe -m edgebench show <run-id>
.\.venv\Scripts\python.exe -m edgebench report <run-id>
```

`serve` launches the Streamlit research desk at `http://127.0.0.1:8501`.
The UI uses the dark neon palette and layout language of Stockview: `#070A12`
background, `#00E5FF`/`#A855F7` accents, translucent cards, a sidebar, run
history, a run form, and per-run evidence pages.

Parameters are passed with `--param`, for example:

```powershell
.\.venv\Scripts\python.exe -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --param fast=9 --param slow=20
```

## Configuration

- `config/settings.json`: sizing, validation thresholds, optimization defaults.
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
