# Edge Bench

[![CI](https://github.com/LeylaKhojasteh/edge-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/LeylaKhojasteh/edge-bench/actions/workflows/ci.yml)

> **Research first. Trade later.**

Edge Bench is a local research desk for systematic trading ideas. It runs on PyBroker, models trading costs explicitly, tests ideas on time windows they have not seen, and returns a clear verdict before an idea reaches paper trading.

![Edge Bench strategy library](assets/strategies.png)

*The research desk, shown in English: built-in and plugin strategies in one library.*

## What it does

- Loads local Parquet price data from `data/bars`.
- Runs backtests, walkforward checks, and parameter optimization through PyBroker.
- Runs one symbol at a time, with long and short positions, position caps, sizing modes, risk controls, and order options.
- Models spread, slippage, commission, and carry per instrument.
- Splits history chronologically and evaluates the strategy on later, unseen windows.
- Applies sample, coverage, concentration, cost, expectancy, and loss guards.
- Stores reproducible run artifacts and a standalone HTML report.
- Offers a bilingual Streamlit UI with Persian and English, plus right-to-left layout.

## Why Edge Bench

**A decision, not just a backtest.** A good-looking equity curve is not enough. Optimize produces a verdict with reasons: candidate, rejected, or not enough evidence.

**Costs are part of the strategy.** Spread, slippage, commission, and carry are modeled separately, including a stressed-cost pass. A strategy that only works with free execution does not pass.

**Everything is reproducible.** Every run keeps its own settings snapshot, parameter set, trade ledger, and report. Changing today's settings does not rewrite yesterday's evidence.

**Your data stays local.** There is no broker connection, no live order routing, no cloud service, and no third-party data upload.

## At a glance

| Area | What you get |
| --- | --- |
| Execution | PyBroker-native backtest, walkforward, and optimize |
| Markets | Single-symbol runs, long-only, short-only, or long/short |
| Costs | Spread, slippage, commission, and carry per instrument |
| Validation | Chronological test folds, cost stress, sample and concentration guards |
| Interface | Streamlit dashboard, run form, history, data browser, settings, strategy library |
| Output | Run metadata, trade ledger, equity curve, optional PyBroker artifacts, HTML report |
| Strategies | Three built-ins plus importable Python plugins |
| Data | Local Parquet bars in `data/bars` |
| License | MIT |

## Quick start

Requires Python 3.11 or newer.

```powershell
# Windows PowerShell, from the project folder
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS or Linux:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Add your price files to `data/bars` (see [Data](#data)), confirm them, and start the desk:

```powershell
python -m edgebench data
python -m edgebench serve
```

The UI opens at `http://127.0.0.1:8501`. The first experiment can also run from the terminal:

```powershell
python -m edgebench optimize --symbol BTCUSDT --timeframe 1h --strategy ema_cross --start 2024-01-01 --end 2026-06-30 --trials 100 --folds 3
```

## How a run works

```mermaid
flowchart LR
    A[Local bars] --> B[Backtest or optimize]
    B --> C[Chronological test folds]
    C --> D{Cost-aware verdict}
    D --> E[Candidate]
    D --> F[Rejected]
    D --> G[Needs more data]
```

1. **Load data.** Point the app at local Parquet bars. No download step is bundled.
2. **Run an experiment.** Use `backtest` for a quick look, `walkforward` for a method check, or `optimize` for the guarded decision.
3. **Read the verdict.** The result explains what passed, what failed, and whether the evidence is strong enough to continue.

`optimize` is the decision engine: it trains on the first part of the history and tests on later, unseen windows. `backtest` and `walkforward` are useful checks, but they are not the final verdict.

## Strategies and plugins

| Strategy | Source | Idea |
| --- | --- | --- |
| `ema_cross` | Built-in | Fast and slow EMA cross for long entries and exits |
| `ema_cross_ls` | Built-in | EMA cross for long and short positions |
| `rsi_reversion` | Built-in | Enter oversold RSI and exit after recovery |
| `breakout_pullback` | Plugin | Two-bar channel breakout, pullback, and continuation |

Plugins are Python files in `strategies/`. They appear next to built-in strategies in both the UI and the CLI.

**Add a strategy from the UI:**

1. Open **Strategies**.
2. Download `strategy_template.py`.
3. Edit `STRATEGY` and `build()`.
4. Import the file and select the strategy in **New run**.

**Security note:** plugin code runs locally with normal Python permissions. Import only files you trust. The AST check is a safety rail, not a sandbox.

**Plugin tip:** UI parameters arrive as floats. Convert a period to `int(...)` before using it in `rolling()`. The downloaded template already does this.

## CLI

| Command | Purpose |
| --- | --- |
| `python -m edgebench serve` | Launch the Streamlit research desk |
| `python -m edgebench backtest` | Fixed-parameter backtest over one range |
| `python -m edgebench optimize` | Optuna search, chronological folds, and verdict |
| `python -m edgebench walkforward` | Native PyBroker walkforward method check |
| `python -m edgebench list` | List stored runs |
| `python -m edgebench show <run-id>` | Show a run summary (`--json` for full output) |
| `python -m edgebench report <run-id>` | Build or rebuild the HTML report |
| `python -m edgebench data` | List datasets or timeframes for a symbol |

Parameters can be passed directly:

```powershell
python -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy ema_cross --param fast=9 --param slow=20
```

Common execution options include position mode, long and short caps, fixed lots, fixed quantity, fixed notional, target-percent sizing, leverage, interest, rotation, stops, take profit, trailing stops, hold limits, and market or limit orders. Run `python -m edgebench backtest --help` for the full list.

`--root` lets you use a separate workspace with its own `config` and `data` folders.

## Data

The app reads only `data/bars` and does not download market data.

```text
data/bars/<SYMBOL>_<slug>.parquet
```

| Timeframe | File slug |
| --- | --- |
| 1m | `1min` |
| 5m | `5m` |
| 15m | `15m` |
| 30m | `30m` |
| 1h | `1h` |
| 4h | `4h` |
| 1d | `1d` |
| 1w | `1w` |
| 1M | `1mon` |

Required columns are `timestamp`, `open`, `high`, `low`, and `close`. `volume` is optional. Timestamps are treated as UTC.

Full bar data is not committed because it is large. `data/bars` and `data/source` are ignored. The repository includes one small raw sample under `data/sample/`, which is not loaded at runtime; only `data/bars/` is used. Small 2024 fixtures under `tests/fixtures/` are used only by the test suite and CI.

## Verdicts

| Verdict | Meaning |
| --- | --- |
| **Candidate** (`PAPER-TEST`) | Evidence is admissible, and expectancy is positive under base and stressed costs. The idea can move to paper trading. |
| **Rejected** (`REJECT`) | Evidence is sufficient, but an economic or loss criterion failed. |
| **Needs more data** (`INCONCLUSIVE`) | Evidence is not admissible yet: too few trades, weak coverage, high concentration, or incomplete costs. |
| **No verdict** (`UNSCORED`) | A single-range backtest or a raw walkforward. Useful for inspection, but not the guarded decision. |

The guards include minimum trades per test fold, positive test folds, active days, single-day and single-trade concentration, uninterrupted data coverage, complete cost inputs, pooled expectancy under base and stressed costs, and a configurable loss limit.

## Outputs

Each run is written to `runs/` and each report to `reports/`:

- `runs/index.jsonl` for a quick run index.
- `runs/<run-id>/run.json` for settings, parameters, summary, verdict, and reasons.
- `runs/<run-id>/trades.csv` for the full trade ledger with separated costs.
- `runs/<run-id>/equity.csv` for the equity curve.
- Optional PyBroker CSV artifacts for signals, orders, stops, portfolio bars, and position bars.
- `reports/<run-id>.html` for a standalone report that can be shared.

`runs/` and `reports/` are ignored by Git. Rebuild a report with:

```powershell
python -m edgebench report <run-id>
```

## Configuration

Settings are editable from the UI (**Simple** and **Advanced** tabs) or directly in JSON:

| File | Purpose |
| --- | --- |
| `config/settings.json` | Sizing, execution, risk, orders, validation, optimize, and walkforward defaults |
| `config/costs.json` | Per-instrument cost inputs and material flags |
| `config/strategies.json` | Parameter ranges for built-in strategies |
| `config/instruments.json` | Display names, currencies, quantity steps, and precision |

Saves are atomic and create a timestamped backup under `config/backups/`. Existing runs keep their own settings snapshot.

Margin levels use PyBroker's portfolio equity and margin. The defaults are a 100% margin-call level and a 50% stop-out level; when the stop-out level is breached at a bar close, open positions are closed. MetaTrader-style intrabar liquidation is not available from OHLC bars.

Instrument specs in `config/instruments.json` include `contract_size`, `min_lot`, `lot_step`, and `leverage`. The defaults follow Alpari for EURUSD and GBPUSD (100,000 units per lot, 1:1000 leverage) and XAUUSD (100 oz per lot, 1:1000 leverage), with 0.01 minimum lots. Crypto uses one coin per lot with 1:1 leverage. Alpari does not list every USDT altcoin, so set those contract specs to your venue's values. With `sizing.mode = "lots"`, `amount` is a lot count, not a raw unit count.

Cost values are retail assumptions. Replace them with your broker's or exchange's actual schedule before making a judgment.

## Quality

```powershell
python -m pytest
python -m ruff check .
```

The test suite covers backtests, optimize, walkforward, validation, costs, data loading, settings, Streamlit page smoke tests, and plugin imports. CI runs the same lint and test checks on every push and pull request, using the small fixtures in `tests/fixtures/`.

## Limits

- This is a research tool. It has no broker connection, live order routing, or exchange execution.
- It does not provide investment advice or guarantee results.
- Data quality, cost assumptions, and parameter choices remain your responsibility.
- Plugins execute arbitrary Python. Treat them like any other local script.

## License

MIT. See [LICENSE](LICENSE).
