"""Configuration loading and path resolution."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]

TIMEFRAME_SLUGS: dict[str, str] = {"1m": "1min", "1M": "1mon"}
TIMEFRAME_MINUTES: dict[str, int | None] = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
    "1w": 10080,
    "1M": None,
}
PYBROKER_TIMEFRAMES: dict[str, str] = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
    "1w": "1w",
    "1M": "30d",
}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_settings(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return load_json(Path(root) / "config" / "settings.json")


def load_costs(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return load_json(Path(root) / "config" / "costs.json")


def load_strategies(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return load_json(Path(root) / "config" / "strategies.json")


def load_instruments(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return load_json(Path(root) / "config" / "instruments.json")


def timeframe_slug(timeframe: str) -> str:
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError(f"Unsupported timeframe: {timeframe!r}")
    return TIMEFRAME_SLUGS.get(timeframe, timeframe)


def pybroker_timeframe(timeframe: str) -> str:
    if timeframe not in PYBROKER_TIMEFRAMES:
        raise ValueError(f"Unsupported timeframe: {timeframe!r}")
    return PYBROKER_TIMEFRAMES[timeframe]


def bars_path(symbol: str, timeframe: str, root: Path = PROJECT_ROOT) -> Path:
    return Path(root) / "data" / "bars" / f"{symbol}_{timeframe_slug(timeframe)}.parquet"


def runs_dir(root: Path = PROJECT_ROOT) -> Path:
    return Path(root) / "runs"


def reports_dir(root: Path = PROJECT_ROOT) -> Path:
    return Path(root) / "reports"
