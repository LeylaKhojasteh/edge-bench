"""Thin PyBroker execution layer.

Execution, fills, portfolio accounting, walkforward splits, stops, rotation,
and Optuna searches are all delegated to PyBroker. This module adapts project
configuration and returns PyBroker result objects.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from importlib import metadata
from typing import Any

import numpy as np
import pandas as pd
import pybroker
from pybroker import (
    ExecContext,
    OptimizeResult,
    PositionMode,
    PriceType,
    Strategy,
    StrategyConfig,
    TestResult,
)
from pybroker.scope import StaticScope
from pybroker.slippage import SlippageContext, SlippageModel

from edgebench.config import pybroker_timeframe
from edgebench.costs import CostModel
from edgebench.labels import bars_per_year
from edgebench.strategies import StrategySpec


class EngineError(RuntimeError):
    """Raised when a PyBroker run cannot be configured."""


EXPECTED_PYBROKER_VERSION = "2.0.3+edgebench.1"
EXPECTED_PYBROKER_PATCH = "absolute-stops-event-order-1"


@dataclass
class OptimizationOutcome:
    best_params: dict[str, Any]
    best_score: float
    result: OptimizeResult
    internal_params: dict[str, Any]


def pybroker_runtime_info() -> dict[str, Any]:
    """Returns the actual installed engine build and stop execution policy."""
    try:
        installed_version = metadata.version("lib-pybroker")
    except metadata.PackageNotFoundError:
        installed_version = None
    return {
        "name": "lib-pybroker",
        "version": getattr(pybroker, "__version__", None),
        "installed_version": installed_version,
        "patch": getattr(pybroker, "EDGEBENCH_PATCH", None),
        "stop_execution_policy": getattr(pybroker, "STOP_EXECUTION_POLICY", None),
    }


def validate_pybroker_runtime() -> dict[str, Any]:
    """Fails clearly when the installed PyBroker is not the pinned build."""
    info = pybroker_runtime_info()
    problems: list[str] = []
    if info["version"] != EXPECTED_PYBROKER_VERSION:
        problems.append(
            f"pybroker.__version__ is {info['version']!r}, expected {EXPECTED_PYBROKER_VERSION!r}"
        )
    if info["installed_version"] != EXPECTED_PYBROKER_VERSION:
        problems.append(
            "installed lib-pybroker metadata version is "
            f"{info['installed_version']!r}, expected {EXPECTED_PYBROKER_VERSION!r}"
        )
    if info["patch"] != EXPECTED_PYBROKER_PATCH:
        problems.append(
            f"engine patch identifier is {info['patch']!r}, expected {EXPECTED_PYBROKER_PATCH!r}"
        )
    if not _pybroker_supports_absolute_stops():
        problems.append("installed PyBroker lacks absolute price stop support")
    if not isinstance(info["stop_execution_policy"], Mapping):
        problems.append("engine stop execution policy metadata is missing")
    if problems:
        raise EngineError(
            "Incompatible PyBroker engine: "
            + "; ".join(problems)
            + ". Install the pinned build from ./vendor/pybroker-2.0.3 "
            "(for example: pip install --no-deps --force-reinstall "
            "./vendor/pybroker-2.0.3)."
        )
    return info


def configure_output(*, quiet: bool = True) -> None:
    validate_pybroker_runtime()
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


class SymbolSlippageModel(SlippageModel):
    """Apply each symbol's configured spread/slippage to every fill."""

    def __init__(self, costs: Mapping[str, CostModel]) -> None:
        self._costs = costs

    def apply_slippage(self, ctx: SlippageContext) -> tuple[Decimal, Decimal]:
        model = self._costs[ctx.symbol]
        bps = Decimal(str(model.price_impact_bps_per_side)) / Decimal("10000")
        multiplier = Decimal("1") + bps if ctx.side == "buy" else Decimal("1") - bps
        return ctx.shares, ctx.fill_price * multiplier


def _fee_fn(costs: Mapping[str, CostModel]):
    def fee(info: Any) -> Decimal:
        model = costs[info.symbol]
        return info.shares * info.fill_price * Decimal(str(model.commission_fraction))

    return fee


