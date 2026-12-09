"""Chronological test folds, explicit safeguards, and a final verdict."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd
from pybroker import Strategy

from edgebench.config import TIMEFRAME_MINUTES
from edgebench.costs import CostModel
from edgebench.trades import net_after_stress, summary_metrics

STATUS_PAPER = "PAPER-TEST"
STATUS_REJECT = "REJECT"
STATUS_INCONCLUSIVE = "INCONCLUSIVE"


class ValidationError(RuntimeError):
    """Raised when a validation split or verdict cannot be produced."""


def split_test_folds(
    data: pd.DataFrame,
    *,
    training_fraction: float,
    test_folds: int,
) -> dict[str, Any]:
    if data.empty:
        raise ValidationError("Data is empty")
    if not 0.0 < training_fraction < 1.0:
        raise ValidationError("training_fraction must be between 0 and 1")
    if test_folds < 1:
        raise ValidationError("test_folds must be at least 1")

    strategy = Strategy(data, data["date"].min(), data["date"].max())
    try:
        window = next(
            strategy.walkforward_split(
                data,
                windows=1,
                lookahead=1,
                train_size=training_fraction,
            )
        )
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc

    train_dates = (
        pd.DatetimeIndex(pd.to_datetime(data.iloc[window.train_data]["date"]))
        .drop_duplicates()
        .sort_values()
    )
    test_dates = (
        pd.DatetimeIndex(pd.to_datetime(data.iloc[window.test_data]["date"]))
        .drop_duplicates()
        .sort_values()
    )
    if len(train_dates) < 1 or len(test_dates) < test_folds:
        raise ValidationError("The selected range is too short for the requested test folds")

    chunks = np.array_split(np.arange(len(test_dates)), test_folds)
    folds = []
    for index, chunk in enumerate(chunks, start=1):
        start = pd.Timestamp(test_dates[int(chunk[0])])
        end = pd.Timestamp(test_dates[int(chunk[-1])])
        folds.append(
            {
                "fold_id": f"test_{index}",
                "label": f"Test fold {index}",
                "start": start,
                "end": end,
                "bars": int(len(chunk)),
            }
        )
    return {
        "train_start": pd.Timestamp(train_dates[0]),
        "train_end": pd.Timestamp(train_dates[-1]),
        "test_start": pd.Timestamp(test_dates[0]),
        "test_end": pd.Timestamp(test_dates[-1]),
        "folds": folds,
    }


def walkforward_windows(
    data: pd.DataFrame,
    *,
    windows: int,
    training_fraction: float,
) -> list[dict[str, Any]]:
    if data.empty:
        raise ValidationError("Data is empty")
    strategy = Strategy(data, data["date"].min(), data["date"].max())
    rows: list[dict[str, Any]] = []
    try:
        splits = strategy.walkforward_split(
            data,
            windows=windows,
            lookahead=1,
            train_size=training_fraction,
        )
        for index, window in enumerate(splits, start=1):
            if len(window.test_data) == 0:
                continue
            train_dates = (
                pd.DatetimeIndex(pd.to_datetime(data.iloc[window.train_data]["date"]))
                .drop_duplicates()
                .sort_values()
            )
            test_dates = (
                pd.DatetimeIndex(pd.to_datetime(data.iloc[window.test_data]["date"]))
                .drop_duplicates()
                .sort_values()
            )
            if len(test_dates) == 0:
                continue
            rows.append(
                {
                    "window_id": f"window_{index}",
                    "train_start": (pd.Timestamp(train_dates[0]) if len(train_dates) else None),
                    "train_end": (pd.Timestamp(train_dates[-1]) if len(train_dates) else None),
                    "start": pd.Timestamp(test_dates[0]),
                    "end": pd.Timestamp(test_dates[-1]),
                    "bars": int(len(test_dates)),
                }
            )
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return rows


def _max_gap_hours(bars: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float | None:
    window = bars[(bars["date"] >= start) & (bars["date"] <= end)]
    if len(window) < 2:
        return None
    gaps = window["date"].diff().dt.total_seconds().dropna()
    return float(gaps.max() / 3600.0) if len(gaps) else None


def _fold_stats(
    trades: pd.DataFrame,
    bars: pd.DataFrame,
    fold: Mapping[str, Any],
    stress: Mapping[str, Any],
    initial_cash: float,
) -> dict[str, Any]:
    subset = trades[
        (pd.to_datetime(trades["fill_time"]) >= fold["start"])
        & (pd.to_datetime(trades["fill_time"]) <= fold["end"])
    ].copy()
    base = summary_metrics(subset, initial_cash)
    stressed_trades = subset.copy()
    stressed_trades["net_pnl"] = net_after_stress(
        subset,
        spread_multiplier=float(stress.get("spread_multiplier", 2.0)),
        slippage_multiplier=float(stress.get("slippage_multiplier", 2.0)),
        commission_multiplier=float(stress.get("commission_multiplier", 1.0)),
        carry_multiplier=float(stress.get("carry_multiplier", 1.0)),
    )
    stressed = summary_metrics(stressed_trades, initial_cash)
    return {
        "fold_id": fold["fold_id"],
        "label": fold["label"],
        "start": fold["start"].isoformat(),
        "end": fold["end"].isoformat(),
        "bars": fold["bars"],
        "trades": base["trades"],
        "net_pnl": base["net_pnl"],
        "expectancy": base["expectancy"],
        "stressed_net_pnl": stressed["net_pnl"],
        "stressed_expectancy": stressed["expectancy"],
        "positive": bool(base["net_pnl"] > 0) if base["trades"] else False,
        "active_days": base["active_days"],
        "largest_day_share": base["largest_day_share"],
        "dominant_trade_share": base["dominant_trade_share"],
        "max_drawdown": base["max_drawdown"],
        "max_drawdown_pct": base["max_drawdown_pct"],
        "max_gap_hours": _max_gap_hours(bars, fold["start"], fold["end"]),
    }


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def decide(
    *,
    fold_rows: Sequence[Mapping[str, Any]],
    pooled: Mapping[str, Any],
    stressed_pooled: Mapping[str, Any],
    model: CostModel,
    settings: Mapping[str, Any],
    timeframe: str,
    max_tolerable_loss: float,
) -> dict[str, Any]:
    rules = settings["validation"]
    min_trades = int(rules["min_trades_per_test_fold"])
    min_positive = int(rules["min_positive_test_folds"])
    min_active_days = int(rules["min_active_days"])
    max_day_share = float(rules["max_single_day_share"])
    max_trade_share = float(rules["max_single_trade_profit_share"])
    max_gap = float(rules["max_unexplained_gap_hours"])
    minutes = TIMEFRAME_MINUTES.get(timeframe)
    timeframe_hours = 744.0 if minutes is None else minutes / 60.0
    effective_gap = max(max_gap, timeframe_hours * 1.5)

    sample_ok = all(int(row["trades"]) >= min_trades for row in fold_rows)
    positive_folds = sum(1 for row in fold_rows if row.get("positive"))
    max_gap_seen = max([float(row.get("max_gap_hours") or 0.0) for row in fold_rows] or [0.0])
    coverage_ok = max_gap_seen <= effective_gap
    active_days = int(pooled.get("active_days") or 0)
    day_share = float(pooled.get("largest_day_share") or 0.0)
    trade_share = float(pooled.get("dominant_trade_share") or 0.0)
    concentration_ok = (
        active_days >= min_active_days
        and day_share <= max_day_share
        and trade_share <= max_trade_share
    )
    costs_complete = model.complete
    drawdown = float(pooled.get("max_drawdown") or 0.0)
    loss_ok = drawdown <= max_tolerable_loss
    base_ok = float(pooled.get("expectancy") or 0.0) > 0
    stressed_ok = float(stressed_pooled.get("expectancy") or 0.0) > 0

    loss_pct = rules.get("max_tolerable_loss_pct")
    loss_suffix = (
        f" ({_fmt(float(loss_pct) * 100.0, 0)}% of capital)" if loss_pct is not None else ""
    )
    admissibility = {
        "cost inputs complete": costs_complete,
        "samples adequate": sample_ok,
        "coverage adequate": coverage_ok,
        "concentration acceptable": concentration_ok,
    }
    economic = {
        "pooled base expectancy > 0": base_ok,
        "pooled stressed expectancy > 0": stressed_ok,
        f"at least {min_positive} positive test folds": positive_folds >= min_positive,
        f"max equity drawdown <= {_fmt(max_tolerable_loss)} {model.currency}{loss_suffix}": loss_ok,
    }
    failed_admissibility = [name for name, passed in admissibility.items() if not passed]
    failed_economic = [name for name, passed in economic.items() if not passed]

    reasons: list[str] = []
    if not costs_complete:
        reasons.append(f"Missing material cost inputs: {', '.join(model.missing_material)}.")
    if not sample_ok:
        reasons.append(
            f"Each test fold needs {min_trades} trades; observed "
            f"{[row['trades'] for row in fold_rows]}."
        )
    if not coverage_ok:
        reasons.append(
            f"Largest test-window gap {max_gap_seen:.1f}h exceeds the limit {effective_gap:.1f}h."
        )
    if not concentration_ok:
        reasons.append(
            f"Concentration guard failed: {active_days} active days, "
            f"largest day {_fmt(day_share * 100, 1)}%, best trade {_fmt(trade_share * 100, 1)}%."
        )
    if base_ok is False:
        reasons.append(
            f"Pooled test expectancy is {_fmt(pooled.get('expectancy'))} {model.currency}."
        )
    if stressed_ok is False:
        reasons.append("Pooled test expectancy is not positive under stressed costs.")
    if positive_folds < min_positive:
        reasons.append(f"Only {positive_folds} of {len(fold_rows)} test folds are positive.")
    if not loss_ok:
        reasons.append(
            f"Max equity drawdown {_fmt(drawdown)} {model.currency} exceeds the declared "
            f"loss limit {_fmt(max_tolerable_loss)} {model.currency}{loss_suffix}."
        )

    if failed_admissibility:
        status = STATUS_INCONCLUSIVE
        summary = "The evidence is not admissible for a decision yet; see the failed safeguards."
    elif failed_economic:
        status = STATUS_REJECT
        summary = "The evidence is admissible and the setup fails an economic or loss criterion."
    else:
        status = STATUS_PAPER
        summary = (
            "Admissible. Pooled chronological test expectancy is positive "
            "under base and stressed costs."
        )

    return {
        "status": status,
        "summary": summary,
        "reasons": reasons,
        "failed": [*failed_admissibility, *failed_economic],
        "criteria": {**admissibility, **economic},
        "positive_folds": positive_folds,
        "test_folds": len(fold_rows),
        "max_tolerable_loss": max_tolerable_loss,
        "max_tolerable_loss_pct": loss_pct,
        "acceptance": {
            "min_trades_per_test_fold": min_trades,
            "min_positive_test_folds": min_positive,
            "min_active_days": min_active_days,
            "max_single_day_share": max_day_share,
            "max_single_trade_profit_share": max_trade_share,
            "max_unexplained_gap_hours": effective_gap,
            "max_tolerable_loss_pct": loss_pct,
            "require_complete_costs": True,
            "require_positive_base": True,
            "require_positive_stressed": True,
        },
    }


def validate_trades(
    trades: pd.DataFrame,
    bars: pd.DataFrame,
    *,
    split: Mapping[str, Any],
    model: CostModel,
    settings: Mapping[str, Any],
    timeframe: str,
    max_tolerable_loss: float,
    max_drawdown_pct: float | None = None,
) -> dict[str, Any]:
    stress = settings["validation"]["cost_stress"]
    initial_cash = float(settings["sizing"]["initial_cash"])
    fold_rows = [_fold_stats(trades, bars, fold, stress, initial_cash) for fold in split["folds"]]
    test_trades = trades[
        (pd.to_datetime(trades["fill_time"]) >= split["test_start"])
        & (pd.to_datetime(trades["fill_time"]) <= split["test_end"])
    ].copy()
    pooled = summary_metrics(test_trades, initial_cash)
    if max_drawdown_pct is not None:
        pooled["max_drawdown_pct"] = float(max_drawdown_pct)
        pooled["max_drawdown"] = initial_cash * float(max_drawdown_pct) / 100.0
    stressed_trades = test_trades.copy()
    stressed_trades["net_pnl"] = net_after_stress(
        test_trades,
        spread_multiplier=float(stress.get("spread_multiplier", 2.0)),
        slippage_multiplier=float(stress.get("slippage_multiplier", 2.0)),
        commission_multiplier=float(stress.get("commission_multiplier", 1.0)),
        carry_multiplier=float(stress.get("carry_multiplier", 1.0)),
    )
    stressed_pooled = summary_metrics(stressed_trades, initial_cash)
    verdict = decide(
        fold_rows=fold_rows,
        pooled=pooled,
        stressed_pooled=stressed_pooled,
        model=model,
        settings=settings,
        timeframe=timeframe,
        max_tolerable_loss=max_tolerable_loss,
    )
    return {
        "protocol": {
            "training_fraction": float(settings["validation"]["training_fraction"]),
            "test_folds": int(settings["validation"]["test_folds"]),
            "range": {
                "start": split["test_start"].isoformat(),
                "end": split["test_end"].isoformat(),
            },
            "training": {
                "start": split["train_start"].isoformat(),
                "end": split["train_end"].isoformat(),
            },
            "fold_boundaries": [
                {
                    "fold_id": fold["fold_id"],
                    "start": fold["start"].isoformat(),
                    "end": fold["end"].isoformat(),
                    "bars": fold["bars"],
                }
                for fold in split["folds"]
            ],
            "note": "Fold membership is assigned by entry fill time.",
        },
        "folds": fold_rows,
        "pooled_test": pooled,
        "stressed_pooled_test": stressed_pooled,
        "cost_stress": {
            "multipliers": dict(stress),
            "base": model.to_dict(),
            "stressed": model.stressed(
                spread_multiplier=float(stress.get("spread_multiplier", 2.0)),
                slippage_multiplier=float(stress.get("slippage_multiplier", 2.0)),
                commission_multiplier=float(stress.get("commission_multiplier", 1.0)),
                carry_multiplier=float(stress.get("carry_multiplier", 1.0)),
            ).to_dict(),
        },
        "verdict": verdict,
    }
