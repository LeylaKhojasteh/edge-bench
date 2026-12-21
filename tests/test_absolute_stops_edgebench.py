from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pybroker import ExecContext, hyperparam, indicator
from pybroker.portfolio import Stop

from edgebench.research import (
    ResearchContext,
    run_backtest_job,
    run_optimize_job,
    run_walkforward_job,
)
from edgebench.strategies import StrategySpec, register_strategy

ABSOLUTE_STOPS = "price" in Stop._fields and "r_multiple" in Stop._fields
pytestmark = pytest.mark.skipif(
    not ABSOLUTE_STOPS,
    reason="requires the vendored PyBroker 2.0.3 absolute-stop build",
)

ABS_STRATEGY = {
    "name": "fixture_abs",
    "display_name": "Fixture Absolute Stops",
    "description": "Test-only trend strategy with absolute SL and R target.",
    "params": [
        {"name": "fast", "default": 9, "low": 2, "high": 30, "step": 1},
        {"name": "slow", "default": 20, "low": 3, "high": 60, "step": 1},
    ],
    "warmup": 25,
}


def _ema(data, period):
    close = pd.Series(data.close, dtype="float64")
    return close.ewm(span=int(period), adjust=False, min_periods=int(period)).mean().to_numpy()


def build_abs_strategy(name, spec, *, sizing, step, precision):
    params = {item["name"]: item for item in spec["params"]}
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
        price = float(np.asarray(ctx.close).reshape(-1)[-1])
        long_position = ctx.long_pos()
        short_position = ctx.short_pos()
        if cross_up:
            if short_position is not None:
                ctx.cover_all_shares()
            elif long_position is None:
                shares = sizing.shares(ctx, step=step, precision=precision)
                if shares > 0:
                    ctx.buy_shares = shares
                    ctx.stop_loss_price = price * 0.99
                    ctx.stop_profit_r = 2.0
        elif cross_down:
            if long_position is not None:
                ctx.sell_all_shares()
            elif short_position is None:
                shares = sizing.shares(ctx, step=step, precision=precision)
                if shares > 0:
                    ctx.sell_shares = shares
                    ctx.stop_loss_price = price * 1.01
                    ctx.stop_profit_r = 2.0

    return StrategySpec(
        name=name,
        display_name=str(spec.get("display_name", name)),
        hyperparams=[fast_hp, slow_hp],
        indicators=[fast_ind, slow_ind],
        execute=execute,
        defaults={
            f"{name}_fast": float(params["fast"]["default"]),
            f"{name}_slow": float(params["slow"]["default"]),
        },
        user_to_internal={"fast": f"{name}_fast", "slow": f"{name}_slow"},
        warmup=max(25, int(params["slow"]["default"]) + 5),
    )


STOP_STRATEGY = {
    "name": "fixture_abs_conflict",
    "display_name": "Fixture Absolute Conflict",
    "description": "Test-only conflicting stop settings.",
    "params": [
        {"name": "fast", "default": 9, "low": 2, "high": 30, "step": 1},
        {"name": "slow", "default": 20, "low": 3, "high": 60, "step": 1},
    ],
    "warmup": 25,
}


def build_conflict_strategy(name, spec, *, sizing, step, precision):
    params = {item["name"]: item for item in spec["params"]}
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
        if ctx.long_pos() is not None or ctx.short_pos() is not None:
            return
        price = float(np.asarray(ctx.close).reshape(-1)[-1])
        shares = sizing.shares(ctx, step=step, precision=precision)
        if shares > 0:
            ctx.buy_shares = shares
            ctx.stop_loss_price = price * 0.99
            ctx.stop_loss_pct = 1.0

    return StrategySpec(
        name=name,
        display_name=str(spec.get("display_name", name)),
        hyperparams=[fast_hp, slow_hp],
        indicators=[fast_ind, slow_ind],
        execute=execute,
        defaults={
            f"{name}_fast": float(params["fast"]["default"]),
            f"{name}_slow": float(params["slow"]["default"]),
        },
        user_to_internal={"fast": f"{name}_fast", "slow": f"{name}_slow"},
        warmup=25,
    )


def _add_strategy(context: ResearchContext, metadata: dict, builder) -> None:
    register_strategy(metadata)(builder)
    strategies = dict(context.strategies)
    strategies[metadata["name"]] = metadata
    context.strategies.clear()
    context.strategies.update(strategies)


def test_backtest_uses_strategy_absolute_stops_over_global_percent(
    context: ResearchContext, temp_output: Path
):
    _add_strategy(context, ABS_STRATEGY, build_abs_strategy)
    context.settings["execution"]["risk"].update({"stop_loss_pct": None, "take_profit_pct": None})
    first_id, _ = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-06-30",
        context=context,
    )
    context.settings["execution"]["risk"].update({"stop_loss_pct": 0.1, "take_profit_pct": 0.2})
    second_id, _ = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-06-30",
        context=context,
    )
    first = pd.read_csv(temp_output / "runs" / first_id / "trades.csv")
    second = pd.read_csv(temp_output / "runs" / second_id / "trades.csv")
    assert not first.empty
    pd.testing.assert_frame_equal(first.drop(columns=["run_id"]), second.drop(columns=["run_id"]))
    assert (first["exit_reason"] == "stop").any()


def test_limit_entries_with_absolute_stops_in_edgebench(
    context: ResearchContext, temp_output: Path
):
    _add_strategy(context, ABS_STRATEGY, build_abs_strategy)
    context.settings["execution"]["orders"].update(
        {"entry_type": "limit", "limit_offset_bps": -100.0}
    )
    run_id, _ = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-03-31",
        context=context,
    )
    trades = pd.read_csv(temp_output / "runs" / run_id / "trades.csv")
    orders = pd.read_csv(temp_output / "runs" / run_id / "orders.csv")
    assert not trades.empty
    assert (orders["order_type"] == "limit").any()
    assert (trades["exit_reason"] == "stop").any()


def test_conflicting_strategy_stop_settings_raise_clear_error(
    context: ResearchContext, temp_output: Path
):
    _add_strategy(context, STOP_STRATEGY, build_conflict_strategy)
    with pytest.raises(ValueError, match="Only one of stop_loss"):
        run_backtest_job(
            symbols=["BTCUSDT"],
            timeframe="1h",
            strategy="fixture_abs_conflict",
            params={"fast": 9, "slow": 20},
            start="2024-01-01",
            end="2024-02-29",
            context=context,
        )


def test_backtest_walkforward_and_optimize_share_absolute_stop_logic(
    context: ResearchContext, temp_output: Path
):
    _add_strategy(context, ABS_STRATEGY, build_abs_strategy)
    backtest_id, _ = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-06-30",
        context=context,
    )
    walkforward_id, walkforward_payload = run_walkforward_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-06-30",
        windows=2,
        train_fraction=0.3,
        context=context,
    )
    optimize_id, optimize_payload = run_optimize_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-06-30",
        trials=2,
        sampler="tpe",
        context=context,
    )
    for run_id in (backtest_id, walkforward_id, optimize_id):
        trades = pd.read_csv(temp_output / "runs" / run_id / "trades.csv")
        assert not trades.empty
        assert (trades["exit_reason"] == "stop").any()
    assert len(walkforward_payload["walkforward"]["windows"]) == 2
    assert optimize_payload["optimization"]["best_params"]
    optimize_folds = optimize_payload["validation"]["folds"]
    assert len(optimize_folds) == 3