def _apply_execution(strategy: Strategy, settings: Mapping[str, Any]) -> None:
    execution = settings.get("execution", {})
    max_long = execution.get("max_long_positions")
    max_short = execution.get("max_short_positions")
    if max_long is not None:
        strategy.set_max_long_positions(int(max_long))
    if max_short is not None:
        strategy.set_max_short_positions(int(max_short))
    if bool(execution.get("rotation", False)):
        if max_long is None and max_short is None:
            raise EngineError(
                "Rotation requires max_long_positions or max_short_positions to be set."
            )
        strategy.enable_rotation(worst_rank_held=int(execution.get("worst_rank_held", 1)))


def make_config(
    settings: Mapping[str, Any],
    costs: Mapping[str, CostModel],
    timeframe: str | None = None,
    symbols: list[str] | tuple[str, ...] | None = None,
) -> StrategyConfig:
    validate_pybroker_runtime()
    sizing = settings["sizing"]
    if float(sizing["initial_cash"]) <= 0:
        raise EngineError("initial_cash must be positive")
    execution = settings.get("execution", {})
    mode_name = str(execution.get("position_mode", "default"))
    try:
        position_mode = PositionMode(mode_name)
    except ValueError as exc:
        raise EngineError(f"Unknown position_mode: {mode_name!r}") from exc
    capture = execution.get("capture", {})
    return StrategyConfig(
        initial_cash=float(sizing["initial_cash"]),
        fee_mode=_fee_fn(costs),
        fee_amount=0.0,
        enable_fractional_shares=True,
        round_fill_price=bool(execution.get("round_fill_price", False)),
        round_test_result=bool(execution.get("round_test_result", False)),
        position_mode=position_mode,
        exit_on_last_bar=True,
        exit_sell_fill_price=PriceType.OPEN,
        exit_cover_fill_price=PriceType.OPEN,
        leverage=float(execution.get("leverage", 1.0)),
        interest_rate=float(execution.get("interest_rate", 0.0)),
        return_signals=bool(capture.get("signals", False)),
        return_stops=bool(capture.get("stops", False)),
        record_portfolio_bars=bool(capture.get("portfolio_bars", False)),
        record_position_bars=bool(capture.get("position_bars", False)),
        bootstrap_samples=int(settings.get("bootstrap_samples", 1000)),
        bars_per_year=bars_per_year(timeframe, symbols),
    )


def _close_price(ctx: ExecContext) -> float:
    return float(np.asarray(ctx.close).reshape(-1)[-1])


def _set_limit_order(
    ctx: ExecContext,
    side: str,
    *,
    is_exit: bool,
    orders: Mapping[str, Any],
) -> None:
    order_type = str(orders.get("exit_type" if is_exit else "entry_type", "market"))
    if order_type != "limit":
        return
    offset = float(orders.get("limit_offset_bps", 0.0)) / 10_000.0
    price = _close_price(ctx)
    timeout = orders.get("timeout_bars")
    if side == "buy":
        if ctx.buy_limit_price is None:
            ctx.buy_limit_price = price * (1.0 - offset)
        if timeout is not None and ctx.buy_timeout_bars is None:
            ctx.buy_timeout_bars = int(timeout)
    else:
        if ctx.sell_limit_price is None:
            ctx.sell_limit_price = price * (1.0 + offset)
        if timeout is not None and ctx.sell_timeout_bars is None:
            ctx.sell_timeout_bars = int(timeout)


def _pybroker_supports_absolute_stops() -> bool:
    try:
        from pybroker.portfolio import Stop

        return "price" in Stop._fields and "r_multiple" in Stop._fields
    except Exception:  # noqa: BLE001 - report unsupported PyBroker clearly
        return False


