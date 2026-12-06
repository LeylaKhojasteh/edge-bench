from __future__ import annotations

from edgebench.research import ResearchContext, run_backtest_job


def test_rsi_reversion_runs(context: ResearchContext, temp_output):
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="rsi_reversion",
        params={"entry": 30, "exit": 55},
        start="2024-01-01",
        end="2024-06-30",
        context=context,
    )
    assert payload["strategy"] == "rsi_reversion"
    assert (temp_output / "runs" / run_id / "trades.csv").exists()
    assert payload["summary"]["trades"] >= 0
