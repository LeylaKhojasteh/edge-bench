from __future__ import annotations

import copy
from types import SimpleNamespace

import pandas as pd
import pytest

from edgebench.config import load_settings
from edgebench.costs import CostModel
from edgebench.research import _portfolio_equity
from edgebench.validation import _annual_metrics, validate_trades


def test_portfolio_curve_uses_market_value_for_short_unrealized_pnl():
    result = SimpleNamespace(
        portfolio=pd.DataFrame(
            {
                "date": pd.to_datetime(
                    ["2024-01-01 00:00", "2024-01-01 04:00", "2024-01-01 08:00"]
                ),
                "equity": [1000.0, 1000.0, 1000.0],
                "market_value": [1000.0, 600.0, 1000.0],
            }
        )
    )
    curve = _portfolio_equity(result)
    assert curve is not None
    assert curve["equity"].tolist() == [1000.0, 600.0, 1000.0]


def test_portfolio_curve_fails_closed_without_market_value():
    result = SimpleNamespace(
        portfolio=pd.DataFrame(
            {
                "date": pd.to_datetime(["2024-01-01 00:00"]),
                "equity": [1000.0],
            }
        )
    )
    assert _portfolio_equity(result) is None


def _case(
    *,
    peak: float,
    trough: float,
    max_tolerable_loss: float | None = None,
    max_tolerable_loss_pct: float | None = 0.40,
    with_equity: bool = True,
    equity_override: pd.DataFrame | None = None,
    optimization_windows: int = 1,
) -> dict:
    settings = copy.deepcopy(load_settings())
    settings["validation"].update(
        {
            "min_trades_per_test_fold": 1,
            "min_positive_test_folds": 1,
            "min_active_days": 1,
            "max_single_trade_profit_share": 1.0,
            "max_unexplained_gap_hours": 1_000.0,
            "min_sharpe": -100.0,
            "min_annual_profit_pct": -1.0,
            "min_annual_trades": 0,
            "max_tolerable_loss_pct": 0.40,
        }
    )
    dates = pd.date_range("2024-01-01", periods=120, freq="D")
    bars = pd.DataFrame(
        {
            "symbol": "BTCUSDT",
            "date": dates,
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.0,
            "volume": 1.0,
        }
    )
    folds = [
        {
            "fold_id": "test_1",
            "label": "Test fold 1",
            "start": pd.Timestamp("2024-01-31"),
            "end": pd.Timestamp("2024-02-29"),
            "bars": 30,
        },
        {
            "fold_id": "test_2",
            "label": "Test fold 2",
            "start": pd.Timestamp("2024-03-01"),
            "end": pd.Timestamp("2024-03-30"),
            "bars": 30,
        },
        {
            "fold_id": "test_3",
            "label": "Test fold 3",
            "start": pd.Timestamp("2024-03-31"),
            "end": pd.Timestamp("2024-04-29"),
            "bars": 30,
        },
    ]
    split = {
        "train_start": pd.Timestamp("2024-01-01"),
        "train_end": pd.Timestamp("2024-01-30"),
        "test_start": pd.Timestamp("2024-01-31"),
        "test_end": pd.Timestamp("2024-04-29"),
        "folds": folds,
    }
    trades = pd.DataFrame(
        {
            "fill_time": [
                pd.Timestamp("2024-02-05"),
                pd.Timestamp("2024-03-05"),
                pd.Timestamp("2024-04-05"),
            ],
            "exit_fill_time": [
                pd.Timestamp("2024-02-05"),
                pd.Timestamp("2024-03-05"),
                pd.Timestamp("2024-04-05"),
            ],
            "side": ["long", "long", "long"],
            "net_pnl": [10.0, 10.0, 10.0],
            "gross_pnl": [10.0, 10.0, 10.0],
            "spread_cost": [0.0, 0.0, 0.0],
            "slippage_cost": [0.0, 0.0, 0.0],
            "commission": [0.0, 0.0, 0.0],
            "carry": [0.0, 0.0, 0.0],
        }
    )
    equity = None
    if with_equity:
        test_dates = pd.date_range("2024-01-31", periods=90, freq="D")
        values: list[float] = []
        for index in range(len(test_dates)):
            if index <= 10:
                value = 1000.0 + (peak - 1000.0) * index / 10.0
            elif index <= 40:
                value = peak - (peak - trough) * (index - 10) / 30.0
            else:
                value = trough + (900.0 - trough) * (index - 40) / 50.0
            values.append(value)
        equity = pd.DataFrame({"date": test_dates, "equity": values})
    if equity_override is not None:
        equity = equity_override
    model = CostModel(
        symbol="BTCUSDT",
        currency="USDT",
        spread_bps=0.0,
        slippage_bps=0.0,
        commission_bps=0.0,
        carry_bps_per_day=0.0,
        material={},
    )
    validation = validate_trades(
        trades,
        bars,
        split=split,
        model=model,
        settings=settings,
        timeframe="1d",
        max_tolerable_loss=max_tolerable_loss,
        max_tolerable_loss_pct=max_tolerable_loss_pct,
        symbols=["BTCUSDT"],
        equity=equity,
        optimization_windows=optimization_windows,
    )
    return validation


def _only_failed_guard(validation: dict) -> str:
    criteria = validation["verdict"]["criteria"]
    guard = next(name for name in criteria if name.startswith("max mark-to-market drawdown"))
    assert not criteria[guard]
    assert all(passed for name, passed in criteria.items() if name != guard)
    return guard


