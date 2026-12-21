from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pybroker import ExecContext, hyperparam, indicator
from pybroker.portfolio import Stop

from edgebench import engine
from edgebench.research import (
    ResearchContext,
    run_backtest_job,
    run_optimize_job,
    run_walkforward_job,
)
from edgebench.strategies import StrategySpec, register_strategy

assert "price" in Stop._fields and "r_multiple" in Stop._fields, (
    "The pinned lib-pybroker build with absolute stops is not installed."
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


def test_run_json_records_engine_version_patch_and_stop_policy(
    context: ResearchContext, temp_output: Path
):
    _add_strategy(context, ABS_STRATEGY, build_abs_strategy)
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-02-29",
        context=context,
    )
    run_json = json.loads((temp_output / "runs" / run_id / "run.json").read_text(encoding="utf-8"))
    assert run_json["engine"]["name"] == "lib-pybroker"
    assert run_json["engine"]["version"] == engine.EXPECTED_PYBROKER_VERSION
    assert run_json["engine"]["installed_version"] == engine.EXPECTED_PYBROKER_VERSION
    assert run_json["engine"]["patch"] == engine.EXPECTED_PYBROKER_PATCH
    policy = run_json["engine"]["stop_execution_policy"]
    assert policy["gap_fill"] == "open"
    assert policy["same_bar_priority"] == "opening_gap_then_stop_loss"
    assert payload["engine"] == run_json["engine"]


def test_trade_ledger_real_risk_and_r_with_capture_off(context: ResearchContext, temp_output: Path):
    _add_strategy(context, ABS_STRATEGY, build_abs_strategy)
    context.settings["execution"].setdefault("capture", {})["stops"] = False
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_abs",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-03-31",
        context=context,
    )
    trades = pd.read_csv(temp_output / "runs" / run_id / "trades.csv")
    assert not trades.empty
    assert (trades["risk_basis"] == "initial_stop").all()
    assert trades["initial_stop_loss"].notna().all()
    assert (trades["initial_stop_loss"] > 0).all()
    expected_risk = (
        (trades["executed_entry"] - trades["initial_stop_loss"]).abs()
        * trades["quantity"]
        * trades["multiplier"]
    )
    assert np.allclose(trades["initial_risk"], expected_risk)
    assert np.allclose(trades["r_multiple"], trades["net_pnl"] / trades["initial_risk"])
    assert "stops" not in (payload.get("artifacts") or {})


def test_legacy_strategy_keeps_atr_risk_basis(context: ResearchContext, temp_output: Path):
    _add_strategy(context, ABS_STRATEGY, build_abs_strategy)
    context.strategies["fixture_trend"] = {
        "name": "fixture_trend",
        "display_name": "Fixture Trend",
        "description": "Neutral test-only trend strategy.",
        "params": [
            {"name": "fast", "default": 9, "low": 2, "high": 50, "step": 1},
            {"name": "slow", "default": 20, "low": 3, "high": 200, "step": 1},
        ],
        "warmup": 25,
    }
    from edgebench.strategies import _build_ema_cross_ls

    register_strategy(context.strategies["fixture_trend"])(_build_ema_cross_ls)
    run_id, _ = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-02-29",
        context=context,
    )
    trades = pd.read_csv(temp_output / "runs" / run_id / "trades.csv")
    assert not trades.empty
    assert (trades["risk_basis"] == "atr").all()
    assert trades["initial_stop_loss"].isna().all()
    assert trades["initial_risk"].notna().any()


def test_build_trades_partial_same_bar_and_missing_initial_stop():
    from types import SimpleNamespace

    from edgebench.trades import build_trades

    date = pd.Timestamp("2024-01-01 00:00")
    bars = pd.DataFrame(
        {
            "symbol": ["TEST", "TEST"],
            "date": [date, date + pd.Timedelta(hours=1)],
            "open": [100.0, 101.0],
            "high": [102.0, 102.0],
            "low": [98.0, 99.0],
            "close": [100.0, 101.0],
        }
    )
    orders = pd.DataFrame(
        [
            {
                "symbol": "TEST",
                "date": date,
                "type": "buy",
                "created": date,
                "market_price": 100.0,
            },
            {
                "symbol": "TEST",
                "date": date,
                "type": "sell",
                "created": date,
                "market_price": 102.0,
            },
        ]
    )
    base_trade = {
        "type": "long",
        "symbol": "TEST",
        "entry_date": date,
        "exit_date": date,
        "entry": 100.0,
        "exit": 102.0,
        "shares": 0.5,
        "pnl": 2.0,
        "return_pct": 2.0,
        "agg_pnl": 2.0,
        "bars": 0,
        "pnl_per_bar": 2.0,
        "stop": None,
        "mae": 0.0,
        "mfe": 2.0,
        "uses_absolute_stops": True,
    }
    trades = pd.DataFrame(
        [
            {**base_trade, "id": 1, "initial_stop": 98.0},
            {**base_trade, "id": 2, "initial_stop": None},
        ]
    )
    result = SimpleNamespace(trades=trades, orders=orders)
    costs = {
        "TEST": SimpleNamespace(
            currency="USD",
            spread_bps=0.0,
            slippage_bps=0.0,
            commission_fraction=0.0,
            carry_fraction_per_day=0.0,
        )
    }
    ledger = build_trades(
        result,
        bars,
        run_id="run",
        fold_id="test",
        symbols=["TEST"],
        costs=costs,
        multipliers={"TEST": 2.0},
    )
    assert len(ledger) == 2
    first = ledger.iloc[0]
    assert first["risk_basis"] == "initial_stop"
    assert first["initial_stop_loss"] == 98.0
    assert first["initial_risk"] == pytest.approx(2.0)
    assert first["r_multiple"] == pytest.approx(first["net_pnl"] / 2.0)
    second = ledger.iloc[1]
    assert second["risk_basis"] == "unavailable"
    assert np.isnan(second["initial_risk"])
    assert np.isnan(second["r_multiple"])
    assert np.isnan(second["initial_stop_loss"])


