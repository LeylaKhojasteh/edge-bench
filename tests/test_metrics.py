from __future__ import annotations

import math

import pandas as pd
import pytest

from edgebench.config import load_settings
from edgebench.costs import CostModel
from edgebench.engine import make_config
from edgebench.labels import bars_per_year
from edgebench.trades import summary_metrics
from edgebench.validation import _annual_metrics, decide


def test_crypto_and_fx_use_different_bar_calendars():
    assert bars_per_year("1h", ["BTCUSDT"]) == 8760
    assert bars_per_year("1h", ["XAUUSD"]) == 6048

    settings = load_settings()
    assert make_config(settings, {}, "1h", ["BTCUSDT"]).bars_per_year == 8760
    assert make_config(settings, {}, "1h", ["BTCUSDT_PERP"]).bars_per_year == 8760
    assert make_config(settings, {}, "1h", ["XAUUSD"]).bars_per_year == 6048


def test_full_calendar_year_counts_as_365_days():
    metrics = _annual_metrics(
        pd.DataFrame(),
        initial_cash=1000.0,
        test_start=pd.Timestamp("2025-01-01"),
        test_end=pd.Timestamp("2025-12-31"),
    )
    assert metrics["calendar_days"] == 365
    assert metrics["years"] == pytest.approx(365 / 365.25)


def test_calmar_uses_cagr_and_drawdown_from_the_same_daily_curve():
    trades = pd.DataFrame(
        {
            "exit_fill_time": pd.to_datetime(
                ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
            ),
            "net_pnl": [100.0, -200.0, 50.0, 100.0],
        }
    )
    metrics = _annual_metrics(
        trades,
        initial_cash=1000.0,
        test_start=pd.Timestamp("2024-01-01"),
        test_end=pd.Timestamp("2024-01-05"),
    )
    equity = pd.Series([1000.0, 1100.0, 900.0, 950.0, 1050.0])
    peak = equity.cummax()
    drawdown_pct = float((((peak - equity) / peak).max()) * 100.0)
    years = 5 / 365.25
    cagr_pct = ((1050.0 / 1000.0) ** (1.0 / years) - 1.0) * 100.0
    expected = cagr_pct / drawdown_pct
    assert metrics["calmar"] is not None
    assert metrics["calmar"] == pytest.approx(expected)


def test_largest_day_share_is_removed():
    trades = pd.DataFrame(
        {
            "fill_time": pd.to_datetime(["2024-01-02", "2024-01-02", "2024-01-03"]),
            "net_pnl": [10.0, -5.0, 4.0],
            "gross_pnl": [11.0, -4.0, 5.0],
            "spread_cost": [0.2, 0.2, 0.2],
            "slippage_cost": [0.3, 0.3, 0.3],
            "commission": [0.2, 0.2, 0.2],
            "carry": [0.3, 0.3, 0.3],
        }
    )
    metrics = summary_metrics(trades, 1000.0)
    assert "largest_day_share" not in metrics
    assert "max_single_day_share" not in load_settings()["validation"]
    assert math.isfinite(metrics["expectancy"])


def test_daily_sharpe_uses_the_asset_calendar():
    trades = pd.DataFrame(
        {
            "exit_fill_time": pd.to_datetime(
                ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-06"]
            ),
            "net_pnl": [10.0, -5.0, 8.0, -2.0, 4.0],
        }
    )
    common = dict(
        initial_cash=1000.0,
        test_start=pd.Timestamp("2024-01-01"),
        test_end=pd.Timestamp("2024-01-06"),
    )
    crypto = _annual_metrics(trades, annualization_periods=365.0, **common)
    fx = _annual_metrics(trades, annualization_periods=252.0, **common)
    assert crypto["sharpe"] is not None
    assert fx["sharpe"] is not None
    assert crypto["sharpe"] == pytest.approx(fx["sharpe"] * math.sqrt(365 / 252))


def test_daily_sharpe_uses_mark_to_market_equity():
    trades = pd.DataFrame(
        {
            "exit_fill_time": pd.to_datetime(
                ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
            ),
            "net_pnl": [0.0, 0.0, 0.0, 0.0],
        }
    )
    equity = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=6, freq="D"),
            "equity": [1000.0, 1010.0, 1005.0, 1020.0, 1015.0, 1030.0],
        }
    )
    metrics = _annual_metrics(
        trades,
        initial_cash=1000.0,
        test_start=pd.Timestamp("2024-01-01"),
        test_end=pd.Timestamp("2024-01-06"),
        annualization_periods=365.0,
        equity=equity,
    )
    values = pd.Series([1000.0, *equity["equity"].tolist()])
    returns = values.pct_change().dropna()
    expected = float(returns.mean() / returns.std(ddof=1) * math.sqrt(365.0))
    assert metrics["sharpe"] == pytest.approx(expected)


def test_annual_criteria_apply_at_365_calendar_days():
    settings = load_settings()
    model = CostModel(
        symbol="BTCUSDT",
        currency="USDT",
        spread_bps=0.0,
        slippage_bps=0.0,
        commission_bps=0.0,
        carry_bps_per_day=0.0,
        material={},
    )
    common = dict(
        settings=settings,
        timeframe="1d",
        max_tolerable_loss=10_000.0,
        annual_profit_pct=10.0,
        annual_trades=12.0,
        annual_years=365 / 365.25,
        sharpe=2.0,
        sortino=None,
        calmar=None,
    )
    fold_rows = [
        {"trades": 20, "positive": True, "max_gap_hours": 0.0},
        {"trades": 20, "positive": True, "max_gap_hours": 0.0},
    ]
    pooled = {
        "active_days": 10,
        "dominant_trade_share": 0.1,
        "max_drawdown": 0.0,
        "expectancy": 1.0,
        "net_pnl": 100.0,
    }
    at_boundary = decide(
        fold_rows=fold_rows,
        pooled=pooled,
        stressed_pooled={"expectancy": 1.0},
        model=model,
        annual_days=365,
        **common,
    )
    below_boundary = decide(
        fold_rows=fold_rows,
        pooled=pooled,
        stressed_pooled={"expectancy": 1.0},
        model=model,
        annual_days=364,
        **common,
    )
    assert any("annual profit" in name for name in at_boundary["criteria"])
    assert not any("annual profit" in name for name in below_boundary["criteria"])
