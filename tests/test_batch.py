from __future__ import annotations

import copy
from pathlib import Path

import pytest

from edgebench.batch import list_batches, load_batch, run_batch_backtest_job
from edgebench.research import ResearchContext


@pytest.fixture
def batch_output(monkeypatch, temp_output: Path) -> Path:
    monkeypatch.setattr("edgebench.batch.runs_dir", lambda root=None: temp_output / "runs")
    monkeypatch.setattr("edgebench.batch.reports_dir", lambda root=None: temp_output / "reports")
    return temp_output


def test_batch_creates_independent_runs(context, batch_output):
    batch_id, batch = run_batch_backtest_job(
        symbols=["BTCUSDT", "XAUUSD"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-04-01",
        context=context,
    )
    assert batch_id.startswith("b-")
    assert len(batch["items"]) == 2
    assert all(item["ok"] for item in batch["items"])
    assert len({item["run_id"] for item in batch["items"]}) == 2
    assert (batch_output / "runs" / "batches" / f"{batch_id}.json").exists()
    assert (batch_output / "reports" / f"{batch_id}.html").exists()
    for item in batch["items"]:
        assert (batch_output / "runs" / item["run_id"] / "run.json").exists()


def test_batch_rejects_fewer_than_two_symbols(context, batch_output):
    with pytest.raises(ValueError, match="at least two"):
        run_batch_backtest_job(
            symbols=["BTCUSDT"],
            timeframe="1h",
            strategy="fixture_trend",
            start="2024-01-01",
            end="2024-04-01",
            context=context,
        )
    with pytest.raises(ValueError, match="at least two"):
        run_batch_backtest_job(
            symbols=["BTCUSDT", "BTCUSDT"],
            timeframe="1h",
            strategy="fixture_trend",
            start="2024-01-01",
            end="2024-04-01",
            context=context,
        )


def test_batch_continues_after_symbol_failure(context, batch_output):
    batch_id, batch = run_batch_backtest_job(
        symbols=["BTCUSDT", "NOSUCH"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-04-01",
        context=context,
    )
    items = {item["symbol"]: item for item in batch["items"]}
    assert items["BTCUSDT"]["ok"] is True
    assert items["NOSUCH"]["ok"] is False
    assert items["NOSUCH"]["run_id"] is None
    assert "NOSUCH" in items["NOSUCH"]["error"]
    assert (batch_output / "runs" / "batches" / f"{batch_id}.json").exists()


def test_batch_incomplete_cost_model_fails_only_that_symbol(context, batch_output):
    bad_costs = copy.deepcopy(context.costs)
    bad_costs["XAUUSD"] = copy.deepcopy(bad_costs["XAUUSD"])
    bad_costs["XAUUSD"]["material"] = {
        "spread": True,
        "slippage": True,
        "commission": True,
        "carry": True,
    }
    bad_costs["XAUUSD"].pop("spread_bps", None)
    bad_context = ResearchContext(
        settings=context.settings,
        costs=bad_costs,
        strategies=context.strategies,
        instruments=context.instruments,
        root=context.root,
    )
    _, batch = run_batch_backtest_job(
        symbols=["BTCUSDT", "XAUUSD"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-04-01",
        context=bad_context,
    )
    items = {item["symbol"]: item for item in batch["items"]}
    assert items["BTCUSDT"]["ok"] is True
    assert items["XAUUSD"]["ok"] is False
    assert "incomplete cost model" in items["XAUUSD"]["error"]


def test_batch_list_and_load_round_trip(context, batch_output):
    batch_id, batch = run_batch_backtest_job(
        symbols=["BTCUSDT", "XAUUSD"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-04-01",
        context=context,
    )
    batches = list_batches(batch_output)
    assert [item["batch_id"] for item in batches] == [batch_id]
    assert load_batch(batch_id, batch_output)["batch_id"] == batch_id
    assert load_batch("b-missing", batch_output) is None


def test_batch_list_skips_malformed_json(context, batch_output):
    batches_dir = batch_output / "runs" / "batches"
    batches_dir.mkdir(parents=True, exist_ok=True)
    (batches_dir / "b-broken.json").write_text("{broken", encoding="utf-8")
    assert list_batches(batch_output) == []


def test_batch_report_contains_success_and_failure(context, batch_output):
    batch_id, _ = run_batch_backtest_job(
        symbols=["BTCUSDT", "NOSUCH"],
        timeframe="1h",
        strategy="fixture_trend",
        params={"fast": 9, "slow": 20},
        start="2024-01-01",
        end="2024-04-01",
        context=context,
    )
    report = (batch_output / "reports" / f"{batch_id}.html").read_text(encoding="utf-8")
    assert "BTCUSDT" in report
    assert "NOSUCH" in report
    assert "failed" in report.lower()
