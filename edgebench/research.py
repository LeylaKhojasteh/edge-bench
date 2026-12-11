"""End-to-end research jobs built on the PyBroker execution layer."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from edgebench.config import (
    PROJECT_ROOT,
    load_costs,
    load_instruments,
    load_settings,
    reports_dir,
    runs_dir,
)
from edgebench.costs import CostModel, load_cost_model
from edgebench.data import BarPanel, load_panel
from edgebench.engine import (
    OptimizationOutcome,
    configure_output,
    reset_registry,
    run_backtest,
    run_optimize,
    run_walkforward,
)
from edgebench.labels import format_param
from edgebench.sizing import SizingConfig
from edgebench.strategies import StrategySpec, build_strategy, load_strategy_catalog
from edgebench.trades import (
    build_trades,
    concat_trades,
    summary_metrics,
)
from edgebench.validation import (
    split_test_folds,
    validate_trades,
    walkforward_windows,
)


def _now() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (pd.Timestamp, dt.datetime, dt.date)):
        return value.isoformat()
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return str(value)
    return value


def _hash_payload(payload: Any) -> str:
    text = json.dumps(_json_safe(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _new_run_id() -> str:
    return f"r-{uuid.uuid4().hex[:12]}"


@dataclass
class ResearchContext:
    settings: dict[str, Any]
    costs: dict[str, Any]
    strategies: dict[str, Any]
    instruments: dict[str, Any]
    root: Path

    @classmethod
    def load(cls, root: Path = PROJECT_ROOT) -> ResearchContext:
        return cls(
            settings=load_settings(root),
            costs=load_costs(root),
            strategies=load_strategy_catalog(root),
            instruments=load_instruments(root),
            root=Path(root),
        )


def _symbols(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    values = tuple(dict.fromkeys(str(item) for item in value))
    if len(values) != 1:
        raise ValueError("Only single-symbol runs are supported")
    return values


def _spec(
    context: ResearchContext,
    strategy: str,
    symbols: Any,
    timeframe: str,
    params: dict[str, Any] | None,
    *,
    start: Any = None,
    end: Any = None,
    notional: float | None = None,
    sizing: SizingConfig | None = None,
) -> tuple[StrategySpec, dict[str, CostModel], BarPanel, SizingConfig]:
    symbol_list = _symbols(symbols)
    panel = load_panel(symbol_list, timeframe, start=start, end=end, root=context.root)
    models = {symbol: load_cost_model(context.costs, symbol) for symbol in symbol_list}
    resolved = sizing or SizingConfig.from_settings(
        context.settings,
        notional=notional,
        instruments=context.instruments,
    )
    sizing_settings = context.settings["sizing"]
    spec = build_strategy(
        strategy,
        context.strategies,
        sizing=resolved,
        quantity_step=float(sizing_settings["quantity_step"]),
        quantity_precision=int(sizing_settings["quantity_precision"]),
    )
    return spec, models, panel, resolved


def _metrics_payload(result: Any) -> list[dict[str, Any]]:
    if result is None or not hasattr(result, "metrics_df"):
        return []
    return [
        {"name": str(row["name"]), "value": _json_safe(row["value"])}
        for row in result.metrics_df.to_dict(orient="records")
    ]


def _equity(trades: pd.DataFrame, initial_cash: float) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame(columns=["fill_time", "equity", "drawdown"])
    ordered = trades.sort_values("exit_fill_time").copy()
    equity = initial_cash + ordered["net_pnl"].astype(float).cumsum()
    peaks = equity.cummax()
    return pd.DataFrame(
        {
            "fill_time": ordered["exit_fill_time"].to_numpy(),
            "equity": equity.to_numpy(),
            "drawdown": (equity - peaks).to_numpy(),
        }
    )


STRATEGY_LABELS = {
    "ema_cross": "EMA Cross",
    "ema_cross_ls": "EMA Cross Long/Short",
    "rsi_reversion": "RSI Reversion",
}
MODE_LABELS = {
    "backtest": "Backtest",
    "optimize": "Optimize",
    "walkforward": "Walkforward",
}


def _human_label(
    *,
    symbols: tuple[str, ...],
    timeframe: str,
    strategy: str,
    mode: str,
    params: dict[str, Any] | None,
) -> str:
    parts = [
        f"{' + '.join(symbols)} {timeframe}",
        STRATEGY_LABELS.get(strategy, strategy.replace("_", " ").title()),
        MODE_LABELS.get(mode, mode.title()),
    ]
    if params:
        rendered = []
        for key, value in params.items():
            rendered.append(f"{key}={format_param(value)}")
        parts.append(", ".join(rendered))
    return " / ".join(parts)


def _window_payload(result: Any, spec: StrategySpec) -> list[dict[str, Any]]:
    windows = getattr(result, "windows", None) or ()
    rows = []
    for index, window in enumerate(windows, start=1):
        rows.append(
            {
                "window": index,
                "params": spec.public_params(dict(window.params)),
                "train_score": _json_safe(window.train_score),
                "train_start": _json_safe(window.train_start_date),
                "train_end": _json_safe(window.train_end_date),
                "test_start": _json_safe(window.test_start_date),
                "test_end": _json_safe(window.test_end_date),
            }
        )
    return rows


def _bootstrap_payload(result: Any) -> dict[str, Any] | None:
    if result is None or getattr(result, "bootstrap", None) is None:
        return None
    try:
        return _json_safe(result.bootstrap.to_json())
    except (AttributeError, TypeError, ValueError):
        return None


def _run_payload(
    *,
    run_id: str,
    mode: str,
    symbols: tuple[str, ...],
    timeframe: str,
    strategy: str,
    params: dict[str, Any],
    panel: BarPanel,
    models: dict[str, CostModel],
    settings: dict[str, Any],
    notional: float,
    sizing: dict[str, Any],
    trades: pd.DataFrame,
    summary: dict[str, Any],
    validation: dict[str, Any] | None = None,
    optimization: dict[str, Any] | None = None,
    train_summary: dict[str, Any] | None = None,
    pybroker_metrics: list[dict[str, Any]] | None = None,
    fold_metrics: list[dict[str, Any]] | None = None,
    bootstrap: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    warnings = list(warnings or [])
    currencies = {model.currency for model in models.values()}
    if len(currencies) > 1:
        warnings.append(
            "Multiple quote currencies are present; portfolio P&L is summed across them."
        )
    payload = {
        "run_id": run_id,
        "label": _human_label(
            symbols=symbols,
            timeframe=timeframe,
            strategy=strategy,
            mode=mode,
            params=params,
        ),
        "created_at": _now(),
        "mode": mode,
        "symbol": " + ".join(symbols),
        "symbols": list(symbols),
        "timeframe": timeframe,
        "strategy": strategy,
        "params": params,
        "start": panel.start.isoformat(),
        "end": panel.end.isoformat(),
        "bars": int(len(panel.frame)),
        "data": [
            {
                "symbol": symbol,
                "path": str(part.path),
                "sha256": part.sha256,
                "start": part.start.isoformat(),
                "end": part.end.isoformat(),
                "bars": int(len(part.frame)),
            }
            for symbol, part in panel.parts.items()
        ],
        "data_path": (str(next(iter(panel.parts.values())).path) if len(symbols) == 1 else None),
        "data_sha256": (next(iter(panel.parts.values())).sha256 if len(symbols) == 1 else None),
        "cost_model": models[symbols[0]].to_dict() if len(symbols) == 1 else None,
        "cost_models": {symbol: model.to_dict() for symbol, model in models.items()},
        "notional": notional,
        "sizing": sizing,
        "settings": settings,
        "summary": summary,
        "train_summary": train_summary,
        "validation": validation,
        "optimization": optimization,
        "pybroker_metrics": pybroker_metrics or [],
        "fold_metrics": fold_metrics or [],
        "bootstrap": bootstrap,
        "warnings": warnings or [],
    }
    payload["spec_hash"] = _hash_payload(payload)
    return payload


def _artifact_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if isinstance(frame.index, pd.MultiIndex):
        return frame.reset_index()
    name = frame.index.name
    if name is not None and name not in frame.columns:
        return frame.reset_index()
    return frame


def _write_run(
    context: ResearchContext,
    payload: dict[str, Any],
    trades: pd.DataFrame,
    result: Any = None,
) -> Path:
    directory = runs_dir(context.root) / payload["run_id"]
    directory.mkdir(parents=True, exist_ok=False)
    trades.to_csv(directory / "trades.csv", index=False)
    _equity(trades, float(context.settings["sizing"]["initial_cash"])).to_csv(
        directory / "equity.csv", index=False
    )
    artifacts: dict[str, str] = {}
    if result is not None:
        signals = getattr(result, "signals", None)
        if signals:
            for symbol, frame in signals.items():
                name = f"signals_{symbol}.csv"
                _artifact_frame(frame).to_csv(directory / name, index=False)
                artifacts[f"signals_{symbol}"] = name
        for attribute, filename in (
            ("stops", "stops.csv"),
            ("orders", "orders.csv"),
            ("portfolio", "portfolio.csv"),
            ("positions", "positions.csv"),
        ):
            frame = getattr(result, attribute, None)
            if frame is not None:
                _artifact_frame(frame).to_csv(directory / filename, index=False)
                artifacts[attribute] = filename
    if artifacts:
        payload["artifacts"] = artifacts
    (directory / "run.json").write_text(
        json.dumps(_json_safe(payload), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    index = runs_dir(context.root) / "index.jsonl"
    with index.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "run_id": payload["run_id"],
                    "label": payload["label"],
                    "created_at": payload["created_at"],
                    "mode": payload["mode"],
                    "symbol": payload["symbol"],
                    "symbols": payload["symbols"],
                    "timeframe": payload["timeframe"],
                    "strategy": payload["strategy"],
                    "trades": payload["summary"]["trades"],
                    "net_pnl": payload["summary"]["net_pnl"],
                    "verdict": (payload.get("validation") or {})
                    .get("verdict", {})
                    .get("status", "UNSCORED"),
                    "spec_hash": payload["spec_hash"],
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    from edgebench.report import write_report

    reports_dir(context.root).mkdir(parents=True, exist_ok=True)
    write_report(directory / "run.json", reports_dir(context.root) / f"{payload['run_id']}.html")
    return directory


def _weighted_fold_metric(fold_metrics: list[dict[str, Any]], name: str) -> float | None:
    values: list[tuple[float, float]] = []
    for metric in fold_metrics:
        rows = {row.get("name"): row.get("value") for row in (metric.get("pybroker") or [])}
        value = rows.get(name)
        if value is None:
            continue
        weight = max(float(metric.get("trades") or 0), 0.0)
        values.append((weight, float(value)))
    if not values:
        return None
    total_weight = sum(weight for weight, _ in values)
    if total_weight <= 0:
        return sum(value for _, value in values) / len(values)
    return sum(weight * value for weight, value in values) / total_weight


def _apply_instrument_leverage(context: ResearchContext, symbols: list[str]) -> None:
    """Apply per-instrument leverage; mixed portfolios keep the configured value."""

    execution = context.settings.setdefault("execution", {})
    fallback = float(execution.get("leverage", 1.0))
    values = {
        symbol: float(context.instruments.get(symbol, {}).get("leverage", fallback))
        for symbol in symbols
    }
    unique = set(values.values())
    if len(unique) == 1:
        execution["leverage"] = unique.pop()
    # Mixed-leverage portfolios keep the configured execution leverage.


def run_backtest_job(
    *,
    symbols: Any,
    timeframe: str,
    strategy: str,
    params: dict[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    notional: float | None = None,
    root: Path = PROJECT_ROOT,
    context: ResearchContext | None = None,
) -> tuple[str, dict[str, Any]]:
    context = context or ResearchContext.load(root)
    configure_output(quiet=True)
    reset_registry()
    symbol_list = _symbols(symbols)
    _apply_instrument_leverage(context, symbol_list)
    spec, models, panel, sizing_config = _spec(
        context,
        strategy,
        symbol_list,
        timeframe,
        params,
        start=start,
        end=end,
        notional=notional,
    )
    result = run_backtest(
        panel.pybroker_frame(),
        spec,
        symbols=symbol_list,
        timeframe=timeframe,
        settings=context.settings,
        costs=models,
        params=params,
        start=panel.start,
        end=panel.end,
    )
    trades = build_trades(
        result,
        panel.frame,
        run_id="pending",
        fold_id="full",
        symbols=symbol_list,
        costs=models,
        multipliers={
            symbol: float(context.instruments.get(symbol, {}).get("multiplier", 1.0))
            for symbol in symbol_list
        },
    )
    run_id = _new_run_id()
    if not trades.empty:
        trades["run_id"] = run_id
    summary = summary_metrics(trades, float(context.settings["sizing"]["initial_cash"]))
    pybroker_metrics = _metrics_payload(result)
    pybroker_values = {row["name"]: row["value"] for row in pybroker_metrics}
    if "max_drawdown" in pybroker_values:
        summary["max_drawdown"] = abs(float(pybroker_values["max_drawdown"]))
    if "max_drawdown_pct" in pybroker_values:
        summary["max_drawdown_pct"] = abs(float(pybroker_values["max_drawdown_pct"]))
    if "sharpe" in pybroker_values:
        summary["sharpe"] = float(pybroker_values["sharpe"])
    if "sortino" in pybroker_values:
        summary["sortino"] = float(pybroker_values["sortino"])
    payload = _run_payload(
        run_id=run_id,
        mode="backtest",
        symbols=symbol_list,
        timeframe=timeframe,
        strategy=strategy,
        params=spec.public_params(spec.internal_params(params)),
        panel=panel,
        models=models,
        settings=context.settings,
        notional=float(notional if notional is not None else sizing_config.value),
        sizing=sizing_config.to_dict(),
        trades=trades,
        summary=summary,
        validation={
            "verdict": {
                "status": "UNSCORED",
                "summary": (
                    "No verdict: this is a single full-range backtest. It describes what "
                    "happened in this range, but it does not test the setup on unseen data. "
                    "Run Optimize to score it on the 25% train + 3 test folds."
                ),
                "reasons": [],
            }
        },
        pybroker_metrics=pybroker_metrics,
        bootstrap=_bootstrap_payload(result),
    )
    _write_run(context, payload, trades, result)
    return run_id, payload


def _train_and_fold_trades(
    *,
    context: ResearchContext,
    panel: BarPanel,
    spec: StrategySpec,
    models: dict[str, CostModel],
    best_params: dict[str, Any],
    split: dict[str, Any],
    symbols: tuple[str, ...],
    timeframe: str,
    run_id: str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any], list[dict[str, Any]]]:
    frame = panel.frame
    initial_cash = float(context.settings["sizing"]["initial_cash"])
    multipliers = {
        symbol: float(context.instruments.get(symbol, {}).get("multiplier", 1.0))
        for symbol in symbols
    }

    train_slice = frame[frame["date"] <= split["train_end"]].reset_index(drop=True)
    train_result = run_backtest(
        train_slice,
        spec,
        symbols=symbols,
        timeframe=timeframe,
        settings=context.settings,
        costs=models,
        params=best_params,
        start=train_slice["date"].iloc[0],
        end=split["train_end"],
    )
    train_trades = build_trades(
        train_result,
        train_slice,
        run_id=run_id,
        fold_id="train",
        symbols=symbols,
        costs=models,
        multipliers=multipliers,
    )
    train_summary = summary_metrics(train_trades, initial_cash)

    parts = [train_trades]
    fold_metrics: list[dict[str, Any]] = []
    for fold in split["folds"]:
        index_start = int(frame.index[frame["date"] >= fold["start"]][0])
        index_end = int(frame.index[frame["date"] <= fold["end"]][-1])
        warmup_start = max(0, index_start - max(spec.warmup, 2))
        fold_slice = frame.iloc[warmup_start : index_end + 1].reset_index(drop=True)
        result = run_backtest(
            fold_slice,
            spec,
            symbols=symbols,
            timeframe=timeframe,
            settings=context.settings,
            costs=models,
            params=best_params,
            start=fold_slice["date"].iloc[0],
            end=fold["end"],
            trade_start=fold["start"],
            trade_end=fold["end"],
        )
        fold_trades = build_trades(
            result,
            fold_slice,
            run_id=run_id,
            fold_id=fold["fold_id"],
            symbols=symbols,
            costs=models,
            multipliers=multipliers,
        )
        parts.append(fold_trades)
        fold_summary = summary_metrics(fold_trades, initial_cash)
        fold_pybroker = _metrics_payload(result)
        fold_values = {row["name"]: row["value"] for row in fold_pybroker}
        if "max_drawdown" in fold_values:
            fold_summary["max_drawdown"] = abs(float(fold_values["max_drawdown"]))
        if "max_drawdown_pct" in fold_values:
            fold_summary["max_drawdown_pct"] = abs(float(fold_values["max_drawdown_pct"]))
        fold_metrics.append(
            {
                "fold_id": fold["fold_id"],
                "start": fold["start"].isoformat(),
                "end": fold["end"].isoformat(),
                "trades": fold_summary["trades"],
                "net_pnl": fold_summary["net_pnl"],
                "max_drawdown": fold_summary["max_drawdown"],
                "max_drawdown_pct": fold_summary["max_drawdown_pct"],
                "pybroker": fold_pybroker,
            }
        )
    all_trades = concat_trades(parts)
    test_parts = [
        part
        for part in parts
        if not part.empty and str(part["fold_id"].iloc[0]).startswith("test_")
    ]
    test_trades = concat_trades(test_parts)
    return all_trades, test_trades, train_summary, fold_metrics


def run_optimize_job(
    *,
    symbols: Any,
    timeframe: str,
    strategy: str,
    params: dict[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    trials: int | None = None,
    sampler: str | None = None,
    max_tolerable_loss: float | None = None,
    train_fraction: float | None = None,
    test_folds: int | None = None,
    score: str | None = None,
    opt_windows: int | None = None,
    notional: float | None = None,
    on_trial: Callable[[int, int], None] | None = None,
    root: Path = PROJECT_ROOT,
    context: ResearchContext | None = None,
) -> tuple[str, dict[str, Any]]:
    context = context or ResearchContext.load(root)
    configure_output(quiet=True)
    reset_registry()
    symbol_list = _symbols(symbols)
    _apply_instrument_leverage(context, symbol_list)
    spec, models, panel, sizing_config = _spec(
        context,
        strategy,
        symbol_list,
        timeframe,
        params,
        start=start,
        end=end,
        notional=notional,
    )
    training_fraction = float(
        train_fraction
        if train_fraction is not None
        else context.settings["validation"]["training_fraction"]
    )
    fold_count = int(
        test_folds if test_folds is not None else context.settings["validation"]["test_folds"]
    )
    outcome: OptimizationOutcome = run_optimize(
        panel.pybroker_frame(),
        spec,
        symbols=symbol_list,
        timeframe=timeframe,
        settings=context.settings,
        costs=models,
        trials=trials,
        sampler=sampler,
        train_fraction=training_fraction,
        score=score,
        windows=opt_windows,
        on_trial=on_trial,
    )
    split = split_test_folds(
        panel.frame,
        training_fraction=training_fraction,
        test_folds=fold_count,
    )
    run_id = _new_run_id()
    all_trades, test_trades, train_summary, fold_metrics = _train_and_fold_trades(
        context=context,
        panel=panel,
        spec=spec,
        models=models,
        best_params=outcome.best_params,
        split=split,
        symbols=symbol_list,
        timeframe=timeframe,
        run_id=run_id,
    )
    if not all_trades.empty:
        all_trades["run_id"] = run_id
    if max_tolerable_loss is not None:
        loss_limit = float(max_tolerable_loss)
    else:
        validation_settings = context.settings["validation"]
        loss_pct = validation_settings.get("max_tolerable_loss_pct")
        if loss_pct is None:
            loss_limit = float(validation_settings.get("max_tolerable_loss", 100.0))
        else:
            initial_cash = float(context.settings["sizing"]["initial_cash"])
            loss_limit = initial_cash * float(loss_pct)
    fold_drawdowns = [
        float(metric["max_drawdown_pct"])
        for metric in fold_metrics
        if metric.get("max_drawdown_pct") is not None
    ]
    equity_drawdown_pct = max(fold_drawdowns) if fold_drawdowns else None
    equity_drawdown_amount = None
    if equity_drawdown_pct is not None:
        worst_fold = max(
            fold_metrics,
            key=lambda metric: float(metric.get("max_drawdown_pct") or 0.0),
        )
        equity_drawdown_amount = float(worst_fold.get("max_drawdown") or 0.0)
    validation = validate_trades(
        test_trades,
        panel.frame,
        split=split,
        model=models[symbol_list[0]],
        settings=context.settings,
        timeframe=timeframe,
        max_tolerable_loss=loss_limit,
        max_drawdown_pct=equity_drawdown_pct,
        max_drawdown_amount=equity_drawdown_amount,
        sharpe_override=_weighted_fold_metric(fold_metrics, "sharpe"),
        sortino_override=_weighted_fold_metric(fold_metrics, "sortino"),
    )
    summary = summary_metrics(test_trades, float(context.settings["sizing"]["initial_cash"]))
    if equity_drawdown_pct is not None:
        summary["max_drawdown_pct"] = equity_drawdown_pct
    if equity_drawdown_amount is not None:
        summary["max_drawdown"] = equity_drawdown_amount
    payload = _run_payload(
        run_id=run_id,
        mode="optimize",
        symbols=symbol_list,
        timeframe=timeframe,
        strategy=strategy,
        params=outcome.best_params,
        panel=panel,
        models=models,
        settings=context.settings,
        notional=float(notional if notional is not None else sizing_config.value),
        sizing=sizing_config.to_dict(),
        trades=all_trades,
        summary=summary,
        validation=validation,
        optimization={
            "sampler": str(sampler or context.settings["optimize"]["sampler"]),
            "trials": int(trials or context.settings["optimize"]["trials"]),
            "best_params": outcome.best_params,
            "best_internal_params": outcome.internal_params,
            "best_score": outcome.best_score,
            "train_fraction": training_fraction,
            "test_folds": fold_count,
            "score": str(score or context.settings["optimize"].get("score", "return_drawdown")),
            "windows": int(opt_windows or context.settings["optimize"].get("windows", 1)),
            "window_results": _window_payload(outcome.result, spec),
            "note": (
                f"Parameters are optimized on the first {training_fraction:.0%} "
                f"and scored on {fold_count} sequential test folds."
            ),
        },
        train_summary=train_summary,
        pybroker_metrics=_metrics_payload(outcome.result.result),
        fold_metrics=fold_metrics,
        bootstrap=_bootstrap_payload(outcome.result.result),
    )
    _write_run(context, payload, all_trades, outcome.result.result)
    return run_id, payload


def run_walkforward_job(
    *,
    symbols: Any,
    timeframe: str,
    strategy: str,
    params: dict[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    windows: int | None = None,
    train_fraction: float | None = None,
    notional: float | None = None,
    root: Path = PROJECT_ROOT,
    context: ResearchContext | None = None,
) -> tuple[str, dict[str, Any]]:
    context = context or ResearchContext.load(root)
    configure_output(quiet=True)
    reset_registry()
    symbol_list = _symbols(symbols)
    _apply_instrument_leverage(context, symbol_list)
    spec, models, panel, sizing_config = _spec(
        context,
        strategy,
        symbol_list,
        timeframe,
        params,
        start=start,
        end=end,
        notional=notional,
    )
    window_count = int(windows or context.settings["walkforward"]["windows"])
    window_train = float(
        train_fraction
        if train_fraction is not None
        else context.settings["walkforward"]["train_fraction"]
    )
    result = run_walkforward(
        panel.pybroker_frame(),
        spec,
        symbols=symbol_list,
        timeframe=timeframe,
        settings=context.settings,
        costs=models,
        params=params,
        windows=window_count,
        train_fraction=window_train,
    )
    trades = build_trades(
        result,
        panel.frame,
        run_id="pending",
        fold_id="walkforward",
        symbols=symbol_list,
        costs=models,
        multipliers={
            symbol: float(context.instruments.get(symbol, {}).get("multiplier", 1.0))
            for symbol in symbol_list
        },
    )
    run_id = _new_run_id()
    if not trades.empty:
        trades["run_id"] = run_id
    summary = summary_metrics(trades, float(context.settings["sizing"]["initial_cash"]))
    pybroker_metrics = _metrics_payload(result)
    pybroker_values = {row["name"]: row["value"] for row in pybroker_metrics}
    if "max_drawdown" in pybroker_values:
        summary["max_drawdown"] = abs(float(pybroker_values["max_drawdown"]))
    if "max_drawdown_pct" in pybroker_values:
        summary["max_drawdown_pct"] = abs(float(pybroker_values["max_drawdown_pct"]))
    initial_cash = float(context.settings["sizing"]["initial_cash"])
    portfolio = getattr(result, "portfolio", None)
    if portfolio is not None and not portfolio.empty and "equity" in portfolio:
        portfolio = portfolio.copy()
        if "date" not in portfolio.columns:
            portfolio = portfolio.reset_index()
        portfolio["_date"] = pd.to_datetime(portfolio["date"], utc=True)
    else:
        portfolio = None
    window_rows = []
    for window in walkforward_windows(
        panel.frame,
        windows=window_count,
        training_fraction=window_train,
    ):
        subset = trades[
            (pd.to_datetime(trades["fill_time"]) >= window["start"])
            & (pd.to_datetime(trades["fill_time"]) <= window["end"])
        ].copy()
        stats = summary_metrics(subset, initial_cash)
        if portfolio is not None:
            start = pd.Timestamp(window["start"])
            end = pd.Timestamp(window["end"])
            if start.tzinfo is None:
                start = start.tz_localize("UTC")
            if end.tzinfo is None:
                end = end.tz_localize("UTC")
            window_portfolio = portfolio[
                (portfolio["_date"] >= start) & (portfolio["_date"] <= end)
            ]
            if not window_portfolio.empty:
                equity = window_portfolio["equity"].astype(float)
                drawdown = (equity.cummax() - equity).max()
                peak = float(equity.cummax().max())
                stats["max_drawdown"] = float(drawdown)
                stats["max_drawdown_pct"] = float(drawdown) / peak * 100.0 if peak > 0 else 0.0
        window_rows.append(
            {
                "window_id": window["window_id"],
                "train_start": (
                    window["train_start"].isoformat() if window["train_start"] is not None else None
                ),
                "train_end": (
                    window["train_end"].isoformat() if window["train_end"] is not None else None
                ),
                "start": window["start"].isoformat(),
                "end": window["end"].isoformat(),
                "bars": window["bars"],
                "trades": stats["trades"],
                "net_pnl": stats["net_pnl"],
                "profit_factor": stats["profit_factor"],
                "win_rate": stats["win_rate"],
                "max_drawdown": stats["max_drawdown"],
                "max_drawdown_pct": stats.get("max_drawdown_pct", 0.0),
                "positive": stats["trades"] > 0 and stats["net_pnl"] > 0,
            }
        )
    payload = _run_payload(
        run_id=run_id,
        mode="walkforward",
        symbols=symbol_list,
        timeframe=timeframe,
        strategy=strategy,
        params=spec.public_params(spec.internal_params(params)),
        panel=panel,
        models=models,
        settings=context.settings,
        notional=float(notional if notional is not None else sizing_config.value),
        sizing=sizing_config.to_dict(),
        trades=trades,
        summary=summary,
        validation={
            "verdict": {
                "status": "UNSCORED",
                "summary": (
                    "No verdict: this is PyBroker's native walkforward result for fixed "
                    "parameters. Run Optimize to search parameters and produce the guarded "
                    "three-fold decision."
                ),
                "reasons": [],
            }
        },
        optimization={
            "windows": window_count,
            "train_fraction": window_train,
        },
        pybroker_metrics=pybroker_metrics,
        bootstrap=_bootstrap_payload(result),
    )
    payload["walkforward"] = {
        "windows": window_rows,
        "attribution": "Window metrics use entry fill time.",
    }
    _write_run(context, payload, trades, result)
    return run_id, payload
