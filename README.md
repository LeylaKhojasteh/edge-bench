# Edge Bench

[![CI](https://github.com/LeylaKhojasteh/edge-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/LeylaKhojasteh/edge-bench/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

> **Research first. Trade later.**

Edge Bench is a local-first research desk for systematic trading ideas. It runs on PyBroker, models trading costs explicitly, tests ideas on chronological windows they have not seen, and returns a guarded verdict before an idea reaches paper trading.

![Edge Bench run verdict](assets/verdict.png)

*A profitable run can still be rejected when a risk guard fails. The verdict and its checks stay attached to the evidence.*

![Candidate spotlight](assets/candidate.png)

*An example candidate verdict. The final README can use the setup you choose.*

## Why Edge Bench

- **A decision engine, not just a backtest.** Optimize returns a reasoned verdict: candidate, rejected, or not enough evidence.
- **Costs are part of the strategy.** Spread, slippage, commission, and carry are modeled separately and stress-tested.
- **Everything is reproducible.** Every run stores its settings, parameters, trades, equity, and report together.
- **Your data stays local.** No broker connection, no live routing, no cloud service, no data upload.

## Validated against MetaTrader 5

**Edge Bench is validated against MetaTrader 5.** Same-data tests show **97% agreement** between Edge Bench and the MetaTrader 5 Strategy Tester.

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

Add your Parquet bars to `data/bars`, confirm them, and start the desk:

```powershell
python -m edgebench data
python -m edgebench serve
```

The UI opens at `http://127.0.0.1:8501`. A first experiment can also run from the terminal:

```powershell
python -m edgebench optimize --symbol BTCUSDT --timeframe 1h --strategy YOUR_STRATEGY --start 2024-01-01 --end 2026-06-30 --trials 100 --folds 3
```

Strategy names and parameter names are local to your own catalog. The repository does not publish or list private setups.

## How a run works

1. **Local bars** → **Backtest or Optimize** → **Chronological test folds** → **Cost-aware verdict**.
   The verdict is one of: **Candidate**, **Rejected**, or **Needs more data**.

1. **Load data.** Point the app at local Parquet bars. No downloader is bundled.
2. **Run an experiment.** Use `backtest` for a quick look, `walkforward` for a method check, or `optimize` for the guarded decision.
3. **Read the verdict.** The result explains what passed, what failed, and whether the evidence is strong enough to continue.

`optimize` selects parameters on the first part of the history, then evaluates them on one continuous, unseen test run. The same test trades are split into date windows only to show fold stability. The verdict also states how many parameter trials were searched. `backtest` and `walkforward` are useful checks, but they are not the final verdict.

## Strategy plugins

Strategies are Python plugins in `strategies/`. They appear in both the UI and CLI. The repository includes one sample plugin; private strategies can stay local and ignored by Git.

**Add a strategy from the UI:**

1. Open **Strategies**.
2. Download `strategy_template.py`.
3. Edit `STRATEGY` and `build()`.
4. Import the file and select it in **New run**.

**Security note:** plugin code runs locally with normal Python permissions. Import only files you trust. The AST check is a safety rail, not a sandbox.

**Plugin tip:** UI parameters arrive as floats. Convert a period to `int(...)` before using it in `rolling()`.

### Fixed-price stops and R targets

Strategy plugins can set exits on the entry bar through the `ExecContext` fields:

| Field | Meaning |
| --- | --- |
| `ctx.stop_loss_price` | Fixed long/short stop-loss price, independent of entry price |
| `ctx.stop_profit_price` | Fixed long/short take-profit price, independent of entry price |
| `ctx.stop_profit_r` | Take-profit as an R multiple of the actual stop-loss risk; requires a stop loss |

Use **one loss method** (`stop_loss`, `stop_loss_pct`, `stop_loss_price`) and **one profit method** (`stop_profit`, `stop_profit_pct`, `stop_profit_price`, `stop_profit_r`). Valid combinations include fixed loss plus R target, fixed loss plus percent target, and percent loss plus fixed target. Conflicting fields raise a clear error. Strategy-specific stops take priority over the matching global risk setting; global settings still apply to the other side when the strategy does not define one.

Fixed-price and R rules:

- Fixed levels never move with the entry price. R is resolved at fill time from the actual entry fill price and the actual stop-loss distance.
- For strategies using these fields, the event order within each bar is deterministic: opening gaps through existing protective levels (including `hold_bars` exits configured with an `Open` fill), scheduled Open exits, scheduled Open entries, forced end-of-backtest Open exits, then intrabar High/Low stops (including entries opened at Open), then non-open orders, then capture. Non-open orders run after intrabar stops so their unknown position inside the bar is not treated optimistically. Final account state includes Open-priced forced exits, and new entries on a side already exited by an Open-priced forced exit are blocked so an entry cannot be booked after its forced exit.
- Exits are checked against OHLC data. A normal touch exits at the configured level; a gap through the level exits at the bar's `Open`. If both levels are touched in one bar, the opening gap is checked first, then stop loss wins the ambiguous intrabar order.
- When the entry fills at the bar's `Open` (the Edge Bench default for both market and limit orders), fixed stops are active on the entry bar too. For non-open fills (`Close`/`Middle`/custom), fixed stops start on the next bar because the intrabar order is unknown.
- Entry levels are validated against both the raw reference price (for example `Open`) and the actual slipped fill price. If either price is already on the wrong side of a fixed SL/TP level, the new-entry component is rejected before any entry trade, fee, or position is booked; a warning states the reason. For an order that also closes an existing opposite position, the valid exit component still executes.
- Spread, slippage, and commission continue through the existing PyBroker paths and are applied once. Core output schemas are unchanged; the trade ledger adds `initial_stop_loss` and `risk_basis` metadata. Trades carry engine order IDs, so the ledger matches each trade to its exact entry/exit order even when several same-direction orders occur in one candle.
- Fixed/R stops cannot be combined with `stop_loss_limit`, `stop_loss_exit_price`, `stop_profit_limit`, or `stop_profit_exit_price`. Trailing and time stops remain available in supported combinations.
- Legacy strategies that use only percentage, distance, trailing, or time stops keep the original PyBroker execution path and ATR-based risk/R calculations.

Trade-ledger risk: for entries using the new fields with a valid initial stop loss, `initial_risk = abs(executed_entry - initial_stop_loss) × quantity × multiplier`, `r_multiple = net_pnl / initial_risk`, and `risk_basis = "initial_stop"`. The initial stop is captured from the engine at entry fill, so later stop changes/removals or disabled stop capture do not change it. Partial exits use their closed quantity. When no valid initial stop exists, `risk_basis = "unavailable"` and risk/R are NaN. Legacy trades keep `risk_basis = "atr"`.

The pinned engine build is `lib-pybroker==2.0.3+edgebench.2` from `vendor/pybroker-2.0.3`. `requirements.txt` installs that local build directly, so normal CLI/UI use needs no `PYTHONPATH`. The engine validates its exact version, patch ID, and stop policy on startup and refuses incompatible builds with a clear error. Every `run.json` records `engine.version`, `engine.installed_version`, `engine.patch`, and `engine.stop_execution_policy`.

```powershell
python -m pip install -r requirements.txt
# optional editable install of Edge Bench itself (engine already pinned above):
python -m pip install --no-deps -e .
python -m edgebench backtest --help
```

See [docs/ABSOLUTE_STOPS.md](docs/ABSOLUTE_STOPS.md) for the full contract and [vendor/pybroker-2.0.3/PATCH_NOTES.md](vendor/pybroker-2.0.3/PATCH_NOTES.md) for installation and maintenance.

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
python -m edgebench backtest --symbol BTCUSDT --timeframe 1h --strategy YOUR_STRATEGY --param YOUR_PARAM=VALUE
```

`--root` lets you use a separate workspace with its own `config` and `data` folders. Run `python -m edgebench backtest --help` for execution flags.

## Data

The app reads only `data/bars` and does not download market data.

```text
data/bars/<SYMBOL>_<slug>.parquet
```

Required columns are `timestamp`, `open`, `high`, `low`, and `close`; `volume` is optional. Timestamps are UTC. Use `1min` for 1-minute files and `1mon` for monthly files; other slugs match the timeframe label.

Perpetual futures symbols use the `_PERP` suffix, for example `BTCUSDT_PERP`, so spot and futures bars and cost entries never share a symbol. Binance USD-M funding rates are stored separately as `data/funding/<SYMBOL>_PERP_funding.parquet` (with `funding_time`, `funding_interval_hours`, and `funding_rate`). Funding is charged per trade in the trade ledger using the last completed bar price at each funding time: positive rates cost longs and credit shorts, negative rates do the reverse. Missing or invalid funding data for a `_PERP` symbol stops the run instead of assuming zero; the cost stress scenario multiplies funding by `funding_multiplier`. Like carry, funding affects `net_pnl` and the trade ledger but not PyBroker's `market_value` curve used for Sharpe and drawdown.

Full bar data is not committed because it is large. `data/bars`, `data/funding`, and `data/source` are ignored. A small raw sample is intentionally kept under `data/sample/` for reference; it is not loaded at runtime. Test fixtures under `tests/fixtures/` are used only by the suite and CI.

The **Data** page shows a green check or red cross for every dataset, plus its date coverage, row count, file size, and failure reasons.



## Verdicts

| Verdict | Meaning |
| --- | --- |
| **Candidate** (`PAPER-TEST`) | Evidence is admissible and the test folds pass the economic guards. The idea can move to paper trading. |
| **Rejected** (`REJECT`) | Evidence is sufficient, but an economic or risk criterion failed. |
| **Needs more data** (`INCONCLUSIVE`) | Evidence is not admissible yet: too few trades, weak coverage, high concentration, or incomplete costs. |
| **No verdict** (`UNSCORED`) | A single-range backtest or raw walkforward. Useful for inspection, not the guarded decision. |

The guards cover minimum trades per fold, positive folds, active-day coverage, single-trade concentration, complete cost inputs, base and stressed expectancy, mark-to-market maximum drawdown, annualized profit and trade count, Sharpe, and optional Sortino/Calmar. Sharpe and drawdown come from the continuous test-period PyBroker `market_value` curve, which includes unrealized short PnL. If that curve is unavailable, the Optimize verdict is `INCONCLUSIVE`; the code does not fall back to `equity` because that can hide an open short loss. The drawdown guard uses every recorded point inside the exact test start/end timestamps (not only daily closes) and the percent decline from the running peak by default, so open-position losses count. Daily dates are used only for the Sharpe series and calendar window. Candidate decisions require a single optimization window. Folds are for stability. All thresholds live in Settings.

## Outputs

Each run is written to `runs/` and its report to `reports/`:

- `runs/index.jsonl` for a quick index.
- `runs/<run-id>/run.json` for settings, parameters, summary, verdict, and reasons.
- `runs/<run-id>/trades.csv` for the trade ledger with separated costs.
- `runs/<run-id>/equity.csv` for the equity curve.
- Optional PyBroker artifacts for signals, orders, stops, portfolio bars, and position bars.
- `reports/<run-id>.html` for a standalone shareable report.

`runs/` and `reports/` are ignored by Git. Rebuild a report with:

```powershell
python -m edgebench report <run-id>
```

## Configuration

Settings are editable from the UI (**Simple** and **Advanced**) or directly in JSON:

| File | Purpose |
| --- | --- |
| `config/settings.json` | Sizing, execution, risk, orders, validation, optimize, and walkforward defaults |
| `config/costs.json` | Per-instrument cost inputs and material flags |
| `config/strategies.json` | Parameter ranges for built-in strategies |
| `config/instruments.json` | Display names, currencies, contract sizes, lots, and leverage |

Saves are atomic and create a timestamped backup under `config/backups/`. Existing runs keep their own settings snapshot. Defaults follow Alpari contract sizes for EURUSD/GBPUSD and XAUUSD; change them for your venue. Margin-call and stop-out levels are configurable. Legacy percentage/distance stops keep their existing PyBroker behavior; fixed-price and R-based stops use the documented event order, bar OHLC, gap, and entry-bar rules without tick data.

## Quality

```powershell
python -m pytest
python -m ruff check .
```

CI runs lint, format checks, and tests on every push and pull request, using the fixtures in `tests/fixtures/`.

## Limits

- This is a research tool. It has no broker connection, live order routing, or exchange execution.
- It does not provide investment advice or guarantee results.
- Data quality, cost assumptions, and parameter choices remain your responsibility.
- Plugins execute arbitrary Python. Treat them like any other local script.
- No source can promise which setup will work in the future; this tool tests evidence.

## License

MIT. See [LICENSE](LICENSE).