def _set_stops(ctx: ExecContext, risk: Mapping[str, Any]) -> None:
    stop_loss = risk.get("stop_loss_pct")
    take_profit = risk.get("take_profit_pct")
    trailing = risk.get("trailing_stop_pct")
    hold_bars = risk.get("hold_bars")
    stop_loss_price = getattr(ctx, "stop_loss_price", None)
    stop_profit_price = getattr(ctx, "stop_profit_price", None)
    stop_profit_r = getattr(ctx, "stop_profit_r", None)
    uses_absolute = (
        stop_loss_price is not None or stop_profit_price is not None or stop_profit_r is not None
    )
    if uses_absolute and not _pybroker_supports_absolute_stops():
        raise EngineError(
            "This strategy uses absolute price stops or R-based targets, which "
            "require the pinned PyBroker build from ./vendor/pybroker-2.0.3 "
            f"(lib-pybroker=={EXPECTED_PYBROKER_VERSION})."
        )
    if (
        stop_loss is not None
        and ctx.stop_loss_pct is None
        and ctx.stop_loss is None
        and stop_loss_price is None
    ):
        ctx.stop_loss_pct = float(stop_loss)
    if (
        take_profit is not None
        and ctx.stop_profit_pct is None
        and ctx.stop_profit is None
        and stop_profit_price is None
        and stop_profit_r is None
    ):
        ctx.stop_profit_pct = float(take_profit)
    if trailing is not None and ctx.stop_trailing_pct is None and ctx.stop_trailing is None:
        ctx.stop_trailing_pct = float(trailing)
    if hold_bars is not None and ctx.hold_bars is None:
        ctx.hold_bars = int(hold_bars)
    if not uses_absolute:
        if ctx.stop_loss_pct is not None and ctx.stop_loss_exit_price is None:
            ctx.stop_loss_exit_price = PriceType.OPEN
        if ctx.stop_profit_pct is not None and ctx.stop_profit_exit_price is None:
            ctx.stop_profit_exit_price = PriceType.OPEN
    if ctx.stop_trailing_pct is not None and ctx.stop_trailing_exit_price is None:
        ctx.stop_trailing_exit_price = PriceType.OPEN


def _make_execution(
    spec: StrategySpec,
    settings: Mapping[str, Any],
    *,
    trade_start: Any = None,
    trade_end: Any = None,
):
    execution = settings.get("execution", {})
    risk = execution.get("risk", {})
    orders = execution.get("orders", {})
    rotation = bool(execution.get("rotation", False))
    margin_call = execution.get("margin_call", {})
    call_level = float(margin_call.get("call_level_pct", 100.0))
    stop_out_level = float(margin_call.get("stop_out_level_pct", 50.0))

    leverage = max(float(execution.get("leverage", 1.0)), 1e-9)

    def _margin_level(ctx: ExecContext) -> float | None:
        notional = 0.0
        for position in ctx.positions():
            price = float(position.close)
            if price > 0.0:
                notional += abs(float(position.shares)) * price
        if notional <= 0.0:
            return None
        required_margin = notional / leverage
        if required_margin <= 0.0:
            return None
        return float(ctx.total_equity) / required_margin * 100.0

    def _margin_stop_out(ctx: ExecContext, level: float) -> bool:
        if level > stop_out_level:
            return False
        if ctx.long_pos() is not None:
            ctx.sell_all_shares()
        if ctx.short_pos() is not None:
            ctx.cover_all_shares()
        return True

    def execute(ctx: ExecContext) -> None:
        current = np.asarray(ctx.date).reshape(-1)[-1]
        if trade_start is not None and current < pd.Timestamp(trade_start).to_datetime64():
            return
        if trade_end is not None and current >= pd.Timestamp(trade_end).to_datetime64():
            return
        had_long = ctx.long_pos() is not None
        had_short = ctx.short_pos() is not None
        level = _margin_level(ctx)
        if level is not None and _margin_stop_out(ctx, level):
            pass
        elif level is not None and level <= call_level:
            # Margin-call level: no new entries, but let open positions exit.
            if ctx.long_pos() is None and ctx.short_pos() is None:
                return
            spec.execute(ctx)  # type: ignore[misc]
        else:
            spec.execute(ctx)  # type: ignore[misc]
        if rotation and spec.score is not None:
            spec.score(ctx)

        if ctx.buy_shares is not None:
            is_exit = had_short
            _set_limit_order(ctx, "buy", is_exit=is_exit, orders=orders)
            if not is_exit:
                _set_stops(ctx, risk)
            if ctx.buy_fill_price is None:
                ctx.buy_fill_price = PriceType.OPEN
        if ctx.sell_shares is not None:
            is_exit = had_long
            _set_limit_order(ctx, "sell", is_exit=is_exit, orders=orders)
            if not is_exit:
                _set_stops(ctx, risk)
            if ctx.sell_fill_price is None:
                ctx.sell_fill_price = PriceType.OPEN

    return execute


