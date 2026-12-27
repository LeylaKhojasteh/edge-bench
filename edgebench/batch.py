"""Independent multi-symbol Backtest comparison.

A batch is a set of separate single-symbol Backtest runs with one shared
strategy, fixed parameters, timeframe, and date range. It never shares capital
or positions between symbols and never produces a Candidate/Reject verdict.
"""

from __future__ import annotations

import copy
import html
import json
import math
import statistics
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from edgebench.config import PROJECT_ROOT, reports_dir, runs_dir
from edgebench.costs import load_cost_model
from edgebench.data import available_timeframes
from edgebench.research import ResearchContext, run_backtest_job

BATCH_MODE = "batch_backtest"
_METRIC_KEYS = (
    "trades",
    "net_pnl",
    "profit_factor",
    "win_rate",
    "expectancy",
    "max_drawdown_pct",
    "sharpe",
    "costs",
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return str(value)
    return value


def _new_batch_id() -> str:
    return f"b-{uuid.uuid4().hex[:12]}"


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _batches_dir(root: Path = PROJECT_ROOT) -> Path:
    return runs_dir(root) / "batches"


def _metrics_from_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    return {key: _json_safe(summary.get(key)) for key in _METRIC_KEYS}


def _batch_summary(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    successful = [item for item in items if item.get("ok")]
    net = [float(item["metrics"].get("net_pnl") or 0.0) for item in successful]
    pfs = [
        float(item["metrics"]["profit_factor"])
        for item in successful
        if item["metrics"].get("profit_factor") is not None
    ]
    return {
        "successful": len(successful),
        "failed": len(items) - len(successful),
        "profitable": sum(1 for value in net if value > 0),
        "unprofitable": sum(1 for value in net if value < 0),
        "median_profit_factor": float(statistics.median(pfs)) if pfs else None,
    }


def write_batch_report(batch: Mapping[str, Any], destination: Path) -> None:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for item in batch.get("items") or []:
        metrics = item.get("metrics") or {}
        run_id = item.get("run_id") or "—"
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(item.get('symbol', '')))}</td>"
            f"<td>{html.escape(str(run_id))}</td>"
            f"<td>{'ok' if item.get('ok') else 'failed'}</td>"
            f"<td>{html.escape(str(metrics.get('trades', '')))}</td>"
            f"<td>{html.escape(str(metrics.get('net_pnl', '')))}</td>"
            f"<td>{html.escape(str(metrics.get('profit_factor', '')))}</td>"
            f"<td>{html.escape(str(metrics.get('win_rate', '')))}</td>"
            f"<td>{html.escape(str(metrics.get('expectancy', '')))}</td>"
            f"<td>{html.escape(str(metrics.get('max_drawdown_pct', '')))}</td>"
            f"<td>{html.escape(str(metrics.get('sharpe', '')))}</td>"
            f"<td>{html.escape(str(metrics.get('costs', '')))}</td>"
            f"<td>{html.escape(str(item.get('error') or ''))}</td>"
            "</tr>"
        )
    summary = batch.get("summary") or {}
    meta = (
        f"{html.escape(str(batch.get('strategy', '')))} · "
        f"{html.escape(str(batch.get('timeframe', '')))} · "
        f"{html.escape(str(batch.get('start', '')))} → "
        f"{html.escape(str(batch.get('end', '')))}"
    )
    counts = (
        f"Successful: {summary.get('successful', 0)} · "
        f"Failed: {summary.get('failed', 0)} · "
        f"Profitable: {summary.get('profitable', 0)} · "
        f"Unprofitable: {summary.get('unprofitable', 0)} · "
        f"Median PF: {html.escape(str(summary.get('median_profit_factor')))}"
    )
    headers = (
        "<tr><th>Symbol</th><th>Run</th><th>Status</th><th>Trades</th>"
        "<th>Net P&amp;L</th><th>PF</th><th>Win rate</th><th>Expectancy</th>"
        "<th>Max DD %</th><th>Sharpe</th><th>Costs</th><th>Error</th></tr>"
    )
    content = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Batch Backtest Comparison — {html.escape(str(batch.get("batch_id", "")))}</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #111827; }}
