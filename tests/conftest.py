from __future__ import annotations

import copy
from pathlib import Path

import pytest

from edgebench.config import PROJECT_ROOT
from edgebench.engine import configure_output, reset_registry
from edgebench.research import ResearchContext


@pytest.fixture(autouse=True)
def quiet_pybroker():
    configure_output(quiet=True)
    reset_registry()
    yield
    reset_registry()


@pytest.fixture()
def context() -> ResearchContext:
    base = ResearchContext.load(PROJECT_ROOT)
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
        strategies=base.strategies,
        instruments=base.instruments,
        root=base.root,
    )


@pytest.fixture()
def temp_output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr("edgebench.research.runs_dir", lambda root=None: tmp_path / "runs")
    monkeypatch.setattr("edgebench.research.reports_dir", lambda root=None: tmp_path / "reports")
    return tmp_path
