# Batch Backtest Comparison — Design

- Date: 2026-12-27
- Status: Proposed for user review
- Topic: multi-symbol comparison through independent single-symbol backtests

## Summary

Add a **Batch Backtest** mode that runs the same strategy and fixed parameters on
several instruments independently, one normal Backtest run per symbol, and then
shows a side-by-side comparison in a new **Multi symbol runs** tab inside the Runs
page.

The batch has no shared capital, no shared positions, no portfolio accounting,
no Optimize, and no Walkforward. Each symbol is a separate research experiment.

## Goals

- Run one strategy and one fixed parameter set across multiple symbols with one
  common timeframe and one shared date range.
- Create normal, inspectable Backtest runs with their existing reports and trade
  ledgers.
- Produce a batch comparison record and a side-by-side comparison table.
- Keep failures isolated: one unavailable or invalid symbol must not stop the
  other symbols.
- Preserve all single-symbol behavior and existing run/report formats.

## Non-goals

- Shared-capital portfolio simulation.
- Simultaneous positions across symbols.
- Independent parameters per symbol.
- Batch Optimize or batch Walkforward.
- Portfolio-level verdicts, Candidate/Reject labels, or shared PnL.
- CLI batch command in this phase.

## User flow

1. Open **New run**.
2. Select Mode = **Batch Backtest**.
3. Select two or more symbols from a multiselect.
4. Choose one timeframe from the **intersection** of the selected symbols'
   available timeframes. The user chooses it manually from that common list.
5. Choose one start date and one end date.
6. Choose the strategy and one fixed parameter set.
7. Configure sizing, execution, costs, and dates as in a normal Backtest.
8. Run the batch.
9. The batch creates one normal Backtest run per valid symbol.
10. Open **Runs → Multi symbol runs** to view the batch and comparison table, or
    open each symbol's normal run from the table.

## Storage and data model

Each symbol keeps the existing structure:

```text
runs/<run_id>/run.json
runs/<run_id>/trades.csv
runs/<run_id>/portfolio.csv
reports/<run_id>.html
runs/index.jsonl
```

The batch adds:

```text
runs/batches/<batch_id>.json
reports/<batch_id>.html
```

`batch_id` uses the format `b-<12 lowercase hex characters>`.

The batch JSON is self-describing:

```json
{
  "batch_id": "b-...",
  "created_at": "2026-12-27T...",
  "mode": "batch_backtest",
  "strategy": "...",
  "timeframe": "1h",
  "params": {},
  "start": "...",
  "end": "...",
  "symbols": ["..."],
  "settings": {},
  "sizing": {},
  "items": [
    {
      "symbol": "...",
      "run_id": "r-... or null",
      "ok": true,
      "error": null,
      "metrics": {}
    }
  ]
}
```

- `runs/batches/` is local research output and follows the existing `runs/`
  gitignore rule.
- `reports/<batch_id>.html` is local output and follows the existing `reports/`
  gitignore rule.
- Normal runs remain the source of truth for trades, equity, and per-run reports.
- The batch record stores snapshot values for comparison display and batch
  history; it does not duplicate the full trade ledger.

## Backend

Add `edgebench/batch.py` with:

- `run_batch_backtest_job(...) -> tuple[str, dict[str, Any]]`
- `list_batches(root) -> list[dict[str, Any]]`
- `load_batch(batch_id, root) -> dict[str, Any] | None`
- a batch comparison report writer, reusing the existing report styling where
  practical.

`run_batch_backtest_job`:

1. Validate non-empty, unique symbol list; enforce at least two symbols.
2. Validate the timeframe exists for every selected symbol.
3. Validate the date range is non-empty.
4. For each symbol, independently:
   - verify the symbol's cost model is complete before running;
   - call `run_backtest_job` with one symbol, the common timeframe, strategy,
     fixed parameters, date range, and a deep copy of the base settings;
   - catch per-symbol errors and record them without stopping the batch.
