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


def test_manual_plugin_file_is_discovered_without_restart(tmp_path: Path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "strategies.json").write_text("{}", encoding="utf-8")
    name = "manual_discovery_test"
    source = STRATEGY_TEMPLATE.replace("my_strategy", name)
    assert name not in load_strategy_catalog(tmp_path)
    plugin_dir = tmp_path / "strategies"
    plugin_dir.mkdir()
    (plugin_dir / f"{name}.py").write_text(source, encoding="utf-8")
    assert name in load_strategy_catalog(tmp_path)


def test_reject_unsafe_import(tmp_path: Path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "strategies.json").write_text("{}", encoding="utf-8")
    source = STRATEGY_TEMPLATE.replace("import numpy as np", "import os\nimport numpy as np")
    with pytest.raises(StrategyError):
        import_plugin_source(source, root=tmp_path)
    assert not (tmp_path / "strategies" / "my_strategy.py").exists()


def teardown_module(module):
    reload_plugins(PROJECT_ROOT)
