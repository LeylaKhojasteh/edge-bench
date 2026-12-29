from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pybroker import indicator

from edgebench.leakage import (
    LeakageError,
    audit_indicator_causality,
    audit_trade_timing,
    require_causal_strategy,
)
from edgebench.research import _spec as research_spec
from edgebench.research import run_backtest_job
from edgebench.strategies import StrategySpec, register_strategy


def _bars(periods: int = 120) -> pd.DataFrame:
    dates = pd.date_range("2024-01-01", periods=periods, freq="h")
    close = 100.0 + np.arange(periods, dtype=float) * 0.1
    return pd.DataFrame(
        {
            "symbol": "BTCUSDT",
            "date": dates,
            "open": close - 0.05,
            "high": close + 0.1,
            "low": close - 0.1,
            "close": close,
            "volume": 1.0,
        }
    )


def _spec(fn) -> StrategySpec:
    return StrategySpec(
        name="causality_test",
        display_name="Causality Test",
        indicators=[indicator("causality_test_indicator", fn)],
        execute=lambda ctx: None,
    )


def _causal_indicator(data):
    return pd.Series(data.close).rolling(5).mean().to_numpy()


def _leaky_indicator(data):
    return pd.Series(data.close).shift(-1).to_numpy()


def test_causal_indicator_passes_audit():
    report = audit_indicator_causality(_spec(_causal_indicator), _bars())
    assert report["status"] == "passed"
    assert report["issues"] == []
    assert report["checked_indicators"] == 1


def test_future_shift_indicator_is_rejected():
    report = audit_indicator_causality(_spec(_leaky_indicator), _bars())
    assert report["status"] == "failed"
    assert any("look-ahead detected" in issue for issue in report["issues"])
    with pytest.raises(LeakageError, match="Look-ahead bias detected"):
        require_causal_strategy(_spec(_leaky_indicator), _bars())


def test_trade_timing_flags_same_bar_entry_fill():
    trades = pd.DataFrame(
        {
            "signal_time": [pd.Timestamp("2024-01-01 00:00")],
            "fill_time": [pd.Timestamp("2024-01-01 01:00")],
            "exit_signal_time": [pd.Timestamp("2024-01-01 02:00")],
            "exit_fill_time": [pd.Timestamp("2024-01-01 02:00")],
        }
    )
    assert audit_trade_timing(trades)["status"] == "passed"
    bad = trades.copy()
    bad.loc[0, "fill_time"] = bad.loc[0, "signal_time"]
    report = audit_trade_timing(bad)
    assert report["status"] == "failed"
    assert any("entry filled at or before" in issue for issue in report["issues"])


def test_backtest_job_stops_before_running_leaky_strategy(context, temp_output):
    metadata = {
        "name": "leaky_unit_test",
        "display_name": "Leaky Unit Test",
        "description": "Intentional look-ahead strategy for tests.",
        "params": [],
        "warmup": 5,
    }

    @register_strategy(metadata)
    def build(name, spec, *, sizing, step, precision):
        return _spec(_leaky_indicator)

    context.strategies[metadata["name"]] = metadata
    with pytest.raises(LeakageError):
        run_backtest_job(
            symbols="BTCUSDT",
            timeframe="1h",
            strategy=metadata["name"],
            root=context.root,
            context=context,
        )


def test_builtin_session_strategy_passes_causality_audit(context):
    if "opening_gap_fade" not in context.strategies:
        pytest.skip("local session strategy is not part of this checkout")
    spec, _, panel, _ = research_spec(context, "opening_gap_fade", "BTCUSDT", "1h", None)
    report = require_causal_strategy(spec, panel.frame)
    assert report["status"] == "passed"
