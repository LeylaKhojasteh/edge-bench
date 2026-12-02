"""End-to-end research jobs built on the PyBroker execution layer."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import uuid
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
    load_strategies,
    reports_dir,
    runs_dir,
)
from edgebench.costs import CostModel, load_cost_model
from edgebench.data import BarSet, load_bars
from edgebench.engine import (
    OptimizationOutcome,
    configure_output,
    reset_registry,
    run_backtest,
    run_optimize,
    run_walkforward,
)
from edgebench.strategies import StrategySpec, build_strategy
from edgebench.trades import (
    build_trades,
    concat_trades,
    summary_metrics,
)
from edgebench.validation import split_test_folds, validate_trades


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
            strategies=load_strategies(root),
            instruments=load_instruments(root),
            root=Path(root),
        )


def _spec(
    context: ResearchContext,
    strategy: str,
    symbol: str,
    timeframe: str,
    params: dict[str, Any] | None,
    *,
    start: Any = None,
    end: Any = None,
) -> tuple[StrategySpec, CostModel, BarSet]:
    bars = load_bars(symbol, timeframe, start=start, end=end, root=context.root)
    model = load_cost_model(context.costs, symbol)
    sizing = context.settings["sizing"]
    spec = build_strategy(
        strategy,
        context.strategies,
        notional=float(sizing["notional"]),
        quantity_step=float(sizing["quantity_step"]),
        quantity_precision=int(sizing["quantity_precision"]),
    )
    return spec, model, bars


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
    "rsi_reversion": "RSI Reversion",
}
MODE_LABELS = {
    "backtest": "Backtest",
    "optimize": "Optimize",
    "walkforward": "Walkforward",
}


def _human_label(
    *,
    symbol: str,
    timeframe: str,
    strategy: str,
    mode: str,
    params: dict[str, Any] | None,
) -> str:
    parts = [
        f"{symbol} {timeframe}",
        STRATEGY_LABELS.get(strategy, strategy.replace("_", " ").title()),
        MODE_LABELS.get(mode, mode.title()),
    ]
    if params:
        rendered = []
        for key, value in params.items():
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            rendered.append(f"{key}={value}")
        parts.append(", ".join(rendered))
    return " · ".join(parts)


def _run_payload(
    *,
    run_id: str,
    mode: str,
    symbol: str,
    timeframe: str,
    strategy: str,
    params: dict[str, Any],
    bars: BarSet,
    model: CostModel,
    settings: dict[str, Any],
    trades: pd.DataFrame,
    summary: dict[str, Any],
    validation: dict[str, Any] | None = None,
    optimization: dict[str, Any] | None = None,
    train_summary: dict[str, Any] | None = None,
    pybroker_metrics: list[dict[str, Any]] | None = None,
    fold_metrics: list[dict[str, Any]] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    payload = {
        "run_id": run_id,
        "label": _human_label(
            symbol=symbol,
            timeframe=timeframe,
            strategy=strategy,
            mode=mode,
            params=params,
        ),
        "created_at": _now(),
        "mode": mode,
        "symbol": symbol,
        "timeframe": timeframe,
        "strategy": strategy,
        "params": params,
        "start": bars.start.isoformat(),
        "end": bars.end.isoformat(),
        "bars": int(len(bars.frame)),
        "data_path": str(bars.path),
        "data_sha256": bars.sha256,
        "cost_model": model.to_dict(),
        "settings": settings,
        "summary": summary,
        "train_summary": train_summary,
        "validation": validation,
        "optimization": optimization,
        "pybroker_metrics": pybroker_metrics or [],
        "fold_metrics": fold_metrics or [],
        "warnings": warnings or [],
    }
    payload["spec_hash"] = _hash_payload(payload)
    return payload


def _write_run(
    context: ResearchContext,
    payload: dict[str, Any],
    trades: pd.DataFrame,
) -> Path:
    directory = runs_dir(context.root) / payload["run_id"]
    directory.mkdir(parents=True, exist_ok=False)
    trades.to_csv(directory / "trades.csv", index=False)
    _equity(trades, float(context.settings["sizing"]["initial_cash"])).to_csv(
        directory / "equity.csv", index=False
    )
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


def run_backtest_job(
    *,
    symbol: str,
    timeframe: str,
    strategy: str,
    params: dict[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    root: Path = PROJECT_ROOT,
    context: ResearchContext | None = None,
) -> tuple[str, dict[str, Any]]:
    context = context or ResearchContext.load(root)
    configure_output(quiet=True)
    reset_registry()
    spec, model, bars = _spec(context, strategy, symbol, timeframe, params, start=start, end=end)
    result = run_backtest(
        bars.pybroker_frame(),
        spec,
        symbol=symbol,
        timeframe=timeframe,
        settings=context.settings,
        costs=model,
        params=params,
        start=bars.start,
        end=bars.end,
    )
    trades = build_trades(
        result,
        bars.frame,
        run_id="pending",
        fold_id="full",
        symbol=symbol,
        costs=model,
        multiplier=float(context.instruments.get(symbol, {}).get("multiplier", 1.0)),
    )
    run_id = _new_run_id()
    if not trades.empty:
        trades["run_id"] = run_id
    summary = summary_metrics(trades, float(context.settings["sizing"]["initial_cash"]))
    payload = _run_payload(
        run_id=run_id,
        mode="backtest",
        symbol=symbol,
        timeframe=timeframe,
        strategy=strategy,
        params=spec.public_params(spec.internal_params(params)),
        bars=bars,
        model=model,
        settings=context.settings,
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
        pybroker_metrics=_metrics_payload(result),
    )
    _write_run(context, payload, trades)
    return run_id, payload


def _train_and_fold_trades(
    *,
    context: ResearchContext,
    bars: BarSet,
    spec: StrategySpec,
    model: CostModel,
    best_params: dict[str, Any],
    split: dict[str, Any],
    symbol: str,
    timeframe: str,
    run_id: str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any], list[dict[str, Any]]]:
    frame = bars.frame
    initial_cash = float(context.settings["sizing"]["initial_cash"])

    train_slice = frame[frame["date"] <= split["train_end"]].reset_index(drop=True)
    train_result = run_backtest(
        train_slice,
        spec,
        symbol=symbol,
        timeframe=timeframe,
        settings=context.settings,
        costs=model,
        params=best_params,
        start=train_slice["date"].iloc[0],
        end=split["train_end"],
    )
    train_trades = build_trades(
        train_result,
        train_slice,
        run_id=run_id,
        fold_id="train",
        symbol=symbol,
        costs=model,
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
            symbol=symbol,
            timeframe=timeframe,
            settings=context.settings,
            costs=model,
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
            symbol=symbol,
            costs=model,
        )
        parts.append(fold_trades)
        fold_summary = summary_metrics(fold_trades, initial_cash)
        fold_metrics.append(
            {
                "fold_id": fold["fold_id"],
                "start": fold["start"].isoformat(),
                "end": fold["end"].isoformat(),
                "trades": fold_summary["trades"],
                "net_pnl": fold_summary["net_pnl"],
                "pybroker": _metrics_payload(result),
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
    symbol: str,
    timeframe: str,
    strategy: str,
    params: dict[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    trials: int | None = None,
    sampler: str | None = None,
    max_tolerable_loss: float | None = None,
    root: Path = PROJECT_ROOT,
    context: ResearchContext | None = None,
) -> tuple[str, dict[str, Any]]:
    context = context or ResearchContext.load(root)
    configure_output(quiet=True)
    reset_registry()
    spec, model, bars = _spec(context, strategy, symbol, timeframe, params, start=start, end=end)
    outcome: OptimizationOutcome = run_optimize(
        bars.pybroker_frame(),
        spec,
        symbol=symbol,
        timeframe=timeframe,
        settings=context.settings,
        costs=model,
        trials=trials,
        sampler=sampler,
    )
    split = split_test_folds(
        bars.frame["date"],
        training_fraction=float(context.settings["validation"]["training_fraction"]),
        test_folds=int(context.settings["validation"]["test_folds"]),
    )
    run_id = _new_run_id()
    all_trades, test_trades, train_summary, fold_metrics = _train_and_fold_trades(
        context=context,
        bars=bars,
        spec=spec,
        model=model,
        best_params=outcome.best_params,
        split=split,
        symbol=symbol,
        timeframe=timeframe,
        run_id=run_id,
    )
    if not all_trades.empty:
        all_trades["run_id"] = run_id
    loss_limit = (
        float(max_tolerable_loss)
        if max_tolerable_loss is not None
        else float(context.settings["validation"]["max_tolerable_loss"])
    )
    validation = validate_trades(
        test_trades,
        bars.frame,
        split=split,
        model=model,
        settings=context.settings,
        timeframe=timeframe,
        max_tolerable_loss=loss_limit,
    )
    summary = summary_metrics(test_trades, float(context.settings["sizing"]["initial_cash"]))
    payload = _run_payload(
        run_id=run_id,
        mode="optimize",
        symbol=symbol,
        timeframe=timeframe,
        strategy=strategy,
        params=outcome.best_params,
        bars=bars,
        model=model,
        settings=context.settings,
        trades=all_trades,
        summary=summary,
        validation=validation,
        optimization={
            "sampler": str(sampler or context.settings["optimize"]["sampler"]),
            "trials": int(trials or context.settings["optimize"]["trials"]),
            "best_params": outcome.best_params,
            "best_internal_params": outcome.internal_params,
            "best_score": outcome.best_score,
            "train_fraction": float(context.settings["validation"]["training_fraction"]),
            "note": (
                "Parameters are optimized on the first 25% and scored on "
                "three sequential test folds."
            ),
        },
        train_summary=train_summary,
        pybroker_metrics=_metrics_payload(outcome.result.result),
        fold_metrics=fold_metrics,
    )
    _write_run(context, payload, all_trades)
    return run_id, payload


def run_walkforward_job(
    *,
    symbol: str,
    timeframe: str,
    strategy: str,
    params: dict[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    windows: int | None = None,
    train_fraction: float | None = None,
    root: Path = PROJECT_ROOT,
    context: ResearchContext | None = None,
) -> tuple[str, dict[str, Any]]:
    context = context or ResearchContext.load(root)
    configure_output(quiet=True)
    reset_registry()
    spec, model, bars = _spec(context, strategy, symbol, timeframe, params, start=start, end=end)
    result = run_walkforward(
        bars.pybroker_frame(),
        spec,
        symbol=symbol,
        timeframe=timeframe,
        settings=context.settings,
        costs=model,
        params=params,
        windows=windows,
        train_fraction=train_fraction,
    )
    trades = build_trades(
        result,
        bars.frame,
        run_id="pending",
        fold_id="walkforward",
        symbol=symbol,
        costs=model,
    )
    run_id = _new_run_id()
    if not trades.empty:
        trades["run_id"] = run_id
    summary = summary_metrics(trades, float(context.settings["sizing"]["initial_cash"]))
    payload = _run_payload(
        run_id=run_id,
        mode="walkforward",
        symbol=symbol,
        timeframe=timeframe,
        strategy=strategy,
        params=spec.public_params(spec.internal_params(params)),
        bars=bars,
        model=model,
        settings=context.settings,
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
            "windows": int(windows or context.settings["walkforward"]["windows"]),
            "train_fraction": float(
                train_fraction
                if train_fraction is not None
                else context.settings["walkforward"]["train_fraction"]
            ),
        },
        pybroker_metrics=_metrics_payload(result),
    )
    _write_run(context, payload, trades)
    return run_id, payload