def _score_fn(
    min_train_trades: int,
    score_name: str = "return_drawdown",
    *,
    on_trial: Callable[[int, int], None] | None = None,
    total_trials: int = 0,
):
    trial_number = 0

    def score(result: TestResult) -> float:
        nonlocal trial_number
        trial_number += 1
        if on_trial is not None:
            on_trial(trial_number, total_trials)
        metrics = result.metrics
        if metrics.trade_count < min_train_trades:
            return -1e9
        if score_name == "profit_factor":
            return float(metrics.profit_factor)
        if score_name == "sharpe":
            return float(metrics.sharpe)
        if score_name == "sortino":
            return float(metrics.sortino)
        if score_name == "expectancy":
            return float(metrics.avg_pnl)
        if score_name == "total_return":
            return float(metrics.total_return_pct)
        drawdown = max(abs(float(metrics.max_drawdown_pct)), 0.1)
        return float(metrics.total_return_pct) / drawdown

    return score


def run_backtest(
    bars: pd.DataFrame,
    spec: StrategySpec,
    *,
    symbols: Iterable[str],
    timeframe: str,
    settings: Mapping[str, Any],
    costs: Mapping[str, CostModel],
    params: Mapping[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    trade_start: Any = None,
    trade_end: Any = None,
    calc_bootstrap: bool = True,
) -> TestResult:
    symbol_list = tuple(dict.fromkeys(str(symbol) for symbol in symbols))
    config = make_config(settings, costs, timeframe, symbol_list)
    strategy = Strategy(bars, start or bars["date"].iloc[0], end or bars["date"].iloc[-1], config)
    _apply_execution(strategy, settings)
    strategy.set_slippage_model(SymbolSlippageModel(costs))
    strategy.add_execution(
        _make_execution(spec, settings, trade_start=trade_start, trade_end=trade_end),
        symbol_list,
        indicators=spec.indicators,
        hyperparams=spec.hyperparams,
    )
    return strategy.backtest(
        timeframe=pybroker_timeframe(timeframe),
        calc_bootstrap=calc_bootstrap,
        warmup=spec.warmup,
        params=spec.internal_params(params),
    )


def run_walkforward(
    bars: pd.DataFrame,
    spec: StrategySpec,
    *,
    symbols: Iterable[str],
    timeframe: str,
    settings: Mapping[str, Any],
    costs: Mapping[str, CostModel],
    params: Mapping[str, Any] | None = None,
    windows: int | None = None,
    train_fraction: float | None = None,
    calc_bootstrap: bool = True,
) -> TestResult:
    symbol_list = tuple(dict.fromkeys(str(symbol) for symbol in symbols))
    config = make_config(settings, costs, timeframe, symbol_list)
    strategy = Strategy(bars, bars["date"].iloc[0], bars["date"].iloc[-1], config)
    _apply_execution(strategy, settings)
    strategy.set_slippage_model(SymbolSlippageModel(costs))
    strategy.add_execution(
        _make_execution(spec, settings),
        symbol_list,
        indicators=spec.indicators,
        hyperparams=spec.hyperparams,
    )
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
        params=spec.internal_params(params),
    )


def run_optimize(
    bars: pd.DataFrame,
    spec: StrategySpec,
    *,
    symbols: Iterable[str],
    timeframe: str,
    settings: Mapping[str, Any],
    costs: Mapping[str, CostModel],
    trials: int | None = None,
    sampler: str | None = None,
    train_fraction: float | None = None,
    score: str | None = None,
    windows: int | None = None,
    on_trial: Callable[[int, int], None] | None = None,
) -> OptimizationOutcome:
    symbol_list = tuple(dict.fromkeys(str(symbol) for symbol in symbols))
    config = make_config(settings, costs, timeframe, symbol_list)
    strategy = Strategy(bars, bars["date"].iloc[0], bars["date"].iloc[-1], config)
    _apply_execution(strategy, settings)
    strategy.set_slippage_model(SymbolSlippageModel(costs))
    strategy.add_execution(
        _make_execution(spec, settings),
        symbol_list,
        indicators=spec.indicators,
        hyperparams=spec.hyperparams,
    )
    optimize_settings = settings["optimize"]
    trial_total = int(trials or optimize_settings["trials"])
    result = strategy.optimize(
        _score_fn(
            int(optimize_settings["min_train_trades"]),
            str(score or optimize_settings.get("score", "return_drawdown")),
            on_trial=on_trial,
            total_trials=trial_total,
        ),
        sampler=str(sampler or optimize_settings["sampler"]),
        n_trials=trial_total,
        direction="maximize",
        seed=int(optimize_settings.get("seed", 42)),
        windows=int(windows or optimize_settings.get("windows", 1)),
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
