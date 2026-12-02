from __future__ import annotations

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
    return ResearchContext.load(PROJECT_ROOT)


@pytest.fixture()
def temp_output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr("edgebench.research.runs_dir", lambda root=None: tmp_path / "runs")
    monkeypatch.setattr("edgebench.research.reports_dir", lambda root=None: tmp_path / "reports")
    return tmp_path
