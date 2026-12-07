from __future__ import annotations

from pathlib import Path

import pytest

from edgebench.config import PROJECT_ROOT
from edgebench.strategies import (
    PLUGIN_REGISTRY,
    STRATEGY_TEMPLATE,
    StrategyError,
    import_plugin_source,
    load_strategy_catalog,
    reload_plugins,
)


def test_import_strategy_template(tmp_path: Path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "strategies.json").write_text("{}", encoding="utf-8")
    metadata = import_plugin_source(STRATEGY_TEMPLATE, root=tmp_path)
    assert metadata["name"] == "my_strategy"
    assert (tmp_path / "strategies" / "my_strategy.py").exists()
    assert "my_strategy" in load_strategy_catalog(tmp_path)
    assert "my_strategy" in PLUGIN_REGISTRY


def test_reject_unsafe_import(tmp_path: Path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "strategies.json").write_text("{}", encoding="utf-8")
    source = STRATEGY_TEMPLATE.replace(
        "import numpy as np", "import os\nimport numpy as np"
    )
    with pytest.raises(StrategyError):
        import_plugin_source(source, root=tmp_path)
    assert not (tmp_path / "strategies" / "my_strategy.py").exists()


def teardown_module(module):
    reload_plugins(PROJECT_ROOT)
