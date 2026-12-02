from __future__ import annotations

import pytest

from edgebench.data import DataError, load_bars


def test_load_bars_is_sorted_and_naive_utc():
    bars = load_bars("BTCUSDT", "1h", start="2024-01-01", end="2024-03-31")
    assert len(bars.frame) == 2161
    assert bars.frame["date"].is_monotonic_increasing
    assert bars.frame["date"].dt.tz is None
    assert bars.frame["symbol"].eq("BTCUSDT").all()
    assert {"open", "high", "low", "close", "volume"}.issubset(bars.frame.columns)


def test_missing_dataset_raises():
    with pytest.raises(DataError):
        load_bars("NOPE", "1h")


def test_range_filter_is_inclusive():
    bars = load_bars("BTCUSDT", "1h", start="2024-01-01", end="2024-01-02")
    assert bars.start.isoformat() == "2024-01-01T00:00:00"
    assert bars.end.isoformat() == "2024-01-02T00:00:00"
