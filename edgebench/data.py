"""Loading the local Parquet bar store and preparing PyBroker input."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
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


def bar_quality_issues(
    frame: pd.DataFrame,
    *,
    time_column: str | None = None,
    now: pd.Timestamp | None = None,
) -> list[str]:
    """Return every schema, timestamp, and OHLC problem found in a bar frame."""
    required = {"open", "high", "low", "close"}
    missing = sorted(required.difference(frame.columns))
    if time_column is None:
        if "timestamp" in frame.columns:
            time_column = "timestamp"
        elif "date" in frame.columns:
            time_column = "date"
        else:
            missing.append("timestamp")
    elif time_column not in frame.columns:
        missing.append(time_column)
    if missing:
        return [f"missing: {', '.join(missing)}"]

    issues: list[str] = []
    timestamps = pd.to_datetime(frame[time_column], utc=True, errors="coerce")
    invalid = int(timestamps.isna().sum())
    if invalid:
        issues.append(f"{invalid} invalid timestamps")
    valid_timestamps = timestamps.dropna()
    if len(valid_timestamps) > 1 and not valid_timestamps.is_monotonic_increasing:
        issues.append("timestamps not sorted")
    duplicates = int(valid_timestamps.duplicated().sum())
    if duplicates:
        issues.append(f"{duplicates} duplicate timestamps")
    current = now if now is not None else pd.Timestamp.now(tz="UTC")
    if current.tzinfo is None:
        current = current.tz_localize("UTC")
    else:
        current = current.tz_convert("UTC")
    future = int((valid_timestamps > current + pd.Timedelta(days=1)).sum())
    if future:
        issues.append(f"{future} future timestamps")

    ohlc = frame[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
    if ohlc.isna().any().any():
        issues.append("NaN prices")
    if (ohlc <= 0).any().any():
        issues.append("non-positive prices")
    if (ohlc["high"] < ohlc["low"]).any():
        issues.append("high below low")
    if (ohlc["high"] < ohlc[["open", "close"]].max(axis=1)).any():
        issues.append("high below open/close")
    if (ohlc["low"] > ohlc[["open", "close"]].min(axis=1)).any():
        issues.append("low above open/close")
    if "volume" in frame.columns:
        volume = pd.to_numeric(frame["volume"], errors="coerce")
        if (volume < 0).any():
            issues.append("negative volume")
    return issues


_HEALTH_COLUMNS = ("timestamp", "open", "high", "low", "close", "volume")
_HEALTH_REQUIRED = {"timestamp", "open", "high", "low", "close"}


def _health_double(column: pa.ChunkedArray) -> pa.ChunkedArray:
    if pa.types.is_float64(column.type):
        return column
    try:
        return column.cast(pa.float64(), safe=False)
    except (pa.ArrowInvalid, pa.ArrowNotImplementedError, pa.ArrowTypeError):
        return pa.chunked_array([pa.nulls(len(column), pa.float64())])


def _any_true(value: Any) -> bool:
    return bool(pc.any(value).as_py())


def dataset_health(path: str | Path) -> dict[str, Any]:
    """Check one Parquet bar file with pyarrow compute, reading only needed columns."""
    file_path = Path(path)
    try:
        parquet = pq.ParquetFile(file_path)
        schema_names = set(parquet.schema_arrow.names)
        columns = [name for name in _HEALTH_COLUMNS if name in schema_names]
        table = parquet.read(columns=columns)
    except Exception as exc:  # noqa: BLE001 - surface the actual file problem
        return {
            "healthy": False,
            "issues": f"{type(exc).__name__}: {exc}",
            "start": "",
            "end": "",
            "rows": 0,
        }
    missing = sorted(_HEALTH_REQUIRED.difference(schema_names))
    if missing:
        return {
            "healthy": False,
            "issues": "missing: " + ", ".join(missing),
            "start": "",
            "end": "",
            "rows": 0,
        }
    issues: list[str] = []
    start_text = ""
    end_text = ""
    timestamps = table.column("timestamp")
    try:
        if not pa.types.is_timestamp(timestamps.type):
            timestamps = pc.cast(timestamps, pa.timestamp("ns", tz="UTC"))
        else:
            timestamps = pc.cast(timestamps, pa.timestamp("ns", tz="UTC"))
        ns_values = pc.cast(timestamps, pa.int64(), safe=False)
    except (pa.ArrowInvalid, pa.ArrowNotImplementedError, pa.ArrowTypeError):
        issues.append("invalid timestamps")
    else:
        invalid = int(ns_values.null_count)
        if invalid:
            issues.append(f"{invalid} invalid timestamps")
        valid_ns = ns_values.drop_null().to_numpy(zero_copy_only=False).astype(np.int64, copy=False)
        if valid_ns.size:
            start_text = str(pd.Timestamp(int(valid_ns.min()), tz="UTC"))
            end_text = str(pd.Timestamp(int(valid_ns.max()), tz="UTC"))
            if valid_ns.size > 1:
                deltas = np.diff(valid_ns)
                if np.any(deltas < 0):
                    issues.append("timestamps not sorted")
                duplicates = int(np.count_nonzero(deltas == 0))
                if duplicates:
                    issues.append(f"{duplicates} duplicate timestamps")
            now_ns = int(pd.Timestamp.now(tz="UTC").value)
            future = int(np.count_nonzero(valid_ns > now_ns + 86_400 * 10**9))
            if future:
                issues.append(f"{future} future timestamps")

    prices = {name: _health_double(table.column(name)) for name in ("open", "high", "low", "close")}
    if any(column.null_count or _any_true(pc.is_nan(column)) for column in prices.values()):
        issues.append("NaN prices")
    if any(_any_true(pc.less_equal(column, 0)) for column in prices.values()):
        issues.append("non-positive prices")
    high = prices["high"]
    low = prices["low"]
    if _any_true(pc.less(high, low)):
        issues.append("high below low")
    if _any_true(pc.less(high, pc.max_element_wise(prices["open"], prices["close"]))):
        issues.append("high below open/close")
    if _any_true(pc.greater(low, pc.min_element_wise(prices["open"], prices["close"]))):
        issues.append("low above open/close")
    if "volume" in columns and _any_true(pc.less(_health_double(table.column("volume")), 0)):
        issues.append("negative volume")
    return {
        "healthy": not issues,
        "issues": "; ".join(issues),
        "start": start_text,
        "end": end_text,
        "rows": table.num_rows,
    }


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
    issues = bar_quality_issues(frame, time_column="date")
    if issues:
        raise DataError(f"{path.name}: {'; '.join(issues)}")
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
    found: set[str] = set()
    for path in directory.glob("*.parquet"):
        file_symbol, separator, slug = path.stem.rpartition("_")
        if not separator or file_symbol != symbol:
            continue
        if slug in wanted:
            found.add(wanted[slug])
    return sorted(
        found, key=lambda tf: ("1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M").index(tf)
    )
