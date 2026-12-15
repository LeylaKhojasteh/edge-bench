from __future__ import annotations

from pathlib import Path

import pandas as pd

from edgebench.research import ResearchContext, run_backtest_job


def test_backtest_writes_canonical_run(context: ResearchContext, temp_output: Path):
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-03-31",
        context=context,
    )
    run_dir = temp_output / "runs" / run_id
    assert (run_dir / "run.json").exists()
    assert (run_dir / "trades.csv").exists()
    assert (run_dir / "equity.csv").exists()
    assert (temp_output / "reports" / f"{run_id}.html").exists()
    assert payload["summary"]["trades"] > 0

    trades = pd.read_csv(run_dir / "trades.csv")
    assert {
        "reference_entry",
        "executed_entry",
        "spread_cost",
        "slippage_cost",
        "commission",
        "carry",
        "net_pnl",
    }.issubset(trades.columns)
    reconstructed = (
        trades["gross_pnl"]
        - trades["spread_cost"]
        - trades["slippage_cost"]
        - trades["commission"]
        - trades["carry"]
    )
    assert (reconstructed - trades["net_pnl"]).abs().max() < 1e-6
    assert set(trades["fold_id"]) == {"full"}


def test_backtest_honours_date_range(context: ResearchContext, temp_output: Path):
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-02-01",
        end="2024-02-29",
        context=context,
    )
    assert payload["start"].startswith("2024-02-01")
    assert payload["end"].startswith("2024-02-29")
    assert (temp_output / "runs" / run_id / "run.json").exists()
