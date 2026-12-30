from __future__ import annotations

import pandas as pd
import pytest

from edgebench.data import (
    DataError,
    available_timeframes,
    bar_quality_issues,
    dataset_health,
    load_bars,
)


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


def test_available_timeframes_does_not_mix_symbol_with_perp_variant(tmp_path):
    bars = tmp_path / "data" / "bars"
    bars.mkdir(parents=True)
    for name in (
        "BTCUSDT_1h.parquet",
        "BTCUSDT_4h.parquet",
        "BTCUSDT_PERP_1h.parquet",
        "BTCUSDT_PERP_1min.parquet",
        "BTCUSDT_PERP_4h.parquet",
    ):
        (bars / name).touch()
    assert available_timeframes("BTCUSDT", root=tmp_path) == ["1h", "4h"]
    assert available_timeframes("BTCUSDT_PERP", root=tmp_path) == ["1m", "1h", "4h"]


def test_range_filter_is_inclusive():
    bars = load_bars("BTCUSDT", "1h", start="2024-01-01", end="2024-01-02")
    assert bars.start.isoformat() == "2024-01-01T00:00:00"
    assert bars.end.isoformat() == "2024-01-02T00:00:00"


def _quality_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC"),
            "open": [10.0, 11.0, 12.0, 13.0],
            "high": [11.0, 12.0, 13.0, 14.0],
            "low": [9.0, 10.0, 11.0, 12.0],
            "close": [10.5, 11.5, 12.5, 13.5],
            "volume": [1.0, 2.0, 3.0, 4.0],
        }
    )


def test_bar_quality_accepts_clean_frame():
    frame = _quality_frame()
    now = pd.Timestamp("2024-01-01 04:00", tz="UTC")
    assert bar_quality_issues(frame, now=now) == []


def test_bar_quality_reports_timestamp_ohlc_and_future_issues():
    frame = _quality_frame()
    frame.loc[1, "timestamp"] = frame.loc[0, "timestamp"]
    frame.loc[2, "timestamp"] = pd.Timestamp("2024-01-05", tz="UTC")
    frame.loc[2, "high"] = 5.0
    frame.loc[3, "close"] = float("nan")
    frame.loc[3, "low"] = 20.0
    issues = bar_quality_issues(frame, now=pd.Timestamp("2024-01-01 04:00", tz="UTC"))
    assert any(issue.endswith("duplicate timestamps") for issue in issues)
    assert any(issue.endswith("future timestamps") for issue in issues)
    assert any(issue == "NaN prices" for issue in issues)
    assert "high below low" in issues
    assert "high below open/close" in issues
    assert "low above open/close" in issues


def test_bar_quality_reports_missing_columns_and_invalid_sort():
    frame = _quality_frame().drop(columns=["close"])
    assert bar_quality_issues(frame) == ["missing: close"]
    unsorted = _quality_frame().iloc[[1, 0, 2, 3]].reset_index(drop=True)
    issues = bar_quality_issues(unsorted, now=pd.Timestamp("2024-01-01 04:00", tz="UTC"))
    assert "timestamps not sorted" in issues


def test_dataset_health_accepts_clean_parquet(tmp_path):
    path = tmp_path / "clean.parquet"
    _quality_frame().to_parquet(path, index=False)
    assert dataset_health(path) == {
        "healthy": True,
        "issues": "",
        "start": "2024-01-01 00:00:00+00:00",
        "end": "2024-01-01 03:00:00+00:00",
        "rows": 4,
    }


def test_dataset_health_reports_same_problems_as_bar_quality(tmp_path):
    frame = _quality_frame()
    frame.loc[1, "timestamp"] = frame.loc[0, "timestamp"]
    frame.loc[2, "timestamp"] = pd.Timestamp("2100-01-01", tz="UTC")
    frame.loc[2, "high"] = 5.0
    frame.loc[3, "close"] = float("nan")
    frame.loc[3, "low"] = 20.0
    frame.loc[3, "volume"] = -1.0
    path = tmp_path / "dirty.parquet"
    frame.to_parquet(path, index=False)
    health = dataset_health(path)
    assert not health["healthy"]
    for expected in (
        "1 duplicate timestamps",
        "1 future timestamps",
        "NaN prices",
        "high below low",
        "high below open/close",
        "low above open/close",
        "negative volume",
    ):
        assert expected in health["issues"]
    assert health["rows"] == 4


def test_dataset_health_reports_missing_columns_and_unreadable_file(tmp_path):
    frame = _quality_frame().drop(columns=["close"])
    missing = tmp_path / "missing.parquet"
    frame.to_parquet(missing, index=False)
    health = dataset_health(missing)
    assert health["healthy"] is False
    assert health["issues"] == "missing: close"
    assert health["rows"] == 0

    broken = tmp_path / "broken.parquet"
    broken.write_text("not parquet", encoding="utf-8")
    health = dataset_health(broken)
    assert health["healthy"] is False
    assert health["issues"]
    assert health["rows"] == 0
