"""Thin PyBroker execution layer.

All execution, fills, portfolio accounting, walkforward splits, and Optuna
searches go through PyBroker. This module only adapts project configuration and
returns PyBroker result objects.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import pybroker
from pybroker import (
    ExecContext,
    FeeMode,
    FixedSlippageModel,
    OptimizeResult,
    PositionMode,
    Strategy,
    StrategyConfig,
    TestResult,
)
from pybroker.scope import StaticScope

from edgebench.config import pybroker_timeframe
from edgebench.costs import CostModel
from edgebench.strategies import StrategySpec


class EngineError(RuntimeError):
    """Raised when a PyBroker run cannot be configured."""


@dataclass
class OptimizationOutcome:
    best_params: dict[str, Any]
    best_score: float
    result: OptimizeResult
    internal_params: dict[str, Any]


def configure_output(*, quiet: bool = True) -> None:
    if quiet:
        pybroker.disable_logging()
        pybroker.disable_progress_bar()
    else:
        pybroker.enable_logging()
        pybroker.enable_progress_bar()


def reset_caches() -> None:
    # Disabling is safe even when caches were never enabled; clearing is not.
    pybroker.disable_caches()


def reset_registry() -> None:
    """Drop process-global strategy registrations before building a new one.

    PyBroker exposes clear_params() but its hyperparam and indicator registries
    are process-global. Runs are sequential in this bench, so clearing them here
    prevents one strategy's search space from leaking into the next.
    """
    reset_caches()
    pybroker.clear_params()
    scope = StaticScope.instance()
    scope._hyperparams.clear()  # noqa: SLF001
    scope._indicators.clear()  # noqa: SLF001


def make_config(settings: Mapping[str, Any], costs: CostModel) -> StrategyConfig:
    sizing = settings["sizing"]
    if float(sizing["initial_cash"]) < float(sizing["notional"]):
        raise EngineError("initial_cash must be at least one position notional")
    return StrategyConfig(
        initial_cash=float(sizing["initial_cash"]),
        fee_mode=FeeMode.ORDER_PERCENT,
        fee_amount=costs.fee_percent,
        enable_fractional_shares=True,
        round_fill_price=True,
        position_mode=PositionMode.LONG_ONLY,
        exit_on_last_bar=True,
        bootstrap_samples=int(settings.get("bootstrap_samples", 1000)),
        bars_per_year=None,
    )


def run_backtest(
    bars: pd.DataFrame,
    spec: StrategySpec,
    *,
    symbol: str,
    timeframe: str,
    settings: Mapping[str, Any],
    costs: CostModel,
    params: Mapping[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    trade_start: Any = None,
    trade_end: Any = None,
    calc_bootstrap: bool = True,
) -> TestResult:
    config = make_config(settings, costs)
    strategy = Strategy(bars, start or bars["date"].iloc[0], end or bars["date"].iloc[-1], config)
    strategy.set_max_long_positions(1)
    strategy.set_slippage_model(FixedSlippageModel(bps=costs.price_impact_bps_per_side))

    def gated(ctx: ExecContext) -> None:
        current = np.asarray(ctx.date).reshape(-1)[-1]
        if trade_start is not None and current < pd.Timestamp(trade_start).to_datetime64():
            return
        if trade_end is not None and current >= pd.Timestamp(trade_end).to_datetime64():
            return
        spec.execute(ctx)  # type: ignore[misc]

    strategy.add_execution(
        gated,
        symbol,
        indicators=spec.indicators,
        hyperparams=spec.hyperparams,
    )
    internal = spec.internal_params(params)
    return strategy.backtest(
        timeframe=pybroker_timeframe(timeframe),
        calc_bootstrap=calc_bootstrap,
        warmup=spec.warmup,
        params=internal,
    )


def run_walkforward(
    bars: pd.DataFrame,
    spec: StrategySpec,
    *,
    symbol: str,
    timeframe: str,
    settings: Mapping[str, Any],
    costs: CostModel,
    params: Mapping[str, Any] | None = None,
    windows: int | None = None,
    train_fraction: float | None = None,
    calc_bootstrap: bool = True,
) -> TestResult:
    config = make_config(settings, costs)
    strategy = Strategy(bars, bars["date"].iloc[0], bars["date"].iloc[-1], config)
    strategy.set_max_long_positions(1)
    strategy.set_slippage_model(FixedSlippageModel(bps=costs.price_impact_bps_per_side))
    strategy.add_execution(
        spec.execute,  # type: ignore[arg-type]
        symbol,
        indicators=spec.indicators,
        hyperparams=spec.hyperparams,
    )
    internal = spec.internal_params(params)
    return strategy.walkforward(
        windows=int(windows or settings["walkforward"]["windows"]),
        train_size=float(
            train_fraction
            if train_fraction is not None
            else settings["walkforward"]["train_fraction"]
        ),
        timeframe=pybroker_timeframe(timeframe),
        calc_bootstrap=calc_bootstrap,
        warmup=spec.warmup,
        params=internal,
    )


def _score_fn(min_train_trades: int):
    def score(result: TestResult) -> float:
        metrics = result.metrics
        if metrics.trade_count < min_train_trades:
            return -1e9
        drawdown = max(abs(float(metrics.max_drawdown_pct)), 0.1)
        return float(metrics.total_return_pct) / drawdown

    return score


def run_optimize(
    bars: pd.DataFrame,
    spec: StrategySpec,
    *,
    symbol: str,
    timeframe: str,
    settings: Mapping[str, Any],
    costs: CostModel,
    trials: int | None = None,
    sampler: str | None = None,
    train_fraction: float | None = None,
) -> OptimizationOutcome:
    config = make_config(settings, costs)
    strategy = Strategy(bars, bars["date"].iloc[0], bars["date"].iloc[-1], config)
    strategy.set_max_long_positions(1)
    strategy.set_slippage_model(FixedSlippageModel(bps=costs.price_impact_bps_per_side))
    strategy.add_execution(
        spec.execute,  # type: ignore[arg-type]
        symbol,
        indicators=spec.indicators,
        hyperparams=spec.hyperparams,
    )
    optimize_settings = settings["optimize"]
    result = strategy.optimize(
        _score_fn(int(optimize_settings["min_train_trades"])),
        sampler=str(sampler or optimize_settings["sampler"]),
        n_trials=int(trials or optimize_settings["trials"]),
        direction="maximize",
        seed=int(optimize_settings.get("seed", 42)),
        windows=1,
        train_size=float(
            train_fraction
            if train_fraction is not None
            else settings["validation"]["training_fraction"]
        ),
        timeframe=pybroker_timeframe(timeframe),
        calc_bootstrap=True,
        warmup=spec.warmup,
    )
    return OptimizationOutcome(
        best_params=spec.public_params(result.best_params),
        best_score=float(result.best_score),
        result=result,
        internal_params=dict(result.best_params),
    )
