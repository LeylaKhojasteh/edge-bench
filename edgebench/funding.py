"""Funding schedule loading and per-trade funding cost calculation."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from edgebench.config import PROJECT_ROOT


class FundingError(RuntimeError):
    """Raised when a perpetual funding dataset cannot be used."""


def is_perpetual(symbol: str) -> bool:
    return str(symbol).upper().endswith("_PERP")


def funding_path(symbol: str, root: Path = PROJECT_ROOT) -> Path:
    return Path(root) / "data" / "funding" / f"{symbol}_funding.parquet"


@dataclass(frozen=True)
class FundingRates:
    symbol: str
    times: np.ndarray
    rates: np.ndarray
    intervals_hours: np.ndarray
    path: Path | None = None

    def __len__(self) -> int:
        return int(len(self.times))

    @classmethod
    def from_frame(
        cls,
        symbol: str,
        frame: pd.DataFrame,
        *,
        path: Path | None = None,
        source: str | None = None,
    ) -> FundingRates:
        label = source or (str(path) if path is not None else symbol)
        required = {"funding_time", "funding_interval_hours", "funding_rate"}
        missing = sorted(required.difference(frame.columns))
        if missing:
            raise FundingError(f"{label} is missing columns: {', '.join(missing)}")
        if frame.empty:
            raise FundingError(f"{label} has no funding rows")
        times = pd.to_datetime(frame["funding_time"], utc=True, errors="coerce")
        if times.isna().any():
            raise FundingError(f"{label} has {int(times.isna().sum())} invalid funding timestamps")
        if not times.is_monotonic_increasing:
            raise FundingError(f"{label} funding timestamps are not sorted")
        duplicates = int(times.duplicated().sum())
        if duplicates:
            raise FundingError(f"{label} has {duplicates} duplicate funding timestamps")
        intervals = pd.to_numeric(frame["funding_interval_hours"], errors="coerce")
        rates = pd.to_numeric(frame["funding_rate"], errors="coerce")
        if intervals.isna().any() or not np.isfinite(intervals.to_numpy(dtype=float)).all():
            raise FundingError(f"{label} has invalid funding_interval_hours")
        if (intervals.to_numpy(dtype=float) <= 0).any():
            raise FundingError(f"{label} funding_interval_hours must be positive")
        if rates.isna().any() or not np.isfinite(rates.to_numpy(dtype=float)).all():
            raise FundingError(f"{label} has invalid funding_rate")
        return cls(
            symbol=symbol,
            times=times.dt.tz_convert(None).to_numpy(dtype="datetime64[ns]"),
            rates=rates.to_numpy(dtype=float),
            intervals_hours=intervals.to_numpy(dtype=float),
            path=path,
        )


def load_funding_rates(symbol: str, root: Path = PROJECT_ROOT) -> FundingRates:
    path = funding_path(symbol, root)
    if not path.exists():
        raise FundingError(f"Missing funding dataset for {symbol}: {path}")
    try:
        frame = pd.read_parquet(path)
    except Exception as exc:  # noqa: BLE001 - surface the actual file problem
        raise FundingError(f"Could not read funding dataset {path}: {exc}") from exc
    return FundingRates.from_frame(symbol, frame, path=path)


def load_funding_for_symbols(
    symbols: Iterable[str], root: Path = PROJECT_ROOT
) -> dict[str, FundingRates]:
    """Load funding schedules for perpetual symbols; spot and other symbols stay empty."""
    loaded: dict[str, FundingRates] = {}
    for symbol in dict.fromkeys(str(item) for item in symbols):
        path = funding_path(symbol, root)
        if is_perpetual(symbol) or path.exists():
            loaded[symbol] = load_funding_rates(symbol, root)
    return loaded


@dataclass(frozen=True)
class FundingSeries:
    symbol: str
    times: np.ndarray
    cumulative_unit_cost: np.ndarray

    def cost(
        self,
        *,
        entry_time: Any,
        exit_time: Any,
        side: str,
        quantity: float,
        multiplier: float,
    ) -> float:
        if len(self.times) == 0 or quantity <= 0 or multiplier <= 0:
            return 0.0
        entry = _naive_timestamp(entry_time)
        exit_ = _naive_timestamp(exit_time)
        if exit_ <= entry:
            return 0.0
        start = int(np.searchsorted(self.times, np.datetime64(entry), side="right"))
        end = int(np.searchsorted(self.times, np.datetime64(exit_), side="right"))
        if end <= start:
            return 0.0
        unit_cost = float(self.cumulative_unit_cost[end] - self.cumulative_unit_cost[start])
        sign = -1.0 if str(side).strip().lower() == "short" else 1.0
        return float(sign * quantity * multiplier * unit_cost)


def _naive_timestamp(value: Any) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert("UTC").tz_localize(None)
    return stamp


def _bar_interval(bar_dates: np.ndarray) -> np.timedelta64:
    if len(bar_dates) < 2:
        return np.timedelta64(0, "ns")
    deltas = np.diff(bar_dates)
    positive = deltas[deltas > np.timedelta64(0, "ns")]
    if len(positive) == 0:
        return np.timedelta64(0, "ns")
    return np.median(positive)


def prepare_funding_series(
    rates: FundingRates,
    bars: pd.DataFrame,
    *,
    symbol: str | None = None,
) -> FundingSeries:
    """Attach bar prices to funding events using only completed bars.

    Funding at time T uses the close of the latest bar whose close time is at
    or before T. With bar-start timestamps this excludes the bar that starts
    after T and avoids look-ahead on daily or coarse bars.
    """
    subset = bars
    if symbol is not None and "symbol" in bars.columns:
        subset = bars[bars["symbol"].astype(str) == symbol]
    subset = subset.sort_values("date")
    date_values = pd.to_datetime(subset["date"])
    if getattr(date_values.dt, "tz", None) is not None:
        date_values = date_values.dt.tz_convert("UTC").dt.tz_localize(None)
    bar_dates = date_values.to_numpy(dtype="datetime64[ns]")
    bar_closes = pd.to_numeric(subset["close"], errors="coerce").to_numpy(dtype=float)
    bar_opens = pd.to_numeric(subset["open"], errors="coerce").to_numpy(dtype=float)
    if len(bar_dates) == 0:
        return FundingSeries(
            symbol=rates.symbol,
            times=rates.times,
            cumulative_unit_cost=np.zeros(len(rates.times) + 1, dtype=float),
        )
    interval = _bar_interval(bar_dates)
    ready_times = rates.times - interval
    indices = np.searchsorted(bar_dates, ready_times, side="right") - 1
    fallback = float(bar_opens[0]) if np.isfinite(bar_opens[0]) else 0.0
    prices = np.full(len(rates.times), fallback, dtype=float)
    valid = indices >= 0
    if valid.any():
        prices[valid] = bar_closes[indices[valid]]
    prices = np.where(np.isfinite(prices), prices, 0.0)
    unit_cost = prices * rates.rates
    cumulative = np.concatenate(([0.0], np.cumsum(unit_cost, dtype=float)))
    return FundingSeries(
        symbol=rates.symbol,
        times=rates.times,
        cumulative_unit_cost=cumulative,
    )
