from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from edgebench.funding import (
    FundingError,
    FundingRates,
    funding_path,
    load_funding_for_symbols,
    prepare_funding_series,
)
from edgebench.trades import build_trades, net_after_stress, summary_metrics


def _hourly_bars(symbol: str = "TEST_PERP") -> pd.DataFrame:
    dates = pd.date_range("2024-01-01 00:00", periods=7, freq="h")
    close = 100.0 + np.arange(len(dates), dtype=float)
    return pd.DataFrame(
        {
            "symbol": symbol,
            "date": dates,
            "open": close - 0.5,
            "high": close + 0.5,
            "low": close - 0.5,
            "close": close,
            "volume": 1.0,
        }
    )


def _rates(frame: pd.DataFrame, symbol: str = "TEST_PERP") -> FundingRates:
    return FundingRates.from_frame(symbol, frame)


def test_funding_frame_validation_fails_closed():
    now = pd.Timestamp("2024-01-01 00:00", tz="UTC")
    with pytest.raises(FundingError, match="missing columns"):
        FundingRates.from_frame("X_PERP", pd.DataFrame({"funding_time": [now]}))
    with pytest.raises(FundingError, match="invalid funding timestamps"):
        FundingRates.from_frame(
            "X_PERP",
            pd.DataFrame(
                {
                    "funding_time": ["bad"],
                    "funding_interval_hours": [8],
                    "funding_rate": [0.0],
                }
            ),
        )
    with pytest.raises(FundingError, match="not sorted"):
        FundingRates.from_frame(
            "X_PERP",
            pd.DataFrame(
                {
                    "funding_time": [pd.Timestamp("2024-01-01 08:00", tz="UTC"), now],
                    "funding_interval_hours": [8, 8],
                    "funding_rate": [0.0, 0.0],
                }
            ),
        )
    with pytest.raises(FundingError, match="duplicate"):
        FundingRates.from_frame(
            "X_PERP",
            pd.DataFrame(
                {
                    "funding_time": [now, now],
                    "funding_interval_hours": [8, 8],
                    "funding_rate": [0.0, 0.0],
                }
            ),
        )
    with pytest.raises(FundingError, match="must be positive"):
        FundingRates.from_frame(
            "X_PERP",
            pd.DataFrame(
                {
                    "funding_time": [now],
                    "funding_interval_hours": [0],
                    "funding_rate": [0.0],
                }
            ),
        )
    with pytest.raises(FundingError, match="invalid funding_rate"):
        FundingRates.from_frame(
            "X_PERP",
            pd.DataFrame(
                {
                    "funding_time": [now],
                    "funding_interval_hours": [8],
                    "funding_rate": [float("nan")],
                }
            ),
        )


def test_missing_perpetual_funding_is_an_error_but_spot_is_fine(tmp_path: Path):
    assert load_funding_for_symbols(["BTCUSDT"], root=tmp_path) == {}
    with pytest.raises(FundingError, match="Missing funding dataset"):
        load_funding_for_symbols(["BTCUSDT_PERP"], root=tmp_path)


def test_spot_funding_file_is_ignored_even_when_present(tmp_path: Path):
    funding_dir = tmp_path / "data" / "funding"
    funding_dir.mkdir(parents=True)
    frame = pd.DataFrame(
        {
            "funding_time": pd.to_datetime(["2024-01-01 00:00"], utc=True),
            "funding_interval_hours": [8],
            "funding_rate": [0.0001],
        }
    )
    frame.to_parquet(funding_dir / "BTCUSDT_funding.parquet", index=False)
    frame.to_parquet(funding_dir / "BTCUSDT_PERP_funding.parquet", index=False)
    loaded = load_funding_for_symbols(["BTCUSDT", "BTCUSDT_PERP"], root=tmp_path)
    assert set(loaded) == {"BTCUSDT_PERP"}


def test_long_and_short_funding_signs_and_boundaries():
    bars = _hourly_bars()
    frame = pd.DataFrame(
        {
            "funding_time": pd.to_datetime(
                ["2024-01-01 01:00", "2024-01-01 03:00", "2024-01-01 05:00"], utc=True
            ),
            "funding_interval_hours": [8, 8, 8],
            "funding_rate": [0.01, -0.005, 0.002],
        }
    )
    series = prepare_funding_series(_rates(frame), bars, symbol="TEST_PERP")
    expected_unit = 100.0 * 0.01 + 102.0 * (-0.005) + 104.0 * 0.002
    long_cost = series.cost(
        entry_time=pd.Timestamp("2024-01-01 00:00"),
        exit_time=pd.Timestamp("2024-01-01 05:00"),
        side="long",
        quantity=2.0,
        multiplier=10.0,
    )
    assert long_cost == pytest.approx(2.0 * 10.0 * expected_unit)
    short_cost = series.cost(
        entry_time=pd.Timestamp("2024-01-01 00:00"),
        exit_time=pd.Timestamp("2024-01-01 05:00"),
        side="short",
        quantity=2.0,
        multiplier=10.0,
    )
    assert short_cost == pytest.approx(-long_cost)
    # Entry exactly at a funding time does not pay that event; exit at it does.
    entry_at_funding = series.cost(
        entry_time=pd.Timestamp("2024-01-01 01:00"),
        exit_time=pd.Timestamp("2024-01-01 03:00"),
        side="long",
        quantity=1.0,
        multiplier=1.0,
    )
    assert entry_at_funding == pytest.approx(102.0 * -0.005)