def test_build_trades_matches_same_candle_orders_by_order_id():
    from types import SimpleNamespace

    from edgebench.trades import build_trades, net_after_stress

    entry_date = pd.Timestamp("2024-01-01 00:00")
    exit_date = pd.Timestamp("2024-01-01 01:00")
    bars = pd.DataFrame(
        {
            "symbol": ["TEST", "TEST"],
            "date": [entry_date, exit_date],
            "open": [100.0, 109.0],
            "high": [106.0, 116.0],
            "low": [99.0, 108.0],
            "close": [105.0, 110.0],
        }
    )
    orders = pd.DataFrame(
        [
            {
                "id": 11,
                "symbol": "TEST",
                "date": entry_date,
                "type": "buy",
                "created": entry_date,
                "market_price": 100.0,
            },
            {
                "id": 12,
                "symbol": "TEST",
                "date": entry_date,
                "type": "buy",
                "created": entry_date,
                "market_price": 105.0,
            },
            {
                "id": 21,
                "symbol": "TEST",
                "date": exit_date,
                "type": "sell",
                "created": exit_date,
                "market_price": 110.0,
            },
            {
                "id": 22,
                "symbol": "TEST",
                "date": exit_date,
                "type": "sell",
                "created": exit_date,
                "market_price": 115.0,
            },
        ]
    ).set_index("id")
    base = {
        "type": "long",
        "symbol": "TEST",
        "entry_date": entry_date,
        "exit_date": exit_date,
        "shares": 1.0,
        "pnl": 5.0,
        "return_pct": 5.0,
        "agg_pnl": 5.0,
        "bars": 1,
        "pnl_per_bar": 5.0,
        "stop": None,
        "mae": 0.0,
        "mfe": 5.0,
        "uses_absolute_stops": False,
    }
    trades = pd.DataFrame(
        [
            {
                **base,
                "id": 1,
                "entry": 100.5,
                "exit": 109.5,
                "entry_order_id": 11,
                "exit_order_id": 21,
            },
            {
                **base,
                "id": 2,
                "entry": 105.5,
                "exit": 114.5,
                "entry_order_id": 12,
                "exit_order_id": 22,
            },
        ]
    )
    cost = SimpleNamespace(
        currency="USD",
        spread_bps=4.0,
        slippage_bps=6.0,
        commission_fraction=0.001,
        carry_fraction_per_day=0.0,
    )
    ledger = build_trades(
        SimpleNamespace(trades=trades, orders=orders),
        bars,
        run_id="run",
        fold_id="test",
        symbols=["TEST"],
        costs={"TEST": cost},
        multipliers={"TEST": 2.0},
    )
    assert list(ledger["reference_entry"]) == [100.0, 105.0]
    assert list(ledger["reference_exit"]) == [110.0, 115.0]
    assert list(ledger["executed_entry"]) == [100.5, 105.5]
    assert list(ledger["executed_exit"]) == [109.5, 114.5]
    expected_price_cost = [
        2.0 * ((100.5 - 100.0) + (110.0 - 109.5)),
        2.0 * ((105.5 - 105.0) + (115.0 - 114.5)),
    ]
    assert np.allclose(ledger["spread_cost"] + ledger["slippage_cost"], expected_price_cost)
    assert np.allclose(ledger["spread_cost"], [value * 0.25 for value in expected_price_cost])
    assert np.allclose(ledger["slippage_cost"], [value * 0.75 for value in expected_price_cost])
    stressed = net_after_stress(ledger)
    assert np.allclose(
        stressed,
        ledger["gross_pnl"]
        - ledger["spread_cost"] * 2.0
        - ledger["slippage_cost"] * 2.0
        - ledger["commission"],
    )


def test_runtime_guard_rejects_incompatible_pybroker(monkeypatch):
    monkeypatch.setattr(engine.pybroker, "__version__", "2.0.3")
    with pytest.raises(engine.EngineError, match="Incompatible PyBroker engine"):
        engine.validate_pybroker_runtime()
