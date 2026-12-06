from __future__ import annotations

from pathlib import Path

import pandas as pd

from edgebench.research import ResearchContext, run_backtest_job


def test_short_strategy_produces_short_ledger(context: ResearchContext, temp_output: Path):
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="ema_cross_ls",
        start="2024-01-01",
        end="2024-03-31",
        context=context,
    )
    assert payload["symbols"] == ["BTCUSDT"]
    trades = pd.read_csv(temp_output / "runs" / run_id / "trades.csv")
    assert set(trades["side"]) == {"short"}
    assert (trades["net_pnl"] != 0).any()


def test_multi_symbol_portfolio(context: ResearchContext, temp_output: Path):
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT", "XAUUSD"],
        timeframe="1h",
        strategy="ema_cross",
        start="2024-01-01",
        end="2024-03-31",
        context=context,
    )
    assert payload["symbols"] == ["BTCUSDT", "XAUUSD"]
    assert any("Multiple quote currencies" in item for item in payload["warnings"])
    trades = pd.read_csv(temp_output / "runs" / run_id / "trades.csv")
    assert set(trades["instrument"]) == {"BTCUSDT", "XAUUSD"}
