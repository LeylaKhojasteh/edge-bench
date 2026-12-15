from __future__ import annotations

from pathlib import Path

from edgebench.research import ResearchContext, run_walkforward_job


def test_walkforward_stores_window_details(context: ResearchContext, temp_output: Path):
    run_id, payload = run_walkforward_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-06-30",
        windows=2,
        train_fraction=0.3,
        context=context,
    )
    windows = payload["walkforward"]["windows"]
    assert len(windows) == 2
    assert all("profit_factor" in window for window in windows)
    assert all("start" in window and "end" in window for window in windows)
    assert payload["validation"]["verdict"]["status"] == "UNSCORED"
    assert (temp_output / "runs" / run_id / "run.json").exists()
