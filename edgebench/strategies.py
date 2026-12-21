"""PyBroker-native strategy definitions and hyperparameter wiring."""

from __future__ import annotations

import ast
import importlib.util
import re
import sys
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pybroker import ExecContext, Hyperparam, Indicator, hyperparam, indicator

from edgebench.config import PROJECT_ROOT, load_strategies
from edgebench.sizing import SizingConfig


class StrategyError(RuntimeError):
    """Raised when a strategy configuration is invalid."""


@dataclass
class StrategySpec:
    name: str
    display_name: str
    hyperparams: list[Hyperparam] = field(default_factory=list)
    indicators: list[Indicator] = field(default_factory=list)
    execute: Callable[..., None] | None = None
    score: Callable[..., None] | None = None
    defaults: dict[str, Any] = field(default_factory=dict)
    user_to_internal: dict[str, str] = field(default_factory=dict)
    warmup: int = 20

    def internal_params(self, params: Mapping[str, Any] | None) -> dict[str, Any]:
        resolved = dict(self.defaults)
        if not params:
            return resolved
        for name, value in params.items():
            internal = self.user_to_internal.get(name)
            if internal is None:
                raise StrategyError(
                    f"Unknown parameter {name!r} for {self.name}; "
                    f"allowed: {sorted(self.user_to_internal)}"
                )
            resolved[internal] = value
        return resolved

    def public_params(self, params: Mapping[str, Any]) -> dict[str, Any]:
        reverse = {internal: user for user, internal in self.user_to_internal.items()}
        return {reverse.get(name, name): value for name, value in params.items()}


@dataclass(frozen=True)
class PluginDefinition:
    metadata: dict[str, Any]
    builder: Callable[..., StrategySpec]


PLUGIN_REGISTRY: dict[str, PluginDefinition] = {}
PLUGIN_ERRORS: list[str] = []
_DISCOVERED_ROOTS: set[Path] = set()
_PLUGIN_FINGERPRINTS: dict[Path, tuple[tuple[str, int, int], ...]] = {}
_PLUGIN_NAMES_BY_ROOT: dict[Path, set[str]] = {}
_ALLOWED_IMPORT_ROOTS = {
    "pybroker",
    "edgebench",
    "numpy",
    "pandas",
    "math",
    "statistics",
    "typing",
    "dataclasses",
    "__future__",
}
_BLOCKED_CALLS = {"exec", "eval", "compile", "open", "__import__"}

STRATEGY_TEMPLATE = '''"""PyBroker strategy template.

Save this file, replace the strategy logic, and import it from the UI.
Only use data available up to the current bar.

Risk exits can be set on the bar that opens a position:
- stop_loss_pct / stop_profit_pct: percent from entry price.
- stop_loss_price / stop_profit_price: fixed price levels, independent of entry.
- stop_profit_r: profit target as an R multiple of actual stop-loss risk.
  Requires a stop loss.
Choose one loss method and one profit method; never mix two methods on the
same side. Absolute/R levels are checked on OHLC and must be on the correct
side of both the entry reference price and the slipped fill; otherwise the
new-entry component is rejected and a warning states the reason. Do not
combine absolute/R stops with stop_loss_limit, stop_loss_exit_price,
stop_profit_limit, or stop_profit_exit_price.
"""

import numpy as np
import pandas as pd
from pybroker import ExecContext, hyperparam, indicator

from edgebench.strategies import StrategySpec, register_strategy


STRATEGY = {
    "name": "my_strategy",
    "display_name": "My Strategy",
    "description": "Describe the entry and exit rules.",
    "params": [
        {
            "name": "period",
            "default": 20,
            "low": 10,
            "high": 100,
            "step": 1,
        }
    ],
    "warmup": 25,
}


def _rolling_high(data, period):
    window = int(period)
    return pd.Series(data.high).rolling(window).max().to_numpy()


def _rolling_low(data, period):
    window = int(period)
    return pd.Series(data.low).rolling(window).min().to_numpy()


@register_strategy(STRATEGY)
def build(name, spec, *, sizing, step, precision):
    period = hyperparam(
        "period",
        default=20,
        low=10,
        high=100,
        step=1,
    )
    high_ind = indicator("my_strategy_high", _rolling_high, period=period)
    low_ind = indicator("my_strategy_low", _rolling_low, period=period)

    def execute(ctx: ExecContext) -> None:
        highs = ctx.indicator("my_strategy_high")
        lows = ctx.indicator("my_strategy_low")
        if len(highs) < 2 or np.isnan(highs[-1]) or np.isnan(lows[-1]):
            return
        price = float(np.asarray(ctx.close).reshape(-1)[-1])
        position = ctx.long_pos()
        if position is None and price > highs[-2]:
            shares = sizing.shares(ctx, step=step, precision=precision)
            if shares > 0:
                ctx.buy_shares = shares
                # Fixed-price examples (optional):
                # ctx.stop_loss_price = float(lows[-2])
                # ctx.stop_profit_price = price * 1.02
                # ctx.stop_profit_r = 2.0  # requires a stop loss
        elif position is not None and price < lows[-2]:
            ctx.sell_all_shares()

    return StrategySpec(
        name="my_strategy",
        display_name="My Strategy",
        hyperparams=[period],
        indicators=[high_ind, low_ind],
        execute=execute,
        defaults={"period": 20.0},
        user_to_internal={"period": "period"},
        warmup=25,
    )
'''