table {{ border-collapse: collapse; width: 100%; font-size: 0.9rem; }}
th, td {{ border: 1px solid #d1d5db; padding: 0.45rem 0.55rem; text-align: left; }}
th {{ background: #f3f4f6; }}
.muted {{ color: #6b7280; }}
</style>
</head>
<body>
<h1>Batch Backtest Comparison</h1>
<p class="muted">{meta}</p>
<p>{counts}</p>
<table>
<thead>{headers}</thead>
<tbody>{"".join(rows)}</tbody>
</table>
</body>
</html>
"""
    destination.write_text(content, encoding="utf-8")


def run_batch_backtest_job(
    *,
    symbols: Sequence[str],
    timeframe: str,
    strategy: str,
    params: Mapping[str, Any] | None = None,
    start: Any = None,
    end: Any = None,
    notional: float | None = None,
    root: Path = PROJECT_ROOT,
    context: ResearchContext | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
) -> tuple[str, dict[str, Any]]:
    values = tuple(dict.fromkeys(str(item) for item in symbols))
    if len(values) < 2:
        raise ValueError("Batch backtest requires at least two unique symbols")
    if not str(timeframe).strip():
        raise ValueError("Batch backtest requires a timeframe")
    if start is None or end is None:
        raise ValueError("Batch backtest requires explicit start and end dates")
    if pd.Timestamp(start) >= pd.Timestamp(end):
        raise ValueError("Batch backtest start must be before end")

    context = context or ResearchContext.load(root)
    output_root = context.root
    batch_id = _new_batch_id()
    created_at = _now()
    items: list[dict[str, Any]] = []
    total = len(values)
    for index, symbol in enumerate(values, start=1):
        item: dict[str, Any] = {
            "symbol": symbol,
            "run_id": None,
            "ok": False,
            "error": None,
            "metrics": {},
        }
        try:
            if timeframe not in available_timeframes(symbol, root=context.root):
                raise ValueError(f"timeframe {timeframe!r} is not available for {symbol}")
            model = load_cost_model(context.costs, symbol)
            if not model.complete:
                missing = ", ".join(model.missing_material)
                raise ValueError(f"incomplete cost model for {symbol}: {missing}")
            symbol_context = ResearchContext(
                settings=copy.deepcopy(context.settings),
                costs=context.costs,
                strategies=context.strategies,
                instruments=context.instruments,
                root=context.root,
            )
            run_id, payload = run_backtest_job(
                symbols=[symbol],
                timeframe=timeframe,
                strategy=strategy,
                params=dict(params) if params is not None else None,
                start=start,
                end=end,
                notional=notional,
                context=symbol_context,
            )
            item["ok"] = True
            item["run_id"] = run_id
            item["metrics"] = _metrics_from_summary(payload.get("summary") or {})
        except Exception as exc:  # noqa: BLE001 - one symbol must not stop the batch
            item["error"] = f"{type(exc).__name__}: {exc}"
        items.append(item)
        if on_progress is not None:
            on_progress(index, total, symbol)

    batch: dict[str, Any] = {
        "batch_id": batch_id,
        "created_at": created_at,
        "mode": BATCH_MODE,
        "strategy": strategy,
        "timeframe": timeframe,
        "params": _json_safe(dict(params)) if params is not None else {},
        "start": _json_safe(start),
        "end": _json_safe(end),
        "symbols": list(values),
        "settings": _json_safe(context.settings),
        "sizing": _json_safe(context.settings.get("sizing", {})),
        "items": items,
        "summary": _batch_summary(items),
    }
    directory = _batches_dir(output_root)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{batch_id}.json").write_text(
        json.dumps(batch, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report_destination = reports_dir(output_root) / f"{batch_id}.html"
    write_batch_report(batch, report_destination)
    return batch_id, batch


def list_batches(root: Path = PROJECT_ROOT) -> list[dict[str, Any]]:
    directory = _batches_dir(root)
    if not directory.exists():
        return []
    batches: list[dict[str, Any]] = []
    for path in directory.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict) and payload.get("batch_id"):
            batches.append(payload)
    batches.sort(key=lambda payload: str(payload.get("created_at", "")), reverse=True)
    return batches


def load_batch(batch_id: str, root: Path = PROJECT_ROOT) -> dict[str, Any] | None:
    path = _batches_dir(root) / f"{batch_id}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None
