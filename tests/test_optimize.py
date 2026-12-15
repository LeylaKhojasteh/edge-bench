from __future__ import annotations

from pathlib import Path

from edgebench.research import ResearchContext, run_optimize_job


def test_optimize_creates_three_test_folds(context: ResearchContext, temp_output: Path):
    run_id, payload = run_optimize_job(
        symbols=["BTCUSDT"],
        timeframe="1h",
        strategy="fixture_trend",
        start="2024-01-01",
        end="2024-12-31",
        trials=4,
        sampler="tpe",
        context=context,
    )
    assert (temp_output / "runs" / run_id / "run.json").exists()
    assert len(payload["validation"]["folds"]) == 3
    assert payload["optimization"]["best_params"]
    assert payload["validation"]["verdict"]["status"] in {
        "PAPER-TEST",
        "REJECT",
        "INCONCLUSIVE",
    }
    assert payload["train_summary"]["trades"] >= 0
    assert payload["summary"]["trades"] >= 0
    assert payload["validation"]["verdict"]["search"]["trials"] == 4
    assert payload["validation"]["verdict"]["search"]["label"] == "Best of 4 trials"
    assert payload["summary"]["trades"] == sum(
        fold["trades"] for fold in payload["validation"]["folds"]
    )
