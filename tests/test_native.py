from __future__ import annotations

from pathlib import Path

import pandas as pd

from edgebench.research import ResearchContext, run_backtest_job


def test_short_strategy_produces_short_ledger(context: ResearchContext, temp_output: Path):
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_trend",
        start="2022-01-01",
        end="2022-12-31",
        context=context,
    )
    assert payload["symbols"] == ["BTCUSDT"]
    trades = pd.read_csv(temp_output / "runs" / run_id / "trades.csv")
    assert "short" in set(trades["side"])
    assert (trades["net_pnl"] != 0).any()
