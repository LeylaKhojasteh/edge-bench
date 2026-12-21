# Vendored PyBroker 2.0.3+edgebench.2

This directory contains the pinned Edge Bench build of PyBroker with native support for absolute price stops, R-based profit targets, event-ordered stop execution, and trade risk metadata. It is the main `lib-pybroker` dependency through `requirements.txt` and `pyproject.toml`.

## Version and runtime identity

- Distribution: `lib-pybroker`
- Version: `2.0.3+edgebench.2`
- Patch ID: `absolute-stops-event-order-2`
- Package constants (`pybroker.__init__`): `__version__`, `EDGEBENCH_PATCH`, `STOP_EXECUTION_POLICY`

Edge Bench validates all of these at engine startup. `run.json` stores the actual installed version, patch ID, and stop execution policy.

## Changed files

- `pybroker/__init__.py`: custom version, patch ID, and stop execution policy metadata.
- `pybroker/context.py`: new `ExecContext.stop_loss_price`, `stop_profit_price`, `stop_profit_r` fields, validation/creation, per-bar reset, ordered-mode partial-exit intent marking.
- `pybroker/portfolio.py`: `Stop.price`/`Stop.r_multiple`, `Entry`/`Trade` initial-stop, risk-basis, and entry/exit order-ID metadata, fill-time fixed/R resolution, OHLC/gap/SL-priority triggers, two-price entry validation, mixed close/open validation isolation, event-ordered open/intrabar stop methods (including Open-priced time stops), and ordered stop tracking.
- `pybroker/strategy.py`: event-ordered pipeline in `backtest_executions` for strategies using fixed/R stops (open gaps, exits, mixed, entries, Open-priced forced exits before intrabar stops, intrabar stops, non-open orders after intrabar stops with post-forced-exit new entries blocked), result-level ordered-mode activation, and entry-bar stop calls for legacy compatibility.

No changes were made to `optimize.py`, `scope.py`, `slippage.py`, `common.py`, `eval.py`, or `model.py`.

## Installation

Standard project install from the repository root (installs this pinned build and the rest of the project requirements):

```powershell
python -m pip install -r requirements.txt
```

Optional editable install of Edge Bench itself (after requirements; the pinned engine is already installed):

```powershell
python -m pip install --no-deps -e .
```

Direct engine install/update:

```powershell
python -m pip install --no-deps --force-reinstall ./vendor/pybroker-2.0.3
```

## Maintenance

Keep the diff against upstream PyBroker 2.0.3 limited to the four files listed above. Before each upstream or patch update:

1. Update `__version__` and `EDGEBENCH_PATCH` and the root dependency pin.
2. Run the full test suite (`python -m pytest`) without path overrides.
3. Re-run the legacy reference baseline and confirm trades, orders, stops, equity, metrics, and validation payloads are unchanged except allowed metadata columns.
4. Verify a fresh virtual environment install from `requirements.txt`.
