"""Loading the local Parquet bar store and preparing PyBroker input."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from edgebench.config import PROJECT_ROOT, bars_path, timeframe_slug


class DataError(RuntimeError):
    """Raised when a local bar dataset cannot be used."""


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

    frame = pd.read_parquet(path)
    required = {"timestamp", "open", "high", "low", "close"}
    missing = required.difference(frame.columns)
    if missing:
        raise DataError(f"{path.name} is missing columns: {sorted(missing)}")

    frame = frame.copy()
    frame["date"] = pd.to_datetime(frame["timestamp"], utc=True).dt.tz_localize(None)
    if "volume" not in frame.columns:
        frame["volume"] = 0.0
    frame["symbol"] = symbol

    start_stamp = _normalise_bound(start)
    end_stamp = _normalise_bound(end)
    if start_stamp is not None:
        frame = frame[frame["date"] >= start_stamp]
    if end_stamp is not None:
        frame = frame[frame["date"] <= end_stamp]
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