def register_strategy(metadata: Mapping[str, Any]):
    """Register a PyBroker strategy from a plugin module."""

    def decorator(builder: Callable[..., StrategySpec]) -> Callable[..., StrategySpec]:
        name = str(metadata.get("name", "")).strip()
        if not name:
            raise StrategyError("Strategy metadata must include a name")
        PLUGIN_REGISTRY[name] = PluginDefinition(dict(metadata), builder)
        return builder

    return decorator


def _ema(data: Any, period: int) -> np.ndarray:
    close = pd.Series(data.close, dtype="float64")
    return close.ewm(span=period, adjust=False, min_periods=period).mean().to_numpy()


def _rsi(data: Any, period: int) -> np.ndarray:
    close = pd.Series(data.close, dtype="float64")
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    average_gain = gain.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    average_loss = loss.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    relative_strength = average_gain / average_loss
    values = 100.0 - (100.0 / (1.0 + relative_strength))
    values = values.mask((average_loss == 0) & (average_gain > 0), 100.0)
    values = values.mask((average_loss == 0) & (average_gain == 0), 50.0)
    return values.replace([np.inf, -np.inf], np.nan).to_numpy()


def _target_shares(
    ctx: ExecContext,
    sizing: SizingConfig,
    step: float,
    precision: int,
) -> float:
    return sizing.shares(ctx, step=step, precision=precision)


def _build_ema_cross(
    name: str,
    spec: Mapping[str, Any],
    *,
    sizing: SizingConfig,
    step: float,
    precision: int,
) -> StrategySpec:
    params = {item["name"]: item for item in spec["params"]}
    if set(params) != {"fast", "slow"}:
        raise StrategyError("ema_cross must define fast and slow parameters")

    fast_hp = hyperparam(
        f"{name}_fast",
        default=float(params["fast"]["default"]),
        low=float(params["fast"]["low"]),
        high=float(params["fast"]["high"]),
        step=float(params["fast"]["step"]),
    )
    slow_hp = hyperparam(
        f"{name}_slow",
        default=float(params["slow"]["default"]),
        low=float(params["slow"]["low"]),
        high=float(params["slow"]["high"]),
        step=float(params["slow"]["step"]),
    )
    fast_ind = indicator(f"{name}_ema_fast", _ema, period=fast_hp)
    slow_ind = indicator(f"{name}_ema_slow", _ema, period=slow_hp)

    def execute(ctx: ExecContext) -> None:
        fast = ctx.indicator(f"{name}_ema_fast")
        slow = ctx.indicator(f"{name}_ema_slow")
        if len(fast) < 2 or np.isnan(fast[-1]) or np.isnan(slow[-1]):
            return
        cross_up = fast[-2] <= slow[-2] and fast[-1] > slow[-1]
        cross_down = fast[-2] >= slow[-2] and fast[-1] < slow[-1]
        position = ctx.long_pos()
        if position is None and cross_up:
            shares = _target_shares(ctx, sizing, step, precision)
            if shares > 0:
                ctx.buy_shares = shares
        elif position is not None and cross_down:
            ctx.sell_all_shares()

    def score(ctx: ExecContext) -> None:
        fast = ctx.indicator(f"{name}_ema_fast")
        slow = ctx.indicator(f"{name}_ema_slow")
        if len(fast) < 1 or np.isnan(fast[-1]) or np.isnan(slow[-1]):
            return
        ctx.long_score = float(fast[-1] - slow[-1])

    return StrategySpec(
        name=name,
        display_name=str(spec.get("display_name", name)),
        hyperparams=[fast_hp, slow_hp],
        indicators=[fast_ind, slow_ind],
        execute=execute,
        score=score,
        defaults={
            f"{name}_fast": float(params["fast"]["default"]),
            f"{name}_slow": float(params["slow"]["default"]),
        },
        user_to_internal={"fast": f"{name}_fast", "slow": f"{name}_slow"},
        warmup=max(20, int(params["slow"]["default"]) + 5),
    )


