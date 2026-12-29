"""Chronological test folds, explicit safeguards, and a final verdict."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd
from pybroker import Strategy

from edgebench.config import TIMEFRAME_MINUTES
from edgebench.costs import CostModel
from edgebench.labels import bars_per_year
from edgebench.leakage import audit_trade_timing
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
        funding_multiplier=float(stress.get("funding_multiplier", 1.0)),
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


def _annual_metrics(
    trades: pd.DataFrame,
    *,
    initial_cash: float,
    test_start: Any,
    test_end: Any,
    annualization_periods: float = 252.0,
    equity: pd.DataFrame | None = None,
) -> dict[str, Any]:
    start_exact = pd.Timestamp(test_start)
    end_exact = pd.Timestamp(test_end)
    if start_exact.tzinfo is not None:
        start_exact = start_exact.tz_convert(None)
    if end_exact.tzinfo is not None:
        end_exact = end_exact.tz_convert(None)
    start = start_exact.normalize()
    end = end_exact.normalize()
    calendar_days = max((end - start).days + 1, 1)
    years = calendar_days / 365.25
    if trades.empty:
        return {
            "annual_profit_pct": 0.0,
            "annual_trades": 0.0,
            "sharpe": None,
            "sortino": None,
            "calmar": None,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "drawdown_from_equity": False,
            "years": years,
            "calendar_days": calendar_days,
        }
    exit_times = (
        pd.to_datetime(trades["exit_fill_time"], utc=True).dt.tz_convert(None).dt.normalize()
    )
    daily = trades.assign(_day=exit_times).groupby("_day")["net_pnl"].sum()
    daily = daily.reindex(pd.date_range(start, end, freq="D"), fill_value=0.0)

    drawdown_from_equity = False
    if equity is not None and not equity.empty and "equity" in equity.columns:
        curve = equity.copy()
        if "date" not in curve.columns:
            curve = curve.reset_index()
        curve["date"] = pd.to_datetime(curve["date"], utc=True).dt.tz_convert(None)
        curve = curve[(curve["date"] >= start_exact) & (curve["date"] <= end_exact)]
        curve = (
            curve.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        )
        if not curve.empty and curve["equity"].notna().any():
            drawdown_from_equity = True
            # Sharpe stays on a daily close series.
            daily_last = (
                curve.assign(day=curve["date"].dt.normalize()).groupby("day")["equity"].last()
            )
            daily_last = daily_last.reindex(pd.date_range(start, end, freq="D")).ffill().bfill()
            equity_curve = daily_last.astype(float)
            daily_values = np.concatenate(
                ([float(initial_cash)], equity_curve.to_numpy(dtype=float))
            )
            metric_curve = pd.Series(daily_values)
            returns = metric_curve.pct_change().dropna()

            # Drawdown guard uses every recorded equity point, not only daily closes.
            drawdown_values = np.concatenate(
                ([float(initial_cash)], curve["equity"].astype(float).to_numpy())
            )
            drawdown_curve = pd.Series(drawdown_values)
        else:
            equity_curve = initial_cash + daily.cumsum()
            metric_curve = equity_curve
            drawdown_curve = equity_curve
            returns = daily / initial_cash
    else:
        equity_curve = initial_cash + daily.cumsum()
        metric_curve = equity_curve
        drawdown_curve = equity_curve
        returns = daily / initial_cash

    mean = float(returns.mean()) if len(returns) else 0.0
    std = float(returns.std(ddof=1)) if len(returns) > 1 else 0.0
    downside = returns[returns < 0]
    downside_std = float(downside.std(ddof=1)) if len(downside) > 1 else 0.0
    annualization = float(annualization_periods)
    sharpe = float(mean / std * np.sqrt(annualization)) if std > 0 else None
    sortino = float(mean / downside_std * np.sqrt(annualization)) if downside_std > 0 else None
    annual_profit_pct = float(trades["net_pnl"].sum()) / initial_cash / years * 100.0
    peak = drawdown_curve.cummax()
    drawdown = peak - drawdown_curve
    max_drawdown = float(drawdown.max()) if len(drawdown) else 0.0
    max_drawdown_pct = float((drawdown / peak).max() * 100.0) if len(drawdown) else 0.0
    ending_equity = float(equity_curve.iloc[-1]) if len(equity_curve) else initial_cash
    calmar = None
    if years > 0 and ending_equity > 0 and max_drawdown_pct > 0:
        cagr_pct = ((ending_equity / initial_cash) ** (1.0 / years) - 1.0) * 100.0
        calmar = cagr_pct / max_drawdown_pct
    return {
        "annual_profit_pct": annual_profit_pct,
        "annual_trades": float(len(trades)) / years,
        "sharpe": sharpe,
        "sortino": sortino,
        "calmar": calmar,
        "max_drawdown": max_drawdown,
        "max_drawdown_pct": max_drawdown_pct,
        "drawdown_from_equity": drawdown_from_equity,
        "years": years,
        "calendar_days": calendar_days,
    }


def decide(
    *,
    fold_rows: Sequence[Mapping[str, Any]],
    pooled: Mapping[str, Any],
    stressed_pooled: Mapping[str, Any],
    model: CostModel,
    settings: Mapping[str, Any],
    timeframe: str,
    annual_profit_pct: float,
    annual_trades: float,
    annual_years: float,
    annual_days: int,
    sharpe: float | None,
    sortino: float | None,
    calmar: float | None,
    max_tolerable_loss: float | None = None,
    max_tolerable_loss_pct: float | None = None,
    drawdown_available: bool = True,
    optimization_windows: int = 1,
    causality_passed: bool = True,
    causality_issues: Sequence[str] = (),
) -> dict[str, Any]:
    rules = settings["validation"]
    min_trades = int(rules["min_trades_per_test_fold"])
    min_positive = int(rules["min_positive_test_folds"])
    min_active_days = int(rules["min_active_days"])
    max_trade_share = float(rules["max_single_trade_profit_share"])
    max_gap = float(rules["max_unexplained_gap_hours"])
    minutes = TIMEFRAME_MINUTES.get(timeframe)
    timeframe_hours = 744.0 if minutes is None else minutes / 60.0
    effective_gap = max(max_gap, timeframe_hours * 1.5)
    annual_applicable = annual_days >= 365
    min_annual_profit = float(rules["min_annual_profit_pct"]) * 100.0
    min_annual_trades = float(rules["min_annual_trades"])
    min_sharpe = float(rules["min_sharpe"])
    sortino_enabled = bool(rules.get("sortino_enabled", False))
    min_sortino = float(rules.get("min_sortino", 1.5))
    calmar_enabled = bool(rules.get("calmar_enabled", False))
    min_calmar = float(rules.get("min_calmar", 1.0))

    sample_ok = all(int(row["trades"]) >= min_trades for row in fold_rows)
    positive_folds = sum(1 for row in fold_rows if row.get("positive"))
    max_gap_seen = max([float(row.get("max_gap_hours") or 0.0) for row in fold_rows] or [0.0])
    coverage_ok = max_gap_seen <= effective_gap
    active_days = int(pooled.get("active_days") or 0)
    trade_share = float(pooled.get("dominant_trade_share") or 0.0)
    concentration_ok = active_days >= min_active_days and trade_share <= max_trade_share
    costs_complete = model.complete
    drawdown_amount = float(pooled.get("max_drawdown") or 0.0)
    drawdown_pct = float(pooled.get("max_drawdown_pct") or 0.0)
    if max_tolerable_loss is None and max_tolerable_loss_pct is None:
        max_tolerable_loss_pct = rules.get("max_tolerable_loss_pct")
        if max_tolerable_loss_pct is None:
            max_tolerable_loss = float(rules.get("max_tolerable_loss", 100.0))
    if max_tolerable_loss is not None:
        loss_mode = "amount"
        loss_limit_amount = float(max_tolerable_loss)
        loss_limit_label = f"{_fmt(loss_limit_amount)} {model.currency}"
        loss_ok = drawdown_available and drawdown_amount <= loss_limit_amount + 1e-9
    else:
        loss_mode = "percent"
        loss_limit_pct = float(max_tolerable_loss_pct) * 100.0
        loss_limit_label = f"{_fmt(loss_limit_pct, 2)}% of peak"
        loss_ok = drawdown_available and drawdown_pct <= loss_limit_pct + 1e-9
    base_ok = float(pooled.get("expectancy") or 0.0) > 0
    stressed_ok = float(stressed_pooled.get("expectancy") or 0.0) > 0

    admissibility = {
        "cost inputs complete": costs_complete,
        "samples adequate": sample_ok,
        "coverage adequate": coverage_ok,
        "concentration acceptable": concentration_ok,
        "mark-to-market drawdown curve available": drawdown_available,
        "single optimization window": int(optimization_windows) == 1,
        "causality checks passed": bool(causality_passed),
    }
    economic = {
        "pooled base expectancy > 0": base_ok,
        "pooled stressed expectancy > 0": stressed_ok,
        f"at least {min_positive} positive test folds": positive_folds >= min_positive,
        f"max mark-to-market drawdown <= {loss_limit_label}": loss_ok,
        f"sharpe >= {_fmt(min_sharpe, 2)}": sharpe is not None and sharpe >= min_sharpe,
    }
    if annual_applicable:
        economic[f"annual profit >= {_fmt(min_annual_profit, 1)}%"] = (
            annual_profit_pct >= min_annual_profit
        )
        economic[f"annual trades >= {_fmt(min_annual_trades, 1)}"] = (
            annual_trades >= min_annual_trades
        )
    if sortino_enabled:
        economic[f"sortino >= {_fmt(min_sortino, 2)}"] = (
            sortino is not None and sortino >= min_sortino
        )
    if calmar_enabled:
        economic[f"calmar >= {_fmt(min_calmar, 2)}"] = calmar is not None and calmar >= min_calmar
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
            f"best trade {_fmt(trade_share * 100, 1)}% of positive PnL."
        )
    if base_ok is False:
        reasons.append(
            f"Pooled test expectancy is {_fmt(pooled.get('expectancy'))} {model.currency}."
        )
    if stressed_ok is False:
        reasons.append("Pooled test expectancy is not positive under stressed costs.")
    if annual_applicable and annual_profit_pct < min_annual_profit:
        reasons.append(
            f"Annualized profit {_fmt(annual_profit_pct, 1)}% is below the "
            f"{_fmt(min_annual_profit, 1)}% minimum."
        )
    if annual_applicable and annual_trades < min_annual_trades:
        reasons.append(
            f"Annualized trades {_fmt(annual_trades, 1)} is below the "
            f"{_fmt(min_annual_trades, 1)} minimum."
        )
    if sharpe is None or sharpe < min_sharpe:
        reasons.append(f"Sharpe {_fmt(sharpe, 2)} is below the {_fmt(min_sharpe, 2)} minimum.")
    if sortino_enabled and (sortino is None or sortino < min_sortino):
        reasons.append(f"Sortino {_fmt(sortino, 2)} is below the {_fmt(min_sortino, 2)} minimum.")
    if calmar_enabled and (calmar is None or calmar < min_calmar):
        reasons.append(f"Calmar {_fmt(calmar, 2)} is below the {_fmt(min_calmar, 2)} minimum.")
    if positive_folds < min_positive:
        reasons.append(f"Only {positive_folds} of {len(fold_rows)} test folds are positive.")
    if int(optimization_windows) != 1:
        reasons.append(
            "Candidate decisions require opt_windows=1; multi-window optimization "
            "returns the last window's parameters and its training data can overlap "
            "the OOS test range."
        )
    if not causality_passed:
        detail = "; ".join(str(issue) for issue in causality_issues if issue)
        reasons.append(
            "Causality audit failed: future information may be leaking into "
            f"signals or fills{': ' + detail if detail else '.'}"
        )
    if not drawdown_available:
        reasons.append(
            "The mark-to-market equity curve is unavailable, so the drawdown guard "
            "cannot be evaluated."
        )
    elif not loss_ok:
        reasons.append(
            f"Max mark-to-market drawdown {_fmt(drawdown_amount)} {model.currency} "
            f"({_fmt(drawdown_pct, 2)}% of peak) exceeds the {loss_limit_label} limit."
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
        "criteria": {name: bool(passed) for name, passed in {**admissibility, **economic}.items()},
        "positive_folds": positive_folds,
        "test_folds": len(fold_rows),
        "max_tolerable_loss": max_tolerable_loss,
        "max_tolerable_loss_pct": max_tolerable_loss_pct,
        "max_tolerable_loss_mode": loss_mode,
        "optimization_windows": int(optimization_windows),
        "drawdown": {
            "amount": drawdown_amount,
            "pct": drawdown_pct,
            "available": drawdown_available,
            "limit_mode": loss_mode,
            "limit_amount": max_tolerable_loss,
            "limit_pct": max_tolerable_loss_pct,
        },
        "performance": {
            "annual_profit_pct": annual_profit_pct,
            "annual_trades": annual_trades,
            "years": annual_years,
            "sharpe": sharpe,
            "sortino": sortino,
            "calmar": calmar,
            "max_drawdown": drawdown_amount,
            "max_drawdown_pct": drawdown_pct,
        },
        "acceptance": {
            "min_trades_per_test_fold": min_trades,
            "min_positive_test_folds": min_positive,
            "min_active_days": min_active_days,
            "max_single_trade_profit_share": max_trade_share,
            "max_unexplained_gap_hours": effective_gap,
            "max_tolerable_loss": max_tolerable_loss,
            "max_tolerable_loss_pct": max_tolerable_loss_pct,
            "max_tolerable_loss_mode": loss_mode,
            "optimization_windows": int(optimization_windows),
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
    max_tolerable_loss: float | None = None,
    max_tolerable_loss_pct: float | None = None,
    symbols: Sequence[str] | None = None,
    equity: pd.DataFrame | None = None,
    optimization_windows: int = 1,
    causality: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    stress = settings["validation"]["cost_stress"]
    initial_cash = float(settings["sizing"]["initial_cash"])
    fold_rows = [_fold_stats(trades, bars, fold, stress, initial_cash) for fold in split["folds"]]
    test_trades = trades[
        (pd.to_datetime(trades["fill_time"]) >= split["test_start"])
        & (pd.to_datetime(trades["fill_time"]) <= split["test_end"])
    ].copy()
    pooled = summary_metrics(test_trades, initial_cash)
    stressed_trades = test_trades.copy()
    stressed_trades["net_pnl"] = net_after_stress(
        test_trades,
        spread_multiplier=float(stress.get("spread_multiplier", 2.0)),
        slippage_multiplier=float(stress.get("slippage_multiplier", 2.0)),
        commission_multiplier=float(stress.get("commission_multiplier", 1.0)),
        carry_multiplier=float(stress.get("carry_multiplier", 1.0)),
        funding_multiplier=float(stress.get("funding_multiplier", 1.0)),
    )
    stressed_pooled = summary_metrics(stressed_trades, initial_cash)
    annualization_symbols = list(symbols) if symbols else [model.symbol]
    performance = _annual_metrics(
        test_trades,
        initial_cash=initial_cash,
        test_start=split["test_start"],
        test_end=split["test_end"],
        annualization_periods=float(bars_per_year("1d", annualization_symbols)),
        equity=equity,
    )
    drawdown_available = bool(performance.get("drawdown_from_equity"))
    if drawdown_available:
        pooled["max_drawdown"] = float(performance["max_drawdown"])
        pooled["max_drawdown_pct"] = float(performance["max_drawdown_pct"])
    causality_report = dict(
        causality
        or {
            "status": "passed",
            "checks": [],
            "issues": [],
            "checked_indicators": 0,
        }
    )
    trade_timing = audit_trade_timing(trades)
    causality_report["trade_timing"] = trade_timing
    causality_issues = [
        *[str(issue) for issue in causality_report.get("issues", [])],
        *[str(issue) for issue in trade_timing.get("issues", [])],
    ]
    causality_passed = (
        str(causality_report.get("status", "passed")) == "passed"
        and trade_timing["status"] == "passed"
    )
    verdict = decide(
        fold_rows=fold_rows,
        pooled=pooled,
        stressed_pooled=stressed_pooled,
        model=model,
        settings=settings,
        timeframe=timeframe,
        max_tolerable_loss=max_tolerable_loss,
        max_tolerable_loss_pct=max_tolerable_loss_pct,
        drawdown_available=drawdown_available,
        optimization_windows=optimization_windows,
        causality_passed=causality_passed,
        causality_issues=causality_issues,
        annual_profit_pct=float(performance["annual_profit_pct"]),
        annual_trades=float(performance["annual_trades"]),
        annual_years=float(performance["years"]),
        annual_days=int(performance["calendar_days"]),
        sharpe=performance["sharpe"],
        sortino=performance["sortino"],
        calmar=performance["calmar"],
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
        "causality": causality_report,
        "folds": fold_rows,
        "pooled_test": pooled,
        "stressed_pooled_test": stressed_pooled,
        "cost_stress": {
            "multipliers": dict(stress),
            "funding_multiplier": float(stress.get("funding_multiplier", 1.0)),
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