def test_mark_to_market_drawdown_rejects_when_closed_trades_look_safe():
    validation = _case(peak=1100.0, trough=650.0)
    verdict = validation["verdict"]
    assert verdict["status"] == "REJECT"
    assert verdict["drawdown"]["amount"] == pytest.approx(450.0)
    assert verdict["drawdown"]["pct"] == pytest.approx(450.0 / 1100.0 * 100.0)
    assert verdict["drawdown"]["limit_mode"] == "percent"
    _only_failed_guard(validation)
    assert validation["pooled_test"]["max_drawdown"] == pytest.approx(450.0)
    assert validation["pooled_test"]["max_drawdown_pct"] == pytest.approx(450.0 / 1100.0 * 100.0)


def test_intraday_drawdown_is_not_lost_by_daily_sampling():
    equity = pd.DataFrame(
        {
            "date": pd.to_datetime(
                [
                    "2024-01-31 00:00",
                    "2024-02-01 04:00",
                    "2024-02-01 12:00",
                    "2024-02-01 20:00",
                ]
            ),
            "equity": [1000.0, 1100.0, 650.0, 1080.0],
        }
    )
    validation = _case(peak=1100.0, trough=650.0, equity_override=equity)
    verdict = validation["verdict"]
    assert verdict["status"] == "REJECT"
    assert verdict["drawdown"]["amount"] == pytest.approx(450.0)
    assert verdict["drawdown"]["pct"] == pytest.approx(450.0 / 1100.0 * 100.0)
    _only_failed_guard(validation)


def test_same_dollar_drawdown_passes_percentage_guard_at_a_higher_peak():
    validation = _case(peak=1200.0, trough=750.0)
    verdict = validation["verdict"]
    assert verdict["status"] == "PAPER-TEST"
    assert verdict["drawdown"]["amount"] == pytest.approx(450.0)
    assert verdict["drawdown"]["pct"] == pytest.approx(450.0 / 1200.0 * 100.0)
    assert verdict["drawdown"]["limit_mode"] == "percent"


def test_drawdown_exactly_at_the_percentage_limit_is_allowed():
    validation = _case(peak=1100.0, trough=660.0)
    verdict = validation["verdict"]
    assert verdict["drawdown"]["pct"] == pytest.approx(40.0)
    assert verdict["status"] == "PAPER-TEST"


def test_multi_window_optimization_is_inconclusive():
    validation = _case(peak=1100.0, trough=660.0, optimization_windows=2)
    verdict = validation["verdict"]
    assert verdict["status"] == "INCONCLUSIVE"
    assert verdict["criteria"]["single optimization window"] is False
    assert any("opt_windows=1" in reason for reason in verdict["reasons"])


def test_explicit_dollar_limit_takes_priority_over_percentage():
    validation = _case(
        peak=1200.0,
        trough=750.0,
        max_tolerable_loss=400.0,
        max_tolerable_loss_pct=0.40,
    )
    verdict = validation["verdict"]
    assert verdict["status"] == "REJECT"
    assert verdict["max_tolerable_loss_mode"] == "amount"
    assert verdict["drawdown"]["amount"] == pytest.approx(450.0)
    assert verdict["drawdown"]["pct"] == pytest.approx(37.5)
    _only_failed_guard(validation)


def test_missing_equity_curve_is_inconclusive():
    validation = _case(peak=1100.0, trough=650.0, with_equity=False)
    verdict = validation["verdict"]
    assert verdict["status"] == "INCONCLUSIVE"
    assert verdict["drawdown"]["available"] is False
    assert any("equity curve is unavailable" in reason for reason in verdict["reasons"])


def test_drawdown_includes_points_after_midnight_on_the_last_day():
    trades = pd.DataFrame({"exit_fill_time": pd.to_datetime(["2024-01-02"]), "net_pnl": [0.0]})
    equity = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01 04:00", "2024-01-02 00:00", "2024-01-02 20:00"]),
            "equity": [1000.0, 1100.0, 650.0],
        }
    )
    metrics = _annual_metrics(
        trades,
        initial_cash=1000.0,
        test_start=pd.Timestamp("2024-01-01 00:00"),
        test_end=pd.Timestamp("2024-01-02 20:00"),
        annualization_periods=365.0,
        equity=equity,
    )
    assert metrics["max_drawdown"] == pytest.approx(450.0)
    assert metrics["max_drawdown_pct"] == pytest.approx(450.0 / 1100.0 * 100.0)


def test_drawdown_ignores_points_before_the_exact_test_start():
    trades = pd.DataFrame({"exit_fill_time": pd.to_datetime(["2024-01-01"]), "net_pnl": [0.0]})
    equity = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01 00:00", "2024-01-01 12:00"]),
            "equity": [500.0, 900.0],
        }
    )
    metrics = _annual_metrics(
        trades,
        initial_cash=1000.0,
        test_start=pd.Timestamp("2024-01-01 12:00"),
        test_end=pd.Timestamp("2024-01-02 00:00"),
        annualization_periods=365.0,
        equity=equity,
    )
    assert metrics["max_drawdown"] == pytest.approx(100.0)
    assert metrics["max_drawdown_pct"] == pytest.approx(10.0)


def test_first_loss_is_measured_from_initial_capital():
    trades = pd.DataFrame(
        {
            "exit_fill_time": pd.to_datetime(["2024-01-02", "2024-01-03"]),
            "net_pnl": [0.0, 0.0],
        }
    )
    equity = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
            "equity": [1000.0, 900.0, 950.0],
        }
    )
    metrics = _annual_metrics(
        trades,
        initial_cash=1000.0,
        test_start=pd.Timestamp("2024-01-01"),
        test_end=pd.Timestamp("2024-01-03"),
        annualization_periods=365.0,
        equity=equity,
    )
    assert metrics["max_drawdown"] == pytest.approx(100.0)
    assert metrics["max_drawdown_pct"] == pytest.approx(10.0)