def _build_rsi_reversion(
    name: str,
    spec: Mapping[str, Any],
    *,
    sizing: SizingConfig,
    step: float,
    precision: int,
) -> StrategySpec:
    params = {item["name"]: item for item in spec["params"]}
    if set(params) != {"entry", "exit"}:
        raise StrategyError("rsi_reversion must define entry and exit parameters")
    period = int(spec.get("fixed", {}).get("period", 14))
    if period < 2:
        raise StrategyError("RSI period must be at least 2")

    entry_hp = hyperparam(
        f"{name}_entry",
        default=float(params["entry"]["default"]),
        low=float(params["entry"]["low"]),
        high=float(params["entry"]["high"]),
        step=float(params["entry"]["step"]),
    )
    exit_hp = hyperparam(
        f"{name}_exit",
        default=float(params["exit"]["default"]),
        low=float(params["exit"]["low"]),
        high=float(params["exit"]["high"]),
        step=float(params["exit"]["step"]),
    )
    rsi_ind = indicator(f"{name}_rsi", _rsi, period=period)

    def execute(ctx: ExecContext) -> None:
        values = ctx.indicator(f"{name}_rsi")
        if len(values) < 1 or np.isnan(values[-1]):
            return
        entry_level = float(ctx.hyperparam(f"{name}_entry"))
        exit_level = float(ctx.hyperparam(f"{name}_exit"))
        if not (0.0 < entry_level < exit_level < 100.0):
            return
        position = ctx.long_pos()
        if position is None and values[-1] < entry_level:
            shares = _target_shares(ctx, sizing, step, precision)
            if shares > 0:
                ctx.buy_shares = shares
        elif position is not None and values[-1] > exit_level:
            ctx.sell_all_shares()

    def score(ctx: ExecContext) -> None:
        values = ctx.indicator(f"{name}_rsi")
        if len(values) < 1 or np.isnan(values[-1]):
            return
        ctx.long_score = float(100.0 - values[-1])

    return StrategySpec(
        name=name,
        display_name=str(spec.get("display_name", name)),
        hyperparams=[entry_hp, exit_hp],
        indicators=[rsi_ind],
        execute=execute,
        score=score,
        defaults={
            f"{name}_entry": float(params["entry"]["default"]),
            f"{name}_exit": float(params["exit"]["default"]),
        },
        user_to_internal={"entry": f"{name}_entry", "exit": f"{name}_exit"},
        warmup=max(20, period + 5),
    )


def _build_ema_cross_ls(
    name: str,
    spec: Mapping[str, Any],
    *,
    sizing: SizingConfig,
    step: float,
    precision: int,
) -> StrategySpec:
    params = {item["name"]: item for item in spec["params"]}
    if set(params) != {"fast", "slow"}:
        raise StrategyError("ema_cross_ls must define fast and slow parameters")

    fast_hp = hyperparam(
        f"{name}_fast",
        default=float(params["fast"]["default"]),
        low=float(params["fast"]["low"]),
        high=float(params["fast"]["high"]),
        step=float(params["fast"]["step"]),
    )
    slow_hp = hyperparam(
        f"{name}_slow",
        default=float(params["slow"]["default"]),
        low=float(params["slow"]["low"]),
        high=float(params["slow"]["high"]),
        step=float(params["slow"]["step"]),
    )
    fast_ind = indicator(f"{name}_ema_fast", _ema, period=fast_hp)
    slow_ind = indicator(f"{name}_ema_slow", _ema, period=slow_hp)

    def execute(ctx: ExecContext) -> None:
        fast = ctx.indicator(f"{name}_ema_fast")
        slow = ctx.indicator(f"{name}_ema_slow")
        if len(fast) < 2 or np.isnan(fast[-1]) or np.isnan(slow[-1]):
            return
        cross_up = fast[-2] <= slow[-2] and fast[-1] > slow[-1]
        cross_down = fast[-2] >= slow[-2] and fast[-1] < slow[-1]
        long_position = ctx.long_pos()
        short_position = ctx.short_pos()
        if cross_up:
            if short_position is not None:
                ctx.cover_all_shares()
            elif long_position is None:
                shares = _target_shares(ctx, sizing, step, precision)
                if shares > 0:
                    ctx.buy_shares = shares
        elif cross_down:
            if long_position is not None:
                ctx.sell_all_shares()
            elif short_position is None:
                shares = _target_shares(ctx, sizing, step, precision)
                if shares > 0:
                    ctx.sell_shares = shares

    def score(ctx: ExecContext) -> None:
        fast = ctx.indicator(f"{name}_ema_fast")
        slow = ctx.indicator(f"{name}_ema_slow")
        if len(fast) < 1 or np.isnan(fast[-1]) or np.isnan(slow[-1]):
            return
        spread = float(fast[-1] - slow[-1])
        ctx.long_score = spread
        ctx.short_score = -spread

    return StrategySpec(
        name=name,
        display_name=str(spec.get("display_name", name)),
        hyperparams=[fast_hp, slow_hp],
        indicators=[fast_ind, slow_ind],
        execute=execute,
        score=score,
        defaults={
            f"{name}_fast": float(params["fast"]["default"]),
            f"{name}_slow": float(params["slow"]["default"]),
        },
        user_to_internal={"fast": f"{name}_fast", "slow": f"{name}_slow"},
        warmup=max(20, int(params["slow"]["default"]) + 5),
    )


