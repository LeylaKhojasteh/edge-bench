"""PyBroker-native strategy definitions and hyperparameter wiring."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from pybroker import ExecContext, Hyperparam, Indicator, hyperparam, indicator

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


_BUILDERS: dict[str, Callable[..., StrategySpec]] = {
    "ema_cross": _build_ema_cross,
    "ema_cross_ls": _build_ema_cross_ls,
    "rsi_reversion": _build_rsi_reversion,
}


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
    if name not in _BUILDERS:
        raise StrategyError(f"No PyBroker builder registered for {name!r}")
    if quantity_step <= 0:
        raise StrategyError("quantity_step must be positive")
    return _BUILDERS[name](
        name,
        strategies_config[name],
        sizing=sizing,
        step=quantity_step,
        precision=quantity_precision,
    )
