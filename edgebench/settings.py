"""Validated, backed-up writes for the global research configuration."""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from edgebench.config import PROJECT_ROOT


class SettingsError(ValueError):
    """Raised when a settings document is structurally invalid."""


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SettingsError(f"{name} must be a number")
    if value != value or value in (float("inf"), float("-inf")):
        raise SettingsError(f"{name} must be finite")
    return float(value)


def validate_settings(settings: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    data = settings.get("data", {})
    if not str(data.get("bars_dir", "")).strip():
        errors.append("data.bars_dir is required")
    if not str(data.get("timezone", "")).strip():
        errors.append("data.timezone is required")
    sizing = settings.get("sizing", {})
    execution = settings.get("execution", {})
    validation = settings.get("validation", {})
    optimize = settings.get("optimize", {})

    for name in ("initial_cash", "quantity_step"):
        try:
            value = _finite_number(sizing.get(name), f"sizing.{name}")
            if value <= 0:
                errors.append(f"sizing.{name} must be positive")
        except SettingsError as exc:
            errors.append(str(exc))
    sizing_mode = str(sizing.get("mode", "value"))
    if sizing_mode not in {"target_percent", "value", "amount", "lots"}:
        errors.append("sizing.mode is invalid")
    for name, upper in (("target_percent", 1.0), ("value", None), ("amount", None)):
        try:
            value = _finite_number(sizing.get(name), f"sizing.{name}")
            if value <= 0 or (upper is not None and value > upper):
                errors.append(f"sizing.{name} is out of range")
        except SettingsError as exc:
            errors.append(str(exc))
    precision = sizing.get("quantity_precision")
    if not isinstance(precision, int) or precision < 0:
        errors.append("sizing.quantity_precision must be a non-negative integer")

    mode = str(execution.get("position_mode", "default"))
    if mode not in {"default", "long_only", "short_only"}:
        errors.append("execution.position_mode is invalid")
    try:
        leverage = _finite_number(execution.get("leverage", 1.0), "execution.leverage")
        if leverage < 1:
            errors.append("execution.leverage must be >= 1")
    except SettingsError as exc:
        errors.append(str(exc))
    try:
        interest = _finite_number(execution.get("interest_rate", 0.0), "execution.interest_rate")
        if interest < 0:
            errors.append("execution.interest_rate cannot be negative")
    except SettingsError as exc:
        errors.append(str(exc))
    margin_call = execution.get("margin_call", {})
    try:
        call_level = _finite_number(
            margin_call.get("call_level_pct", 100.0), "execution.margin_call.call_level_pct"
        )
        stop_out_level = _finite_number(
            margin_call.get("stop_out_level_pct", 50.0),
            "execution.margin_call.stop_out_level_pct",
        )
        if call_level <= 0 or stop_out_level <= 0:
            errors.append("execution.margin_call levels must be positive")
        elif stop_out_level >= call_level:
            errors.append("execution.margin_call.stop_out_level_pct must be below call_level_pct")
    except SettingsError as exc:
        errors.append(str(exc))
    if execution.get("rotation"):
        if (
            execution.get("max_long_positions") is None
            and execution.get("max_short_positions") is None
        ):
            errors.append("rotation requires max_long_positions or max_short_positions")

    fraction = validation.get("training_fraction")
    try:
        value = _finite_number(fraction, "validation.training_fraction")
        if not 0 < value < 1:
            errors.append("validation.training_fraction must be between 0 and 1")
    except SettingsError as exc:
        errors.append(str(exc))
    for name in ("test_folds", "min_trades_per_test_fold", "min_positive_test_folds"):
        value = validation.get(name)
        if not isinstance(value, int) or value < 1:
            errors.append(f"validation.{name} must be a positive integer")
    for name in (
        "min_active_days",
        "max_single_day_share",
        "max_single_trade_profit_share",
        "max_unexplained_gap_hours",
    ):
        try:
            value = _finite_number(validation.get(name), f"validation.{name}")
            if value < 0:
                errors.append(f"validation.{name} cannot be negative")
        except SettingsError as exc:
            errors.append(str(exc))
    try:
        loss_pct = _finite_number(
            validation.get("max_tolerable_loss_pct"),
            "validation.max_tolerable_loss_pct",
        )
        if not 0.0 <= loss_pct <= 1.0:
            errors.append("validation.max_tolerable_loss_pct must be between 0 and 1")
    except SettingsError as exc:
        errors.append(str(exc))
    for name in (
        "min_annual_profit_pct",
        "min_annual_trades",
        "min_sharpe",
        "min_sortino",
        "min_calmar",
    ):
        try:
            value = _finite_number(validation.get(name), f"validation.{name}")
            if value < 0:
                errors.append(f"validation.{name} cannot be negative")
        except SettingsError as exc:
            errors.append(str(exc))
    for name in ("sortino_enabled", "calmar_enabled"):
        if not isinstance(validation.get(name), bool):
            errors.append(f"validation.{name} must be a boolean")
    for name in ("min_train_trades", "trials", "windows"):
        value = optimize.get(name)
        if not isinstance(value, int) or value < 1:
            errors.append(f"optimize.{name} must be a positive integer")
    if optimize.get("sampler") not in {"tpe", "grid", "random"}:
        errors.append("optimize.sampler is invalid")
    if optimize.get("score") not in {
        "return_drawdown",
        "profit_factor",
        "sharpe",
        "sortino",
        "expectancy",
        "total_return",
    }:
        errors.append("optimize.score is invalid")
    return errors


def validate_costs(costs: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for symbol, raw in costs.items():
        if symbol.startswith("_"):
            continue
        if not isinstance(raw, dict):
            errors.append(f"costs.{symbol} must be an object")
            continue
        for name in ("spread_bps", "slippage_bps", "commission_bps", "carry_bps_per_day"):
            value = raw.get(name)
            if value is None:
                if raw.get("material", {}).get(
                    name.replace("_bps_per_day", "").replace("_bps", ""), False
                ):
                    errors.append(f"costs.{symbol}.{name} is material but missing")
                continue
            try:
                number = _finite_number(value, f"costs.{symbol}.{name}")
                if number < 0:
                    errors.append(f"costs.{symbol}.{name} cannot be negative")
            except SettingsError as exc:
                errors.append(str(exc))
        if not str(raw.get("currency", "")).strip():
            errors.append(f"costs.{symbol}.currency is required")
    return errors


def validate_strategies(strategies: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for name, raw in strategies.items():
        if not isinstance(raw, dict):
            errors.append(f"strategies.{name} must be an object")
            continue
        params = raw.get("params", [])
        if not isinstance(params, list):
            errors.append(f"strategies.{name}.params must be a list")
            continue
        for item in params:
            if not isinstance(item, dict):
                errors.append(f"strategies.{name}.params contains a non-object")
                continue
            try:
                low = _finite_number(item.get("low"), f"{name}.{item.get('name')}.low")
                high = _finite_number(item.get("high"), f"{name}.{item.get('name')}.high")
                default = _finite_number(item.get("default"), f"{name}.{item.get('name')}.default")
                step = _finite_number(item.get("step"), f"{name}.{item.get('name')}.step")
                if not low <= default <= high:
                    errors.append(f"{name}.{item.get('name')}: default must be within range")
                if step <= 0:
                    errors.append(f"{name}.{item.get('name')}: step must be positive")
            except SettingsError as exc:
                errors.append(str(exc))
    return errors


def _backup(path: Path) -> None:
    if not path.exists():
        return
    backup_dir = path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    shutil.copy2(path, backup_dir / f"{path.stem}-{stamp}{path.suffix}")


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _backup(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def save_config(
    *,
    settings: Mapping[str, Any],
    costs: Mapping[str, Any],
    strategies: Mapping[str, Any],
    root: Path = PROJECT_ROOT,
) -> None:
    errors = [
        *validate_settings(settings),
        *validate_costs(costs),
        *validate_strategies(strategies),
    ]
    if errors:
        raise SettingsError("\n".join(errors))
    write_json(Path(root) / "config" / "settings.json", settings)
    write_json(Path(root) / "config" / "costs.json", costs)
    write_json(Path(root) / "config" / "strategies.json", strategies)