_BUILDERS: dict[str, Callable[..., StrategySpec]] = {}


def build_strategy(
    name: str,
    strategies_config: Mapping[str, Any],
    *,
    sizing: SizingConfig,
    quantity_step: float,
    quantity_precision: int,
) -> StrategySpec:
    if name not in strategies_config:
        raise StrategyError(f"Unknown strategy: {name!r}")
    definition = PLUGIN_REGISTRY.get(name)
    builder = definition.builder if definition is not None else _BUILDERS.get(name)
    if builder is None:
        raise StrategyError(f"No PyBroker builder registered for {name!r}")
    if quantity_step <= 0:
        raise StrategyError("quantity_step must be positive")
    return builder(
        name,
        strategies_config[name],
        sizing=sizing,
        step=quantity_step,
        precision=quantity_precision,
    )


def _validate_plugin_source(source: str) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise StrategyError(f"Python syntax error: {exc.msg} (line {exc.lineno})") from exc
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root not in _ALLOWED_IMPORT_ROOTS:
                    raise StrategyError(f"Import not allowed: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".", 1)[0]
            if root not in _ALLOWED_IMPORT_ROOTS:
                raise StrategyError(f"Import not allowed: {node.module or 'relative import'}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in _BLOCKED_CALLS:
                raise StrategyError(f"Call not allowed: {node.func.id}")


def _validate_metadata(metadata: Any) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        raise StrategyError("STRATEGY metadata must be a dict")
    name = str(metadata.get("name", "")).strip()
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", name):
        raise StrategyError("STRATEGY name must be lowercase letters, digits, and underscores")
    if not str(metadata.get("display_name", "")).strip():
        raise StrategyError("STRATEGY display_name is required")
    params = metadata.get("params", [])
    if not isinstance(params, list) or len(params) > 2:
        raise StrategyError("STRATEGY params must be a list with at most 2 items")
    for item in params:
        if not isinstance(item, dict):
            raise StrategyError("Each parameter must be a dict")
        for key in ("name", "default", "low", "high", "step"):
            if key not in item:
                raise StrategyError(f"Parameter is missing {key!r}")
        if not str(item["name"]).strip():
            raise StrategyError("Parameter name cannot be empty")
        if not (float(item["low"]) <= float(item["default"]) <= float(item["high"])):
            raise StrategyError(f"Parameter {item['name']} default is outside its range")
        if float(item["step"]) <= 0:
            raise StrategyError(f"Parameter {item['name']} step must be positive")
    warmup = metadata.get("warmup", 20)
    if not isinstance(warmup, int) or warmup < 1:
        raise StrategyError("STRATEGY warmup must be a positive integer")
    return metadata


def _validate_plugin_builder(metadata: dict[str, Any], builder: Callable[..., Any]) -> None:
    if not callable(builder):
        raise StrategyError("Plugin must define a callable build()")
    spec = builder(
        metadata["name"],
        metadata,
        sizing=SizingConfig(mode="amount", amount=0.01),
        step=0.01,
        precision=2,
    )
    if not isinstance(spec, StrategySpec):
        raise StrategyError("build() must return StrategySpec")
    if spec.execute is None:
        raise StrategyError("StrategySpec.execute is missing")
    if not spec.indicators:
        raise StrategyError("StrategySpec has no indicators")


def _load_plugin_file(path: Path) -> dict[str, Any]:
    source = path.read_text(encoding="utf-8")
    _validate_plugin_source(source)
    module_name = f"edgebench_plugin_{path.stem}_{uuid.uuid4().hex[:8]}"
    module_spec = importlib.util.spec_from_file_location(module_name, path)
    if module_spec is None or module_spec.loader is None:
        raise StrategyError(f"Could not load plugin {path.name}")
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_name] = module
    try:
        module_spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    metadata = getattr(module, "STRATEGY", None)
    builder = getattr(module, "build", None)
    if metadata is None:
        raise StrategyError("Plugin must define STRATEGY")
    raw_name = str(metadata.get("name", "")) if isinstance(metadata, dict) else ""
    try:
        metadata = _validate_metadata(metadata)
        _validate_plugin_builder(metadata, builder)
        if metadata["name"] not in PLUGIN_REGISTRY:
            register_strategy(metadata)(builder)
    except Exception:
        PLUGIN_REGISTRY.pop(raw_name, None)
        raise
    return metadata


def _plugin_files(plugin_dir: Path) -> list[Path]:
    if not plugin_dir.exists():
        return []
    return [
        path for path in sorted(plugin_dir.glob("*.py")) if not path.name.startswith(("_", "."))
    ]


def _plugin_fingerprint(files: list[Path]) -> tuple[tuple[str, int, int], ...]:
    rows = []
    for path in files:
        try:
            stat = path.stat()
        except OSError:
            continue
        rows.append((path.name, int(stat.st_mtime_ns), int(stat.st_size)))
    return tuple(rows)


def discover_plugins(root: Path = PROJECT_ROOT, *, force: bool = False) -> None:
    root = Path(root).resolve()
    plugin_dir = root / "strategies"
    files = _plugin_files(plugin_dir)
    fingerprint = _plugin_fingerprint(files)
    if not force and root in _DISCOVERED_ROOTS and _PLUGIN_FINGERPRINTS.get(root) == fingerprint:
        return
    for name in _PLUGIN_NAMES_BY_ROOT.get(root, set()):
        PLUGIN_REGISTRY.pop(name, None)
    _PLUGIN_NAMES_BY_ROOT[root] = set()
    PLUGIN_ERRORS.clear()
    _DISCOVERED_ROOTS.add(root)
    _PLUGIN_FINGERPRINTS[root] = fingerprint
    for path in files:
        try:
            metadata = _load_plugin_file(path)
        except Exception as exc:  # noqa: BLE001 - show plugin errors in UI
            PLUGIN_ERRORS.append(f"{path.name}: {type(exc).__name__}: {exc}")
        else:
            _PLUGIN_NAMES_BY_ROOT[root].add(str(metadata["name"]))


def reload_plugins(root: Path = PROJECT_ROOT) -> None:
    resolved = Path(root).resolve()
    PLUGIN_REGISTRY.clear()
    PLUGIN_ERRORS.clear()
    _DISCOVERED_ROOTS.discard(resolved)
    _PLUGIN_FINGERPRINTS.pop(resolved, None)
    _PLUGIN_NAMES_BY_ROOT.pop(resolved, None)
    discover_plugins(root, force=True)


def load_strategy_catalog(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    config = load_strategies(root)
    discover_plugins(root)
    for name, definition in PLUGIN_REGISTRY.items():
        config[name] = definition.metadata
    return config


def import_plugin_source(
    source: str,
    *,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    _validate_plugin_source(source)
    plugin_dir = Path(root) / "strategies"
    plugin_dir.mkdir(parents=True, exist_ok=True)
    temporary = plugin_dir / f".upload_{uuid.uuid4().hex}.py"
    temporary.write_text(source, encoding="utf-8")
    name = ""
    try:
        metadata = _load_plugin_file(temporary)
        name = str(metadata["name"])
        if name in load_strategies(root):
            raise StrategyError(f"Strategy {name!r} already exists")
        final_path = plugin_dir / f"{name}.py"
        if final_path.exists():
            raise StrategyError(f"Plugin file already exists: {final_path.name}")
        temporary.replace(final_path)
        reload_plugins(root)
        return metadata
    except Exception:
        temporary.unlink(missing_ok=True)
        if name:
            PLUGIN_REGISTRY.pop(name, None)
        raise
