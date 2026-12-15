from __future__ import annotations

import copy
from pathlib import Path

import pytest

from edgebench.config import PROJECT_ROOT
from edgebench.engine import configure_output, reset_registry
from edgebench.research import ResearchContext
from edgebench.strategies import _build_ema_cross_ls, register_strategy

FIXTURE_STRATEGY = {
    "name": "fixture_trend",
    "display_name": "Fixture Trend",
    "description": "Neutral test-only trend strategy.",
    "params": [
        {"name": "fast", "default": 9, "low": 2, "high": 50, "step": 1},
        {"name": "slow", "default": 20, "low": 3, "high": 200, "step": 1},
    ],
    "warmup": 25,
}


def _install_fixture_strategy() -> None:
    register_strategy(FIXTURE_STRATEGY)(_build_ema_cross_ls)


@pytest.fixture(autouse=True)
def quiet_pybroker():
    configure_output(quiet=True)
    reset_registry()
    yield
    reset_registry()


@pytest.fixture()
def context() -> ResearchContext:
    base = ResearchContext.load(PROJECT_ROOT)
    _install_fixture_strategy()
    strategies = dict(base.strategies)
    strategies[FIXTURE_STRATEGY["name"]] = FIXTURE_STRATEGY
    settings = copy.deepcopy(base.settings)
    settings["sizing"].update(
        {
            "initial_cash": 100_000.0,
            "mode": "value",
            "value": 10_000.0,
        }
    )
    settings["validation"].update(
        {
            "training_fraction": 0.25,
            "test_folds": 3,
        }
    )
    return ResearchContext(
        settings=settings,
        costs=base.costs,
        strategies=strategies,
        instruments=base.instruments,
        root=base.root,
    )


@pytest.fixture()
def temp_output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr("edgebench.research.runs_dir", lambda root=None: tmp_path / "runs")
    monkeypatch.setattr("edgebench.research.reports_dir", lambda root=None: tmp_path / "reports")
    return tmp_path