def test_coarse_bar_prices_never_use_an_unfinished_bar():
    bars = pd.DataFrame(
        {
            "symbol": "TEST_PERP",
            "date": pd.to_datetime(["2024-01-01 00:00", "2024-01-02 00:00"]),
            "open": [90.0, 190.0],
            "high": [105.0, 205.0],
            "low": [89.0, 189.0],
            "close": [100.0, 200.0],
            "volume": 1.0,
        }
    )
    frame = pd.DataFrame(
        {
            "funding_time": pd.to_datetime(["2024-01-01 12:00", "2024-01-02 12:00"], utc=True),
            "funding_interval_hours": [8, 8],
            "funding_rate": [0.1, 0.1],
        }
    )
    series = prepare_funding_series(_rates(frame), bars, symbol="TEST_PERP")
    cost = series.cost(
        entry_time=pd.Timestamp("2024-01-01 00:00"),
        exit_time=pd.Timestamp("2024-01-03 00:00"),
        side="long",
        quantity=1.0,
        multiplier=1.0,
    )
    # First event uses the known first open (90), second uses Jan 1 close (100).
    # Using the unfinished Jan 1 or Jan 2 close would give 100 or 200 instead.
    assert cost == pytest.approx(90.0 * 0.1 + 100.0 * 0.1)


def test_trade_ledger_applies_funding_to_net_pnl_and_stress():
    entry_date = pd.Timestamp("2024-01-01 00:00")
    exit_date = pd.Timestamp("2024-01-01 05:00")
    bars = _hourly_bars()
    frame = pd.DataFrame(
        {
            "funding_time": pd.to_datetime(
                ["2024-01-01 01:00", "2024-01-01 03:00", "2024-01-01 05:00"], utc=True
            ),
            "funding_interval_hours": [8, 8, 8],
            "funding_rate": [0.01, -0.005, 0.002],
        }
    )
    orders = pd.DataFrame(
        [
            {
                "symbol": "TEST_PERP",
                "date": entry_date,
                "type": "buy",
                "created": entry_date,
                "market_price": 100.0,
            },
            {
                "symbol": "TEST_PERP",
                "date": exit_date,
                "type": "sell",
                "created": exit_date,
                "market_price": 105.0,
            },
        ]
    )
    trade = pd.DataFrame(
        [
            {
                "type": "long",
                "symbol": "TEST_PERP",
                "entry_date": entry_date,
                "exit_date": exit_date,
                "entry": 100.0,
                "exit": 105.0,
                "shares": 2.0,
                "pnl": 100.0,
                "return_pct": 5.0,
                "agg_pnl": 100.0,
                "bars": 5,
                "pnl_per_bar": 20.0,
                "stop": None,
                "mae": 0.0,
                "mfe": 5.0,
                "uses_absolute_stops": False,
            }
        ]
    )
    cost = SimpleNamespace(
        currency="USDT",
        spread_bps=0.0,
        slippage_bps=0.0,
        commission_fraction=0.0,
        carry_fraction_per_day=0.0,
    )
    ledger = build_trades(
        SimpleNamespace(trades=trade, orders=orders),
        bars,
        run_id="run",
        fold_id="test",
        symbols=["TEST_PERP"],
        costs={"TEST_PERP": cost},
        multipliers={"TEST_PERP": 10.0},
        funding={"TEST_PERP": _rates(frame)},
    )
    expected_unit = 100.0 * 0.01 + 102.0 * (-0.005) + 104.0 * 0.002
    expected_funding = 2.0 * 10.0 * expected_unit
    row = ledger.iloc[0]
    assert row["funding"] == pytest.approx(expected_funding)
    assert row["net_pnl"] == pytest.approx(100.0 - expected_funding)
    stressed = net_after_stress(ledger, funding_multiplier=2.0)
    assert float(stressed.iloc[0]) == pytest.approx(100.0 - 2.0 * expected_funding)
    summary = summary_metrics(ledger, 1000.0)
    assert summary["funding"] == pytest.approx(expected_funding)
    assert summary["costs"] == pytest.approx(expected_funding)


def test_real_perpetual_funding_file_loads_when_present():
    path = funding_path("BTCUSDT_PERP")
    if not path.exists():
        pytest.skip("local perpetual funding dataset is not present")
    loaded = load_funding_for_symbols(["BTCUSDT_PERP"])
    assert len(loaded["BTCUSDT_PERP"]) > 0
