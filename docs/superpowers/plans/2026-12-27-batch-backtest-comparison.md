# Batch Backtest Comparison Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Batch Backtest comparison that runs independent Backtest runs for several symbols with the same fixed strategy, fixed parameters, common timeframe, and common date range, then shows a per-symbol comparison in a new Runs tab.

**Architecture:** A new `edgebench/batch.py` module validates the batch request, calls the existing `run_backtest_job` once per symbol with isolated settings copies, writes a batch JSON record and HTML comparison report, and returns per-symbol comparison rows. `edgebench/web.py` adds Mode = Batch Backtest and a tab-like view in the Runs page; single-symbol jobs and guard semantics stay unchanged.

**Tech Stack:** Python 3.11, existing PyBroker/Edge Bench research stack, Streamlit, pandas, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-27-batch-backtest-comparison-design.md`

## Global Constraints

- Only Batch Backtest is added; no Optimize, Walkforward, or shared-capital portfolio batch mode.
- Same strategy, fixed parameters, common timeframe, and common date range for every symbol.
- Each symbol is an independent normal Backtest run; no shared positions, cash, margin, or PnL.
- Batch never assigns Candidate/Reject; every normal run remains `UNSCORED`.
- Batch records live under `runs/batches/<batch_id>.json`; batch HTML reports under `reports/<batch_id>.html`; both remain gitignored.
- No new sidebar icon or navigation item; the new view is a tab/segment inside Runs named `Multi symbol runs`.
- Do not change existing single-symbol behavior, run payload schema, or `runs/index.jsonl`.
- Do not modify the strategy plugin API or PyBroker vendor code.
- At least two unique symbols and a non-empty common timeframe are required.
- A failed symbol must not stop the remaining symbols; an incomplete cost model fails only that symbol.
- `pytest`, `ruff check`, and `ruff format --check` must pass before final completion.

## Review Focus

- Empty or single-symbol batch selection must be rejected before any run or batch record is created.
- A symbol with missing data/timeframe or an incomplete cost model must produce a failed item and leave other symbols unaffected.
- Duplicate symbol input must be deduplicated; if fewer than two remain, reject.
- All-symbols-failed batch must still write a readable batch record/report and render without crashing.
- Malformed or partially written batch JSON in `runs/batches/` must be skipped by the batch list rather than crashing the Runs page.

---

### Task 1: Batch backend, persistence, and reports

**Files:**
- Create: `edgebench/batch.py`
- Create: `tests/test_batch.py`
- Modify: none

**Interfaces:**
- Produces:
  - `run_batch_backtest_job(*, symbols: Sequence[str], timeframe: str, strategy: str, params: Mapping[str, Any] | None = None, start: Any = None, end: Any = None, notional: float | None = None, root: Path = PROJECT_ROOT, context: ResearchContext | None = None, on_progress: Callable[[int, int, str], None] | None = None) -> tuple[str, dict[str, Any]]`
  - `list_batches(root: Path = PROJECT_ROOT) -> list[dict[str, Any]]`
  - `load_batch(batch_id: str, root: Path = PROJECT_ROOT) -> dict[str, Any] | None`
  - `write_batch_report(batch: Mapping[str, Any], destination: Path) -> None`
- Consumes: `@/D:/MY PYTHON/git/edge-bench/edgebench/research.py` `run_backtest_job`, `ResearchContext`; `@/D:/MY PYTHON/git/edge-bench/edgebench/costs.py` `load_cost_model`; `@/D:/MY PYTHON/git/edge-bench/edgebench/data.py` `available_timeframes`; `@/D:/MY PYTHON/git/edge-bench/edgebench/config.py` `runs_dir`, `reports_dir`.

- [ ] **Step 1: Write failing backend tests**

Add `tests/test_batch.py` with a fixture that patches `edgebench.batch.runs_dir` and `edgebench.batch.reports_dir` to `temp_output` (and relies on existing `context`/`temp_output` fixtures). Tests:

```python
def test_batch_creates_independent_runs(context, batch_output):
    batch_id, batch = run_batch_backtest_job(
        symbols=["BTCUSDT", "XAUUSD"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-04-01",
        context=context,
    )
    assert batch_id.startswith("b-")
    assert len(batch["items"]) == 2
    assert all(item["ok"] for item in batch["items"])
    assert len({item["run_id"] for item in batch["items"]}) == 2
    assert (batch_output / "runs" / "batches" / f"{batch_id}.json").exists()
    assert (batch_output / "reports" / f"{batch_id}.html").exists()
```

Also add tests for: single-symbol rejection; duplicate/short symbol rejection; missing-timeframe symbol continuing the other symbol; incomplete cost model produces a failed item; `list_batches`/`load_batch` round-trip; malformed batch file skipped; batch report contains a row for every item and error text for failed items.

- [ ] **Step 2: Run the batch tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_batch.py -q`
Expected: FAIL with `ModuleNotFoundError` or missing `run_batch_backtest_job`.

- [ ] **Step 3: Implement `edgebench/batch.py`**

Implement exact behavior:

- `batch_id = f"b-{uuid.uuid4().hex[:12]}"`.
- Validate unique non-empty symbols; require at least 2 else `ValueError`.
- Require explicit `start` and `end` (raise `ValueError` if either is missing); validate `start < end` else `ValueError`; validate timeframe is non-empty.
- Load context once if not provided.
- For each symbol in input order:
  - check `timeframe in available_timeframes(symbol)`; if not, append failed item without calling `run_backtest_job`;
  - load `load_cost_model(context.costs, symbol)`; if not `complete`, append failed item with error containing `incomplete cost model`; do not run;
  - create `symbol_context = ResearchContext(settings=copy.deepcopy(context.settings), costs=context.costs, strategies=context.strategies, instruments=context.instruments, root=context.root)`;
  - call `run_backtest_job(...)` with one symbol and the same strategy/params/date range;
  - on success record `run_id` and metrics from `payload["summary"]` for keys `trades`, `net_pnl`, `profit_factor`, `win_rate`, `expectancy`, `max_drawdown_pct`, `sharpe`, `costs`;
  - on exception record `ok=False`, `run_id=None`, `error=f"{type(exc).__name__}: {exc}"`;
  - call `on_progress(completed, total, symbol)` when provided.
- Write `runs/batches/<batch_id>.json` using UTF-8 JSON with `ensure_ascii=False`, converting non-JSON values through a safe helper.
- Build batch summary: `successful`, `failed`, `profitable`, `unprofitable`, `median_profit_factor` (median of successful non-null PFs; `None` if none).
- Write batch HTML report with a table of all items and summary counts; escape all dynamic text.
- `list_batches` scans `runs/batches/*.json`, skips malformed JSON, newest `created_at` first; `load_batch` reads one file or returns `None`.
- Do not sum net PnL across items.

- [ ] **Step 4: Run batch tests and full tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_batch.py -q`
Expected: PASS.
Run: `.\.venv\Scripts\python.exe -m pytest -q`
Expected: all current tests pass plus new batch tests.

- [ ] **Step 5: Commit**

```bash
git add edgebench/batch.py tests/test_batch.py
git commit -m "feat: add batch backtest comparison backend"
```

---

### Task 2: New run Batch Backtest UI

**Files:**
- Modify: `edgebench/web.py` (imports, `_apply_base_run` if needed, `_render_new_run`)
- Modify: `edgebench/i18n.py` (new UI strings)
- Modify: `tests/test_web.py`

**Interfaces:**
- Consumes: `run_batch_backtest_job` from Task 1; existing `NAV`, `available_timeframes`, `ResearchContext`, `MMODE` labels.
- Produces: Mode option `"Batch Backtest"`; symbol multiselect key `new_batch_symbols`; common timeframe selectbox key `new_timeframe`; after run sets `selected_batch`, `runs_view="multi"`, `nav_target=NAV[2]`, and reruns.

- [ ] **Step 1: Write failing UI tests**

Add `tests/test_web.py` tests using `AppTest`:

- navigating to New run and setting Mode to `Batch Backtest` shows a multiselect with key `new_batch_symbols`;
- selecting only one symbol and attempting submit does not create a batch and shows a validation error (use a monkeypatched `run_batch_backtest_job` spy to assert not called);
- with two symbols selected, the timeframe options are the intersection of available timeframes and calling submit calls the batch job with both symbols and one shared timeframe (mock the job and assert call arguments; avoid creating real runs).

- [ ] **Step 2: Run tests to verify failure**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_web.py -q`
Expected: new tests FAIL.

- [ ] **Step 3: Implement web changes**

- Add `Batch Backtest` to the Mode segmented control; render Mode before symbol selection so symbol control knows the mode.
- In `_render_new_run`:
  - for Batch mode use `st.multiselect("Symbols", symbols, key="new_batch_symbols", ...)`; for others keep the existing single selectbox/key `new_symbol`;
  - derive `selected_symbols` from the selection; if batch and fewer than 2 symbols, show error/disable run and return;
  - compute common timeframes as the intersection across all `selected_symbols`; if empty show error and return; default to `1h` if available;
  - keep strategy, fixed params, dates, sizing, execution, costs, and shared timeframe controls; hide Optimize/Walkforward-only fields for Batch;
  - on submit, call `run_batch_backtest_job(...)` with the selected symbols, timeframe, strategy, fixed params, dates, and `on_progress` updating `st.progress`;
  - on success store `st.session_state["selected_batch"] = batch_id`, `st.session_state["runs_view"] = "multi"`, `st.session_state["nav_target"] = NAV[2]`, `st.session_state["skip_preload_once"] = True`, and `st.rerun()`;
  - on failure show `st.error` with the exception.
- Add FA entries and EN auto entries for: `Batch Backtest`, `Multi symbol runs`, `Single runs`, `Runs view`, `Symbols`, `Select at least two symbols.`, `No common timeframe for the selected symbols.`, `Batch report`.

- [ ] **Step 4: Run UI tests and full tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_web.py -q`
Expected: PASS.
Run: `.\.venv\Scripts\python.exe -m pytest -q`
Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add edgebench/web.py edgebench/i18n.py tests/test_web.py
git commit -m "feat: add batch backtest mode to new run UI"
```

---

### Task 3: Runs page Multi symbol runs view

**Files:**
- Modify: `edgebench/web.py` (`_render_runs`, new `_render_single_runs`, `_render_multi_symbol_runs`)
- Modify: `tests/test_web.py`
- Modify: `edgebench/i18n.py` only if new labels are needed

**Interfaces:**
- Consumes: `list_batches`, `load_batch` from Task 1; batch record fields from Task 1; existing run open flow.
- Produces: Runs page view selector key `runs_view` with values `single` and `multi`; batch selector key `selected_batch`; open-run buttons for successful batch items.

- [ ] **Step 1: Write failing Runs-page tests**

Add `tests/test_web.py` tests:

- Runs page renders a `runs_view` control with `Single runs` and `Multi symbol runs` options even when there are no single runs;
- when a batch record exists in a temp/patched batch list, selecting `multi` shows a comparison table with the batch's symbol rows and error text for a failed row;
- clicking an open-run control for a successful item sets `selected_run` and navigates to Runs.

Use monkeypatching of `edgebench.web.list_batches`/`load_batch` (or a temp output root) to avoid depending on real runs.

- [ ] **Step 2: Run tests to verify failure**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_web.py -q`
Expected: new tests FAIL.

- [ ] **Step 3: Implement Runs tabs**

- Rename the existing `_render_runs` body to `_render_single_runs` without changing its single-run behavior.
- New `_render_runs` renders the Runs title, a segmented control/`st.tabs`-style view selector keyed `runs_view` with `Single runs` and `Multi symbol runs`, then calls the matching renderer even if single runs are empty.
- `_render_multi_symbol_runs`:
  - loads `list_batches(PROJECT_ROOT)`;
  - if empty shows an info message;
  - selects a batch using key `selected_batch` and shows created date, strategy, timeframe, date range, symbol count, success/failed counts;
  - renders a comparison table with columns Symbol, Run, Trades, Net P&L, PF, Win rate, Expectancy, Max DD %, Sharpe, Costs; failed rows show `failed` and the error;
  - shows the summary counts and median PF, never summed PnL;
  - provides an open button for each successful item that sets `selected_run`, `nav_target=NAV[2]`, and reruns;
  - shows the batch report path and a download/open control for `reports/<batch_id>.html`.
- Keep existing Runs single-list behavior and all existing UI tests green.

- [ ] **Step 4: Run tests and full suite**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_web.py -q`
Expected: PASS.
Run: `.\.venv\Scripts\python.exe -m pytest -q`
Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add edgebench/web.py tests/test_web.py edgebench/i18n.py
git commit -m "feat: add multi symbol runs view"
```

---

### Task 4: Final verification and documentation

**Files:**
- Modify: `README.md` only if a short Batch Backtest usage note is needed
- Verify: all changed files and test suite

**Interfaces:**
- Consumes: all prior tasks.
- Produces: verified feature and final report.

- [ ] **Step 1: Run full checks**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Expected: all pass.

- [ ] **Step 2: Manual smoke check**

Start the UI with `.\.venv\Scripts\python.exe -m edgebench serve`, run a Batch Backtest with two symbols on one common timeframe, verify two independent runs appear in Single runs, the batch appears in Multi symbol runs, the comparison table shows both symbols, and one failed symbol (if tested) is reported without stopping the other.

- [ ] **Step 3: Commit any final documentation changes**

```bash
git add README.md
git commit -m "docs: document batch backtest comparison"
```

Skip this commit if README was not changed.
