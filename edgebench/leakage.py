"""Causality checks that catch look-ahead bias before results are trusted."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd
from pybroker.indicator import IntervalBoundIndicator

from edgebench.strategies import StrategySpec


class LeakageError(RuntimeError):
    """Raised when a strategy or indicator depends on future information."""


def _default_cutoffs(length: int) -> list[int]:
    if length < 4:
        return []
    candidates = {max(2, length // 2), max(2, (3 * length) // 4), length - 1}
    return sorted(cutoff for cutoff in candidates if 2 <= cutoff < length)


def _indicator_name(entry: Any) -> str:
    name = getattr(entry, "name", None)
    if name is None and hasattr(entry, "indicator"):
        name = getattr(entry.indicator, "name", None)
    return str(name or type(entry).__name__)


def _unwrap_indicator(entry: Any) -> Any:
    if hasattr(entry, "indicator"):
        return entry.indicator
    return entry


def _mismatch_details(
    expected: np.ndarray,
    actual: np.ndarray,
    *,
    cutoff: int,
) -> tuple[int, int | None, float | None]:
    prefix = expected[:cutoff]
    if prefix.shape != actual.shape:
        return int(max(len(prefix), len(actual))), None, None
    mismatched = ~np.isclose(prefix, actual, rtol=1e-7, atol=1e-10, equal_nan=True)
    count = int(mismatched.sum())
    if not count:
        return 0, None, None
    index = int(np.flatnonzero(mismatched)[0])
    a = float(prefix[index])
    b = float(actual[index])
    diff = abs(a - b) if np.isfinite(a) and np.isfinite(b) else None
    return count, index, diff


def audit_indicator_causality(
    spec: StrategySpec,
    bars: pd.DataFrame,
    *,
    params: Mapping[str, Any] | None = None,
    cutoffs: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Compare indicator values on full data and prefixes truncated in time.

    A causal indicator must produce identical values up to the cutoff whether
    or not later bars exist. Any difference means future bars influenced the
    past and the strategy is not admissible for a verdict.
    """
    if bars.empty:
        return {
            "status": "passed",
            "checks": [],
            "issues": [],
            "checked_indicators": 0,
        }
    internal = spec.internal_params(dict(params) if params else None)
    symbols = list(dict.fromkeys(str(symbol) for symbol in bars["symbol"]))
    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    for symbol in symbols:
        symbol_frame = (
            bars[bars["symbol"].astype(str) == symbol].sort_values("date").reset_index(drop=True)
        )
        length = len(symbol_frame)
        symbol_cutoffs = (
            [int(value) for value in cutoffs] if cutoffs is not None else _default_cutoffs(length)
        )
        symbol_cutoffs = sorted({value for value in symbol_cutoffs if 2 <= value <= length - 1})
        if not symbol_cutoffs:
            issues.append(f"{symbol}: not enough bars to audit causality")
            continue
        dates = symbol_frame["date"].to_numpy()
        for entry in spec.indicators:
            name = _indicator_name(entry)
            check: dict[str, Any] = {
                "indicator": name,
                "symbol": symbol,
                "cutoffs": symbol_cutoffs,
                "passed": True,
                "issues": [],
            }
            if isinstance(entry, IntervalBoundIndicator):
                message = (
                    f"{name} ({symbol}): interval-bound indicators are not supported "
                    "by the causality audit"
                )
                check["passed"] = False
                check["issues"].append(message)
                issues.append(message)
                checks.append(check)
                continue
            indicator = _unwrap_indicator(entry)
            try:
                full = np.asarray(
                    indicator(symbol_frame, hyperparams=internal), dtype=float
                ).reshape(-1)
            except Exception as exc:  # noqa: BLE001 - surface indicator failure as audit issue
                message = f"{name} ({symbol}): could not evaluate indicator: {exc}"
                check["passed"] = False
                check["issues"].append(message)
                issues.append(message)
                checks.append(check)
                continue
            if len(full) != length:
                message = (
                    f"{name} ({symbol}): indicator returned {len(full)} values for {length} bars"
                )
                check["passed"] = False
                check["issues"].append(message)
                issues.append(message)
                checks.append(check)
                continue
            for cutoff in symbol_cutoffs:
                prefix_frame = symbol_frame.iloc[:cutoff].reset_index(drop=True)
                try:
                    actual = np.asarray(
                        indicator(prefix_frame, hyperparams=internal), dtype=float
                    ).reshape(-1)
                except Exception as exc:  # noqa: BLE001
                    message = f"{name} ({symbol}): failed on {cutoff}-bar prefix: {exc}"
                    check["passed"] = False
                    check["issues"].append(message)
                    issues.append(message)
                    continue
                count, index, diff = _mismatch_details(full, actual, cutoff=cutoff)
                if count:
                    at = (
                        pd.Timestamp(dates[index]).isoformat()
                        if index is not None and index < len(dates)
                        else "unknown"
                    )
                    detail = f"max diff {diff:.6g}" if diff is not None else "value mismatch"
                    message = (
                        f"{name} ({symbol}): look-ahead detected at {at} "
                        f"({count} mismatched values on {cutoff}-bar prefix, {detail})"
                    )
                    check["passed"] = False
                    check["issues"].append(message)
                    issues.append(message)
            checks.append(check)
    return {
        "status": "passed" if not issues else "failed",
        "checks": checks,
        "issues": issues,
        "checked_indicators": sum(1 for _ in spec.indicators),
    }