5. Build comparison rows from each successful run's `summary`:
   - symbol, run_id, trades, net_pnl, profit_factor, win_rate, expectancy,
     max_drawdown_pct, sharpe, costs.
6. Write the batch JSON and batch HTML report.
7. Return the batch record.

Constraints:

- Do not modify `run_backtest_job` semantics.
- Do not create a shared portfolio.
- Do not sum net PnL across symbols; show descriptive comparison only.
- Do not assign Candidate/Reject verdicts. Every run remains `UNSCORED`.
- Use a fresh copy of settings per symbol so one symbol cannot mutate settings
  used by the next symbol.

## Comparison table

Columns:

| Column | Meaning |
| --- | --- |
| Symbol | instrument |
| Run | run ID or `failed` |
| Trades | closed trades |
| Net P&L | symbol-local net P&L |
| PF | symbol-local profit factor |
| Win rate | symbol-local win rate |
| Expectancy | symbol-local expectancy |
| Max DD % | symbol-local max drawdown percentage |
| Sharpe | symbol-local Sharpe |
| Costs | symbol-local total costs |

Footer summary:

- number of successful symbols
- number profitable / unprofitable
- median profit factor across successful symbols

The footer never displays a summed portfolio PnL.

## UI

### New run page

Add Mode = `Batch Backtest` beside Backtest / Optimize / Walkforward.

When selected:

- Symbol control becomes a multiselect supporting multiple symbols.
- Timeframe control contains only timeframes available for all selected symbols;
  the user selects one manually.
- Strategy and fixed parameter inputs are the same as Backtest.
- Optimize/Walkforward-only controls are hidden.
- Date, sizing, execution, and cost controls remain the Backtest controls.
- Run action reports per-symbol progress and then opens/links to the comparison.

### Runs page

Add two tabs/segments inside the existing Runs page:

- `Single runs` — unchanged current Runs content.
- `Multi symbol runs` — list of batches with created date, strategy, timeframe,
  date range, symbol count, success/failure counts, and buttons to inspect a
  batch.

No new sidebar icon or navigation item is added.

Batch detail shows:

- batch metadata
- comparison table
- failed-symbol error messages, if any
- buttons/links to open each successful normal run
- link to the batch HTML report

## Error handling

- Empty or single-symbol selection: reject before creating a batch.
- No common timeframe: explain and disable the run.
- Missing data for one symbol: record a failed item with the exception message;
  continue other symbols.
- Incomplete cost model for one symbol: record a failed item; do not run it with
  silently zero costs.
- If all symbols fail: still write the batch record with failed items so the
  failure is reproducible.
- Batch report must remain readable when some rows are failed.

## Validation and guard semantics

- Batch is explicitly a comparison workflow, not a guarded decision.
- Each successful item is a normal Backtest run with status `UNSCORED`.
- Existing Optimize guards (sample folds, drawdown, Sharpe, etc.) are unchanged.
- No aggregate verdict is created from batch rows.

## Testing

Add tests for:

- batch with two symbols creates two normal runs, one batch record, and a
  comparison table;
- same strategy/params/timeframe/date range are applied to every symbol;
- one failing symbol does not prevent the other symbol from completing;
- incomplete cost model is reported as a failed item, not run silently;
- an empty or one-symbol selection is rejected;
- batch list/load round-trip;
- batch HTML report includes every successful and failed symbol;
- Runs page has `Single runs` and `Multi symbol runs` tabs;
- New run page offers Batch Backtest and uses a multiselect for symbols;
- all existing single-symbol tests remain passing.

## Compatibility

- Existing single-symbol Backtest, Optimize, Walkforward, runs, reports, and
  plugins are unchanged.
- Existing `runs/index.jsonl` schema is unchanged; batch records live separately.
- Potential future extension: shared-capital portfolio mode would be a separate
  design, not part of this feature.
