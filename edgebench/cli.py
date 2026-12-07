"""Command line entry point for the PyBroker research bench."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from edgebench.config import PROJECT_ROOT, reports_dir, runs_dir
from edgebench.data import available_timeframes, list_datasets
from edgebench.labels import display_status
from edgebench.report import write_report
from edgebench.research import (
    ResearchContext,
    run_backtest_job,
    run_optimize_job,
    run_walkforward_job,
)


def _parse_param(value: str) -> tuple[str, Any]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("parameters must look like name=value")
    name, raw = value.split("=", 1)
    name = name.strip()
    if not name:
        raise argparse.ArgumentTypeError("parameter name cannot be empty")
    try:
        parsed: Any = json.loads(raw)
    except json.JSONDecodeError:
        parsed = raw
    return name, parsed


def _params(values: list[str] | None) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for value in values or []:
        name, parsed = _parse_param(value)
        result[name] = parsed
    return result


def _require_strategy(context: ResearchContext, args: argparse.Namespace) -> bool:
    if args.strategy in context.strategies:
        return True
    available = ", ".join(sorted(context.strategies))
    print(
        f"Unknown strategy {args.strategy!r}. Available: {available}",
        file=sys.stderr,
    )
    return False


def _display_status(payload: dict[str, Any]) -> str:
    status = str((payload.get("validation") or {}).get("verdict", {}).get("status", "UNSCORED"))
    return display_status(status)


def _console_label(value: Any) -> str:
    return str(value).replace("·", "/")


def _print_summary(payload: dict[str, Any], root: Path = PROJECT_ROOT) -> None:
    summary = payload.get("summary", {})
    verdict = (payload.get("validation") or {}).get("verdict", {})
    print(f"name:      {_console_label(payload.get('label', payload['run_id']))}")
    print(f"run:       {payload['run_id']}")
    print(f"mode:      {payload['mode']}")
    print(f"symbol:    {payload['symbol']} {payload['timeframe']}")
    print(f"strategy:  {payload['strategy']} {payload.get('params', {})}")
    print(f"trades:    {summary.get('trades')}")
    print(f"gross:     {summary.get('gross_pnl')}")
    print(f"costs:     {summary.get('costs')}")
    print(f"net:       {summary.get('net_pnl')}")
    print(f"profit_fct:{summary.get('profit_factor')}")
    print(f"win_rate:  {summary.get('win_rate')}")
    print(f"expectancy:{summary.get('expectancy')}")
    print(f"drawdown:  {summary.get('max_drawdown')} ({summary.get('max_drawdown_pct')}%)")
    if verdict:
        print(f"decision:  {_display_status(payload)} - {verdict.get('summary', '')}")
        for reason in verdict.get("reasons", []):
            print(f"  - {reason}")
    print(f"report:    {reports_dir(root) / (payload['run_id'] + '.html')}")


def _add_run_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--symbol", action="append", required=True, help="repeat for multi-symbol")
    parser.add_argument("--timeframe", required=True)
    parser.add_argument(
        "--strategy",
        required=True,
        help="Built-in or plugin strategy name",
    )
    parser.add_argument("--param", action="append", default=[], help="name=value, repeatable")
    parser.add_argument("--notional", type=float, help="legacy fixed-value sizing")
    parser.add_argument("--size-mode", choices=["target_percent", "value", "amount"])
    parser.add_argument("--size-percent", type=float)
    parser.add_argument("--size-value", type=float)
    parser.add_argument("--size-amount", type=float)
    parser.add_argument("--position-mode", choices=["default", "long_only", "short_only"])
    parser.add_argument("--max-long", type=int)
    parser.add_argument("--max-short", type=int)
    parser.add_argument("--leverage", type=float)
    parser.add_argument("--interest-rate", type=float)
    parser.add_argument("--rotation", action="store_true", default=None)
    parser.add_argument("--no-rotation", action="store_false", dest="rotation")
    parser.add_argument("--worst-rank-held", type=int)
    parser.add_argument("--stop-loss", type=float)
    parser.add_argument("--take-profit", type=float)
    parser.add_argument("--trailing-stop", type=float)
    parser.add_argument("--hold-bars", type=int)
    parser.add_argument("--entry-order", choices=["market", "limit"])
    parser.add_argument("--exit-order", choices=["market", "limit"])
    parser.add_argument("--limit-offset-bps", type=float)
    parser.add_argument("--timeout-bars", type=int)
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT)


def _apply_overrides(context: ResearchContext, args: argparse.Namespace) -> None:
    sizing = context.settings.setdefault("sizing", {})
    if args.notional is not None:
        sizing.update({"mode": "value", "value": args.notional})
    if args.size_mode:
        sizing["mode"] = args.size_mode
    if args.size_percent is not None:
        sizing["target_percent"] = args.size_percent
    if args.size_value is not None:
        sizing["value"] = args.size_value
    if args.size_amount is not None:
        sizing["amount"] = args.size_amount
    execution = context.settings.setdefault("execution", {})
    if args.position_mode:
        execution["position_mode"] = args.position_mode
    if args.max_long is not None:
        execution["max_long_positions"] = args.max_long
    if args.max_short is not None:
        execution["max_short_positions"] = args.max_short
    if args.leverage is not None:
        execution["leverage"] = args.leverage
    if args.interest_rate is not None:
        execution["interest_rate"] = args.interest_rate
    if args.rotation is not None:
        execution["rotation"] = args.rotation
    if args.worst_rank_held is not None:
        execution["worst_rank_held"] = args.worst_rank_held
    risk = execution.setdefault("risk", {})
    if args.stop_loss is not None:
        risk["stop_loss_pct"] = args.stop_loss
    if args.take_profit is not None:
        risk["take_profit_pct"] = args.take_profit
    if args.trailing_stop is not None:
        risk["trailing_stop_pct"] = args.trailing_stop
    if args.hold_bars is not None:
        risk["hold_bars"] = args.hold_bars
    orders = execution.setdefault("orders", {})
    if args.entry_order:
        orders["entry_type"] = args.entry_order
    if args.exit_order:
        orders["exit_type"] = args.exit_order
    if args.limit_offset_bps is not None:
        orders["limit_offset_bps"] = args.limit_offset_bps
    if args.timeout_bars is not None:
        orders["timeout_bars"] = args.timeout_bars
    optimize = context.settings.setdefault("optimize", {})
    if getattr(args, "score", None):
        optimize["score"] = args.score
    if getattr(args, "opt_windows", None) is not None:
        optimize["windows"] = args.opt_windows


def _cmd_backtest(args: argparse.Namespace) -> int:
    context = ResearchContext.load(args.root)
    if not _require_strategy(context, args):
        return 2
    _apply_overrides(context, args)
    run_id, payload = run_backtest_job(
        symbols=args.symbol,
        timeframe=args.timeframe,
        strategy=args.strategy,
        params=_params(args.param),
        start=args.start,
        end=args.end,
        notional=args.notional,
        root=args.root,
        context=context,
    )
    _print_summary(payload, root=args.root)
    return 0


def _cmd_optimize(args: argparse.Namespace) -> int:
    context = ResearchContext.load(args.root)
    if not _require_strategy(context, args):
        return 2
    _apply_overrides(context, args)
    run_id, payload = run_optimize_job(
        symbols=args.symbol,
        timeframe=args.timeframe,
        strategy=args.strategy,
        params=_params(args.param),
        start=args.start,
        end=args.end,
        trials=args.trials,
        sampler=args.sampler,
        max_tolerable_loss=args.max_loss,
        train_fraction=args.train_fraction,
        test_folds=args.folds,
        score=args.score,
        opt_windows=args.opt_windows,
        notional=args.notional,
        root=args.root,
        context=context,
    )
    _print_summary(payload, root=args.root)
    return 0


def _cmd_walkforward(args: argparse.Namespace) -> int:
    context = ResearchContext.load(args.root)
    if not _require_strategy(context, args):
        return 2
    _apply_overrides(context, args)
    run_id, payload = run_walkforward_job(
        symbols=args.symbol,
        timeframe=args.timeframe,
        strategy=args.strategy,
        params=_params(args.param),
        start=args.start,
        end=args.end,
        windows=args.windows,
        train_fraction=args.train_fraction,
        notional=args.notional,
        root=args.root,
        context=context,
    )
    _print_summary(payload, root=args.root)
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    path = runs_dir(args.root) / "index.jsonl"
    if not path.exists():
        print("No runs yet.")
        return 0
    rows = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    for row in rows[-args.limit :]:
        label = _console_label(
            row.get("label")
            or (
                f"{row.get('symbol', '')} {row.get('timeframe', '')} / "
                f"{str(row.get('mode', '')).title()} / {row.get('run_id', '')}"
            )
        )
        print(
            f"{label}  {row.get('created_at', '')}  "
            f"{row.get('trades', ''):>4} trades  "
            f"net {row.get('net_pnl', '')}  "
            f"{display_status(str(row.get('verdict', 'UNSCORED')))}"
        )
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    path = runs_dir(args.root) / args.run_id / "run.json"
    if not path.exists():
        print(f"Unknown run: {args.run_id}", file=sys.stderr)
        return 2
    payload = json.loads(path.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        _print_summary(payload, root=args.root)
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    run_dir = runs_dir(args.root) / args.run_id
    source = run_dir / "run.json"
    if not source.exists():
        print(f"Unknown run: {args.run_id}", file=sys.stderr)
        return 2
    output = reports_dir(args.root) / f"{args.run_id}.html"
    write_report(source, output)
    print(output)
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    app = Path(__file__).with_name("web.py")
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app),
        "--server.address",
        args.address,
        "--server.port",
        str(args.port),
    ]
    if args.headless:
        command.append("--server.headless=true")
    environment = os.environ.copy()
    root = str(args.root.resolve())
    environment["PYTHONPATH"] = root + os.pathsep + environment.get("PYTHONPATH", "")
    return subprocess.call(command, cwd=root, env=environment)


def _cmd_data(args: argparse.Namespace) -> int:
    if args.symbol:
        print(" ".join(available_timeframes(args.symbol, args.root)))
        return 0
    for row in list_datasets(args.root):
        print(f"{row['symbol']:10} {row['timeframe']:4} {row['bytes']:>12,} bytes  {row['path']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="edgebench",
        description=(
            "Local PyBroker research bench: explicit costs, walkforward and guarded optimization."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    backtest = sub.add_parser("backtest", help="Run a fixed-parameter backtest")
    _add_run_args(backtest)
    backtest.add_argument("--start")
    backtest.add_argument("--end")
    backtest.set_defaults(func=_cmd_backtest)

    optimize = sub.add_parser(
        "optimize", help="Optimize on the first 25% and validate three test folds"
    )
    _add_run_args(optimize)
    optimize.add_argument("--start")
    optimize.add_argument("--end")
    optimize.add_argument("--trials", type=int)
    optimize.add_argument("--sampler", choices=["tpe", "grid", "random"])
    optimize.add_argument("--max-loss", type=float)
    optimize.add_argument("--train-fraction", type=float)
    optimize.add_argument("--folds", type=int)
    optimize.add_argument(
        "--score",
        choices=[
            "return_drawdown",
            "profit_factor",
            "sharpe",
            "sortino",
            "expectancy",
            "total_return",
        ],
    )
    optimize.add_argument("--opt-windows", type=int)
    optimize.set_defaults(func=_cmd_optimize)

    walkforward = sub.add_parser("walkforward", help="Run native PyBroker walkforward")
    _add_run_args(walkforward)
    walkforward.add_argument("--start")
    walkforward.add_argument("--end")
    walkforward.add_argument("--windows", type=int)
    walkforward.add_argument("--train-fraction", type=float)
    walkforward.set_defaults(func=_cmd_walkforward)

    listing = sub.add_parser("list", help="List stored runs")
    listing.add_argument("--limit", type=int, default=20)
    listing.add_argument("--root", type=Path, default=PROJECT_ROOT)
    listing.set_defaults(func=_cmd_list)

    show = sub.add_parser("show", help="Show a stored run")
    show.add_argument("run_id")
    show.add_argument("--json", action="store_true")
    show.add_argument("--root", type=Path, default=PROJECT_ROOT)
    show.set_defaults(func=_cmd_show)

    report = sub.add_parser("report", help="Regenerate the HTML report")
    report.add_argument("run_id")
    report.add_argument("--root", type=Path, default=PROJECT_ROOT)
    report.set_defaults(func=_cmd_report)

    data = sub.add_parser("data", help="List local datasets or timeframes for a symbol")
    data.add_argument("--symbol")
    data.add_argument("--root", type=Path, default=PROJECT_ROOT)
    data.set_defaults(func=_cmd_data)

    serve = sub.add_parser("serve", help="Launch the Streamlit research desk")
    serve.add_argument("--port", type=int, default=8501)
    serve.add_argument("--address", default="127.0.0.1")
    serve.add_argument("--headless", action="store_true")
    serve.add_argument("--root", type=Path, default=PROJECT_ROOT)
    serve.set_defaults(func=_cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
