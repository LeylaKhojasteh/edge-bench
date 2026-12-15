from __future__ import annotations

from pathlib import Path

import pandas as pd

from edgebench.research import ResearchContext, run_backtest_job


def test_stops_bootstrap_and_result_artifacts(context: ResearchContext, temp_output: Path):
    context.settings["execution"]["risk"]["stop_loss_pct"] = 1.0
    run_id, payload = run_backtest_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_trend",
        start="2024-01-01",
        end="2024-03-31",
        context=context,
    )
    run_dir = temp_output / "runs" / run_id
    assert payload["bootstrap"]
    assert payload["artifacts"]["stops"] == "stops.csv"
    assert payload["artifacts"]["orders"] == "orders.csv"
    assert payload["artifacts"]["portfolio"] == "portfolio.csv"
    assert payload["artifacts"]["positions"] == "positions.csv"
    assert (run_dir / "stops.csv").exists()
    assert (run_dir / "orders.csv").exists()
    assert "date" in pd.read_csv(run_dir / "portfolio.csv").columns
    assert {"symbol", "date"}.issubset(pd.read_csv(run_dir / "positions.csv").columns)
