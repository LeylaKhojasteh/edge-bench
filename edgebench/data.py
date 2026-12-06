"""Loading the local Parquet bar store and preparing PyBroker input."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from pybroker.data import DataSource

from edgebench.config import (
    PROJECT_ROOT,
    PYBROKER_TIMEFRAMES,
    bars_path,
    timeframe_slug,
)

PROJECT_BY_PYBROKER = {value: key for key, value in PYBROKER_TIMEFRAMES.items()}
PROJECT_BY_FORMATTED = {
    "1min": "1m",
    "5min": "5m",
    "15min": "15m",
    "30min": "30m",
    "1hour": "1h",
    "4hour": "4h",
    "1day": "1d",
    "1week": "1w",
    "30day": "1M",
}


class DataError(RuntimeError):
    """Raised when a local bar dataset cannot be used."""


class ParquetDataSource(DataSource):
    """PyBroker DataSource backed by the local Parquet bar store."""

    def __init__(self, root: Path = PROJECT_ROOT) -> None:
        super().__init__()
        self.root = Path(root)

    def _fetch_data(self, symbols, start_date, end_date, timeframe, adjust):
        project_timeframe = PROJECT_BY_FORMATTED.get(
            str(timeframe),
            PROJECT_BY_PYBROKER.get(str(timeframe), str(timeframe)),
        )
        frames = []
        for symbol in sorted(symbols):
            path = bars_path(symbol, project_timeframe, self.root)
            if not path.exists():
                raise DataError(f"Missing bar dataset: {path}")
            frame = pd.read_parquet(path).copy()
            frame["date"] = pd.to_datetime(frame["timestamp"], utc=True).dt.tz_localize(None)
            frame["symbol"] = symbol
            mask = (frame["date"] >= pd.Timestamp(start_date)) & (
                frame["date"] <= pd.Timestamp(end_date)
            )
            frames.append(frame.loc[mask])
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, ignore_index=True)


@dataclass(frozen=True)
class BarSet:
    symbol: str
    timeframe: str
    frame: pd.DataFrame
    path: Path
    sha256: str

    @property
    def start(self) -> pd.Timestamp:
        return self.frame["date"].iloc[0]

    @property
    def end(self) -> pd.Timestamp:
        return self.frame["date"].iloc[-1]

    def pybroker_frame(self) -> pd.DataFrame:
        """Return the frame in PyBroker's required column layout."""
        columns = ["symbol", "date", "open", "high", "low", "close"]
        frame = self.frame.copy()
        if "volume" in frame.columns:
            columns.append("volume")
        return frame[columns].reset_index(drop=True)


@dataclass(frozen=True)
class BarPanel:
    symbols: tuple[str, ...]
    timeframe: str
    frame: pd.DataFrame
    parts: dict[str, BarSet]

    @property
    def start(self) -> pd.Timestamp:
        return self.frame["date"].min()

    @property
    def end(self) -> pd.Timestamp:
        return self.frame["date"].max()

    @property
    def data_hashes(self) -> dict[str, str]:
        return {symbol: part.sha256 for symbol, part in self.parts.items()}

    def pybroker_frame(self) -> pd.DataFrame:
        columns = ["symbol", "date", "open", "high", "low", "close"]
        if "volume" in self.frame.columns:
            columns.append("volume")
        return self.frame[columns].reset_index(drop=True)


def _normalise_bound(value: Any) -> pd.Timestamp | None:
    if value is None:
        return None
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert("UTC").tz_localize(None)
    return stamp


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_bars(
    symbol: str,
    timeframe: str,
    *,
    start: Any = None,
    end: Any = None,
    root: Path = PROJECT_ROOT,
) -> BarSet:
    path = bars_path(symbol, timeframe, root)
    if not path.exists():
        raise DataError(f"Missing bar dataset: {path}")

    required = {"timestamp", "open", "high", "low", "close"}
    source = ParquetDataSource(root)
    start_stamp = _normalise_bound(start) or pd.Timestamp("1900-01-01")
    end_stamp = _normalise_bound(end) or pd.Timestamp("2100-01-01")
    frame = source.query(
        symbol,
        start_stamp,
        end_stamp,
        timeframe=PYBROKER_TIMEFRAMES[timeframe],
    )
    if frame.empty:
        raise DataError(f"No bars for {symbol} {timeframe} in the requested range")
    if "volume" not in frame.columns:
        frame["volume"] = 0.0
    missing = required.difference(
        {"timestamp", "open", "high", "low", "close"}
        if "timestamp" in frame.columns
        else {"open", "high", "low", "close"}
    )
    if missing:
        raise DataError(f"{path.name} is missing columns: {sorted(missing)}")
    frame = frame.sort_values("date").reset_index(drop=True)

    if frame.empty:
        raise DataError(f"No bars for {symbol} {timeframe} in the requested range")
    if frame["date"].duplicated().any():
        raise DataError(f"Duplicate timestamps in {path.name}")
    if not frame["date"].is_monotonic_increasing:
        raise DataError(f"Timestamps are not chronological in {path.name}")
    if (frame[["open", "high", "low", "close"]] <= 0).any().any():
        raise DataError(f"Non-positive prices in {path.name}")
    if (frame["high"] < frame["low"]).any():
        raise DataError(f"High is below low in {path.name}")

    frame = frame[["symbol", "date", "open", "high", "low", "close", "volume"]].reset_index(
        drop=True
    )
    return BarSet(
        symbol=symbol,
        timeframe=timeframe,
        frame=frame,
        path=path,
        sha256=file_sha256(path),
    )


def load_panel(
    symbols: Iterable[str],
    timeframe: str,
    *,
    start: Any = None,
    end: Any = None,
    root: Path = PROJECT_ROOT,
) -> BarPanel:
    unique = tuple(dict.fromkeys(str(symbol) for symbol in symbols))
    if not unique:
        raise DataError("At least one symbol is required")
    parts = {
        symbol: load_bars(symbol, timeframe, start=start, end=end, root=root) for symbol in unique
    }
    frame = pd.concat([part.frame for part in parts.values()], ignore_index=True)
    frame = frame.sort_values(["date", "symbol"]).reset_index(drop=True)
    return BarPanel(
        symbols=unique,
        timeframe=timeframe,
        frame=frame,
        parts=parts,
    )


def list_datasets(root: Path = PROJECT_ROOT) -> list[dict[str, Any]]:
    directory = Path(root) / "data" / "bars"
    rows: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.parquet")):
        stem = path.stem
        if "_" not in stem:
            continue
        symbol, slug = stem.rsplit("_", 1)
        rows.append(
            {
                "symbol": symbol,
                "timeframe": slug,
                "path": str(path),
                "bytes": path.stat().st_size,
            }
        )
    return rows


def available_symbols(root: Path = PROJECT_ROOT) -> list[str]:
    directory = Path(root) / "data" / "bars"
    symbols = set()
    for path in directory.glob("*.parquet"):
        if "_" in path.stem:
            symbols.add(path.stem.rsplit("_", 1)[0])
    return sorted(symbols)


def available_timeframes(symbol: str, root: Path = PROJECT_ROOT) -> list[str]:
    directory = Path(root) / "data" / "bars"
    wanted = {
        timeframe_slug(tf): tf for tf in ("1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M")
    }
    found = []
    for path in directory.glob(f"{symbol}_*.parquet"):
        slug = path.stem.rsplit("_", 1)[1]
        if slug in wanted:
            found.append(wanted[slug])
    return sorted(
        found, key=lambda tf: ("1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M").index(tf)
    )