def audit_strategy_causality(
    spec: StrategySpec,
    bars: pd.DataFrame,
    *,
    params: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Alias for indicator causality audit used by research jobs."""
    return audit_indicator_causality(spec, bars, params=params)


def require_causal_strategy(
    spec: StrategySpec,
    bars: pd.DataFrame,
    *,
    params: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return the audit report or raise when future information is detected."""
    report = audit_strategy_causality(spec, bars, params=params)
    if report["status"] != "passed":
        preview = "; ".join(report["issues"][:3])
        raise LeakageError(f"Look-ahead bias detected: {preview}")
    return report


def audit_trade_timing(trades: pd.DataFrame) -> dict[str, Any]:
    """Verify that entries never fill at or before their signal bar."""
    if trades.empty:
        return {"status": "passed", "issues": [], "checked_trades": 0}
    issues: list[str] = []
    checked = 0
    if {"signal_time", "fill_time"}.issubset(trades.columns):
        signal = pd.to_datetime(trades["signal_time"], utc=True, errors="coerce")
        fill = pd.to_datetime(trades["fill_time"], utc=True, errors="coerce")
        invalid = int((signal.isna() | fill.isna()).sum())
        if invalid:
            issues.append(f"{invalid} trades have missing entry signal/fill timestamps")
        bad_entry = fill <= signal
        checked = int((~bad_entry & signal.notna() & fill.notna()).sum())
        for index in trades.index[bad_entry]:
            issues.append(
                "entry filled at or before its signal bar: "
                f"signal={signal.loc[index].isoformat()} "
                f"fill={fill.loc[index].isoformat()}"
            )
    if {"exit_signal_time", "exit_fill_time"}.issubset(trades.columns):
        exit_signal = pd.to_datetime(trades["exit_signal_time"], utc=True, errors="coerce")
        exit_fill = pd.to_datetime(trades["exit_fill_time"], utc=True, errors="coerce")
        bad_exit = exit_fill < exit_signal
        for index in trades.index[bad_exit]:
            issues.append(
                "exit filled before its signal bar: "
                f"signal={exit_signal.loc[index].isoformat()} "
                f"fill={exit_fill.loc[index].isoformat()}"
            )
    return {
        "status": "passed" if not issues else "failed",
        "issues": issues,
        "checked_trades": checked,
    }
