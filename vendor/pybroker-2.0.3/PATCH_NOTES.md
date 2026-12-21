# Vendored PyBroker 2.0.3 (Experimental)

This directory contains an isolated copy of PyBroker 2.0.3 with native support for absolute price stops and R-based profit targets. It is not referenced by `pyproject.toml` or `requirements.txt` yet.

## Usage

Run Edge Bench or tests with this copy ahead of the installed package:

```powershell
$env:PYTHONPATH = "$PWD\vendor\pybroker-2.0.3;$PWD"
python -m pytest
```

On POSIX: `PYTHONPATH=vendor/pybroker-2.0.3:. python -m pytest`.

## Changed files

- `pybroker/context.py`: new `ExecContext.stop_loss_price`, `stop_profit_price`, and `stop_profit_r` fields, stop validation/creation, per-bar reset and no-op handling.
- `pybroker/portfolio.py`: `Stop.price`/`Stop.r_multiple`, fixed/R stop resolution at fill, OHLC/gap/SL-priority trigger logic, invalid-entry rejection, same-bar entry stop check, and entry-bar tracking.
- `pybroker/strategy.py`: passes whether a fill occurred at Open and calls `Portfolio.check_entry_bar_stops` after order fills and before `capture_bar`.

No changes were made to `optimize.py`, `scope.py`, `slippage.py`, `common.py`, `eval.py`, or `model.py`.

## Installation after approval

Two supported options:

1. **Local dependency (recommended for the experimental build):** install this directory into the virtual environment with `pip install --no-deps --force-reinstall ./vendor/pybroker-2.0.3`. The directory now includes a minimal `pyproject.toml` using the upstream `lib-pybroker` 2.0.3 metadata. Alternatively, point `PYTHONPATH` at `vendor/pybroker-2.0.3` as shown above.
2. **Fork/upstream:** apply the same three-file patch to a controlled PyBroker fork, pin the fork revision in dependencies, and remove this vendor directory.

Maintenance contract: keep the three changed files tracked against upstream 2.0.3, add a regression test before each upstream upgrade, and re-run the reference baseline comparison. The feature is isolated to fixed/R stop branches; legacy stop paths must remain untouched.
