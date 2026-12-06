from __future__ import annotations

import json
from pathlib import Path

from edgebench.config import PROJECT_ROOT, load_costs, load_settings, load_strategies
from edgebench.settings import save_config, validate_settings


def test_default_settings_validate():
    assert validate_settings(load_settings()) == []


def test_save_config_writes_backups(tmp_path: Path):
    config = tmp_path / "config"
    config.mkdir()
    settings = load_settings()
    costs = load_costs()
    strategies = load_strategies()
    for name, payload in (
        ("settings.json", settings),
        ("costs.json", costs),
        ("strategies.json", strategies),
    ):
        (config / name).write_text(json.dumps(payload), encoding="utf-8")

    save_config(
        settings=settings,
        costs=costs,
        strategies=strategies,
        root=tmp_path,
    )
    assert json.loads((config / "settings.json").read_text(encoding="utf-8")) == settings
    assert list((config / "backups").glob("settings-*.json"))
    assert list((config / "backups").glob("costs-*.json"))
    assert list((config / "backups").glob("strategies-*.json"))


def test_project_root_is_unchanged():
    assert (PROJECT_ROOT / "config" / "settings.json").exists()
