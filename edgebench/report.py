# ruff: noqa: E501
"""Small self-contained HTML report for a finished run."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import pandas as pd

from edgebench.labels import display_status as format_status
from edgebench.labels import format_param


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return f"{value:,.{digits}f}"
    return html.escape(str(value))


def _stamp(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return html.escape(str(value))


def _rows(items: list[tuple[str, Any]]) -> str:
    return "".join(
        f"<tr><th>{html.escape(label)}</th><td>{_fmt(value)}</td></tr>" for label, value in items
    )


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    head = "".join(f"<th>{html.escape(item)}</th>" for item in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{_fmt(value)}</td>" for value in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _label(payload: dict[str, Any]) -> str:
    label = payload.get("label")
    if label:
        return str(label)
    strategy = {
        "ema_cross": "EMA Cross",
        "ema_cross_ls": "EMA Cross Long/Short",
        "rsi_reversion": "RSI Reversion",
    }.get(
        str(payload.get("strategy", "")), str(payload.get("strategy", "")).replace("_", " ").title()
    )
    mode = str(payload.get("mode", "")).title()
    parts = [f"{payload.get('symbol', '')} {payload.get('timeframe', '')}", strategy, mode]
    params = payload.get("params") or {}
    if params:
        rendered = []
        for key, value in params.items():
            rendered.append(f"{key}={format_param(value)}")
        parts.append(", ".join(rendered))
    return " / ".join(part for part in parts if part)


def write_report(run_json: Path, output: Path) -> Path:
    payload = json.loads(Path(run_json).read_text(encoding="utf-8"))
    run_dir = Path(run_json).parent
    trades_path = run_dir / "trades.csv"
    trades = pd.read_csv(trades_path) if trades_path.exists() else pd.DataFrame()

    summary = payload.get("summary", {})
    validation = payload.get("validation") or {}
    verdict = validation.get("verdict", {})
    currency = str((payload.get("cost_model") or {}).get("currency", ""))
    drawdown = verdict.get("drawdown") or {}
    status = str(verdict.get("status", "UNSCORED"))
    mode = str(payload.get("mode", ""))
    status_label = format_status(status)
    status_class = {
        "PAPER-TEST": "paper",
        "REJECT": "reject",
        "INCONCLUSIVE": "inconclusive",
        "UNSCORED": "unscored",
    }.get(status, "unscored")
    summary_text = str(verdict.get("summary", ""))
    if status == "UNSCORED" and mode == "backtest":
        summary_text = (
            "This is one full-range backtest. It shows what happened in this range, "
            "but it does not test the setup on unseen data. Run Optimize to score it "
            "on the 25% train + 3 test folds."
        )
    elif status == "UNSCORED":
        summary_text = (
            "This is PyBroker's native walkforward output for fixed parameters. It is a "
            "useful method check, but it is not the guarded decision. Run Optimize for the "
            "25% train + 3 test-fold decision."
        )

    summary_rows = [
        ("Trades", summary.get("trades")),
        ("Net P&L", summary.get("net_pnl")),
        ("Gross P&L", summary.get("gross_pnl")),
        ("Costs", summary.get("costs")),
        ("Expectancy", summary.get("expectancy")),
        ("Win rate", f"{_fmt((summary.get('win_rate') or 0) * 100, 1)}%"),
        ("Profit factor", summary.get("profit_factor")),
        (
            "Max mark-to-market drawdown"
            if drawdown.get("available")
            else "Max closed-trade drawdown",
            f"{_fmt(summary.get('max_drawdown'))} {currency}".strip(),
        ),
        (
            ("Max drawdown % of peak" if drawdown.get("available") else "Max drawdown %"),
            f"{_fmt(summary.get('max_drawdown_pct'), 2)}%",
        ),
    ]
    if drawdown.get("available"):
        if drawdown.get("limit_mode") == "percent":
            limit = f"{_fmt((drawdown.get('limit_pct') or 0) * 100, 2)}% of peak"
        else:
            limit = f"{_fmt(drawdown.get('limit_amount'))} {currency}".strip()
        summary_rows.append(("Drawdown guard limit", limit))
    performance = verdict.get("performance") or {}
    years = float(performance.get("years") or 0.0)
    if years >= 1.0:
        summary_rows.extend(
            [
                ("Annual profit %", f"{_fmt(performance.get('annual_profit_pct'), 2)}%"),
                ("Trades / year", _fmt(performance.get("annual_trades"), 1)),
            ]
        )
    summary_rows.extend(
        [
            ("Sharpe", _fmt(performance.get("sharpe"), 2)),
            ("Sortino", _fmt(performance.get("sortino"), 2)),
            ("Calmar", _fmt(performance.get("calmar"), 2)),
        ]
    )
    if payload.get("mode") == "optimize":
        search = verdict.get("search") or {}
        if search.get("trials"):
            summary_rows.append(("Search", f"Best of {int(search['trials'])} trials"))
        summary_rows.extend(
            [
                (
                    "Best train score",
                    (payload.get("optimization") or {}).get("best_score"),
                ),
                (
                    "Best parameters",
                    json.dumps(
                        (payload.get("optimization") or {}).get("best_params", {}),
                        ensure_ascii=False,
                    ),
                ),
            ]
        )

    folds = validation.get("folds", [])
    fold_table = _table(
        ["Fold", "Start", "End", "Trades", "Net", "Stressed", "Positive"],
        [
            [
                row.get("fold_id"),
                _stamp(row.get("start")),
                _stamp(row.get("end")),
                row.get("trades"),
                row.get("net_pnl"),
                row.get("stressed_net_pnl"),
                row.get("positive"),
            ]
            for row in folds
        ],
    )
    walkforward = payload.get("walkforward") or {}
    walk_windows = walkforward.get("windows") or []
    walk_table = _table(
        [
            "Window",
            "Train start",
            "Train end",
            "Test start",
            "Test end",
            "Bars",
            "Trades",
            "Net",
            "PF",
            "Win rate",
            "Max DD",
        ],
        [
            [
                row.get("window_id"),
                _stamp(row.get("train_start")),
                _stamp(row.get("train_end")),
                _stamp(row.get("start")),
                _stamp(row.get("end")),
                row.get("bars"),
                row.get("trades"),
                row.get("net_pnl"),
                row.get("profit_factor"),
                f"{(row.get('win_rate') or 0) * 100:.1f}%",
                row.get("max_drawdown"),
            ]
            for row in walk_windows
        ],
    )

    if mode == "walkforward" and walk_windows:
        fold_section = "<h2>Walkforward windows</h2>" + walk_table
    else:
        fold_section = "<h2>Test folds</h2>" + (
            fold_table if folds else '<p class="muted">This mode has no guarded test folds.</p>'
        )

    trade_table = ""
    if not trades.empty:
        display = trades.head(300)
        trade_table = _table(
            ["Exit", "Instrument", "Qty", "Entry", "Exit", "Net", "Reason"],
            [
                [
                    _stamp(row.get("exit_fill_time")),
                    row.get("instrument"),
                    row.get("quantity"),
                    row.get("executed_entry"),
                    row.get("executed_exit"),
                    row.get("net_pnl"),
                    row.get("exit_reason"),
                ]
                for row in display.to_dict(orient="records")
            ],
        )

    reasons = verdict.get("reasons", [])
    reasons_html = (
        "<ul>" + "".join(f"<li>{html.escape(str(item))}</li>" for item in reasons) + "</ul>"
        if reasons
        else '<p class="muted">No failed criteria recorded.</p>'
    )
    warnings = payload.get("warnings", [])
    warnings_html = (
        "<ul>" + "".join(f"<li>{html.escape(str(item))}</li>" for item in warnings) + "</ul>"
        if warnings
        else ""
    )

    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(payload["run_id"])} — edge-bench</title>
<style>
:root {{ color-scheme: light; --ink:#181818; --muted:#6b6b6b; --line:#dedbd2; --paper:#f7f5ef; --card:#fffdf8; --blue:#1d5fbf; --green:#167a4a; --red:#a9342b; --amber:#9a6500; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--paper); color:var(--ink); font:15px/1.55 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
main {{ max-width:1100px; margin:0 auto; padding:40px 20px 80px; }}
h1 {{ font-size:clamp(28px,5vw,54px); line-height:1; letter-spacing:-.04em; margin:0 0 8px; }}
h2 {{ font-size:15px; letter-spacing:.08em; text-transform:uppercase; margin:36px 0 12px; border-bottom:1px solid var(--line); padding-bottom:8px; }}
.muted {{ color:var(--muted); }}
.badge {{ display:inline-block; padding:6px 10px; border:1px solid currentColor; font-weight:700; letter-spacing:.08em; }}
.paper {{ color:var(--green); }} .reject {{ color:var(--red); }} .inconclusive {{ color:var(--amber); }} .unscored {{ color:var(--muted); }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px; }}
.card {{ background:var(--card); border:1px solid var(--line); padding:16px; }}
table {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); font-size:13px; }}
th, td {{ text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); vertical-align:top; }}
thead th {{ color:var(--muted); font-weight:600; text-transform:uppercase; letter-spacing:.06em; font-size:11px; }}
tbody tr:last-child td {{ border-bottom:0; }}
.scroll {{ overflow:auto; max-height:560px; border:1px solid var(--line); }}
.scroll table {{ border:0; }}
@media (max-width:640px) {{ main {{ padding:24px 12px 60px; }} }}
</style>
</head>
<body>
<main>
<p class="muted">{html.escape(payload.get("symbol", ""))} · {
        html.escape(payload.get("timeframe", ""))
    } · {html.escape(payload.get("strategy", ""))} · {html.escape(payload.get("mode", ""))}</p>
<h1>{html.escape(_label(payload))}</h1>
<p class="muted">{html.escape(payload["run_id"])}</p>
<p><span class="badge {status_class}">{html.escape(status_label)}</span></p>
<p>{html.escape(summary_text)}</p>

<h2>Run</h2>
<div class="grid">
<div class="card"><table>{
        _rows(
            [
                ("Start", payload.get("start")),
                ("End", payload.get("end")),
                ("Bars", payload.get("bars")),
                ("Data hash", str(payload.get("data_sha256", ""))[:16] + "…"),
                ("Created", payload.get("created_at")),
            ]
        )
    }</table></div>
<div class="card"><table>{_rows(summary_rows)}</table></div>
</div>

<h2>Decision reasons</h2>
{reasons_html}
{warnings_html}

{fold_section}

<h2>Trades</h2>
<div class="scroll">{trade_table if trade_table else '<p class="muted">No closed trades.</p>'}</div>
</main>
</body>
</html>
"""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")
    return output
