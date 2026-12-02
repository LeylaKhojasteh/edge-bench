# ruff: noqa: E501
"""Streamlit research desk styled after the Stockview dark terminal."""

from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from edgebench.config import PROJECT_ROOT, reports_dir, runs_dir
from edgebench.data import (
    available_symbols,
    available_timeframes,
    list_datasets,
    load_bars,
)
from edgebench.labels import display_status
from edgebench.research import (
    ResearchContext,
    run_backtest_job,
    run_optimize_job,
    run_walkforward_job,
)

st.set_page_config(
    page_title="Edge Bench",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

ACCENT = "#00E5FF"
ACCENT2 = "#A855F7"
GREEN = "#34D399"
RED = "#F87171"
AMBER = "#FBBF24"
MUTED = "#9AA4B2"

NAV = ["🏠 Dashboard", "🧪 New run", "🧾 Runs", "🗄️ Data"]


def _css() -> str:
    return """
<style>
div[data-testid="stAppViewContainer"] {
    background:
        radial-gradient(1200px 600px at 15% 0%, #00E5FF22, transparent 60%),
        radial-gradient(900px 500px at 85% 10%, #A855F722, transparent 55%),
        #070A12;
}
section[data-testid="stSidebar"] > div {
    background: rgba(5, 8, 16, 0.92);
    border-right: 1px solid rgba(0, 229, 255, 0.22);
}
section[data-testid="stSidebar"] .block-container {
    padding-top: 1.2rem;
}
section[data-testid="stSidebar"] [data-testid="stRadioOption"] {
    padding: 0.32rem 0.15rem;
}
section[data-testid="stSidebar"] [data-testid="stRadioOption"] p {
    font-size: 1.05rem !important;
    line-height: 1.4 !important;
}
header [data-testid="stBaseButton-header"] {
    display: none !important;
}
h1, h2, h3, h4 { color: #E6EAF2 !important; letter-spacing: -0.02em; }
p, label, .stMarkdown { color: #E6EAF2; }
[data-testid="stCaptionContainer"] { color: #9AA4B2; }
[data-testid="stWidgetLabel"] p { color: #9AA4B2; }

@keyframes fadeInUp {
    from { opacity: 0; transform: translateY(12px); }
    to { opacity: 1; transform: translateY(0); }
}
@keyframes fadeIn {
    from { opacity: 0; }
    to { opacity: 1; }
}

.hero {
    background: linear-gradient(90deg, #00E5FF22, #A855F722);
    border: 1px solid rgba(0,229,255,0.28);
    border-radius: 18px;
    padding: 16px;
    margin: 0.1rem 0 0.85rem;
    box-shadow: 0 10px 30px rgba(0,0,0,0.20);
    animation: fadeInUp 0.5s ease-out;
}
.hero h1 { margin: 0; font-size: 1.75rem; letter-spacing: 0.2px; }
.hero .tagline { margin-top: 0.35rem; color: #9AA4B2; font-size: 0.98rem; }

.brand {
    color: #E6EAF2;
    font-size: 1.05rem;
    font-weight: 900;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    margin-bottom: 0.15rem;
}
.brand-sub { color: #9AA4B2; font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase; }

.symbol-banner {
    border-radius: 18px;
    border: 1px solid rgba(0,229,255,0.28);
    background: linear-gradient(90deg, #00E5FF1f, #A855F71f);
    padding: 14px 16px;
    box-shadow: 0 10px 26px rgba(0,0,0,0.16);
    margin: 0.25rem 0 0.75rem;
    animation: fadeInUp 0.45s ease-out 0.1s both;
}
.symbol-banner .label { font-size: 0.78rem; color: #9AA4B2; text-transform: uppercase; letter-spacing: 0.1em; }
.symbol-banner .value { font-size: 2.05rem; font-weight: 900; letter-spacing: 0.04em; line-height: 1.05; }
.symbol-banner .sub { margin-top: 6px; font-size: 0.9rem; color: #E6EAF2; opacity: 0.9; }

div[data-testid="stMetric"] {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(0,229,255,0.28);
    border-radius: 16px;
    padding: 14px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.18);
    animation: fadeInUp 0.4s ease-out both;
    min-height: 104px;
}
div[data-testid="stMetric"]:nth-child(1) { animation-delay: 0.05s; }
div[data-testid="stMetric"]:nth-child(2) { animation-delay: 0.10s; }
div[data-testid="stMetric"]:nth-child(3) { animation-delay: 0.15s; }
div[data-testid="stMetric"]:nth-child(4) { animation-delay: 0.20s; }
div[data-testid="stMetricLabel"] { color: #9AA4B2; }
div[data-testid="stMetricValue"] { color: #E6EAF2; font-weight: 900; }

.st-key-equity_card {
    border-radius: 18px;
    border: 1px solid rgba(0,229,255,0.28);
    background: rgba(255,255,255,0.06);
    padding: 8px;
    box-shadow: 0 10px 30px rgba(0,0,0,0.18);
    animation: fadeIn 0.5s ease-out 0.15s both;
}

div[data-testid="stDataFrame"] {
    border-radius: 14px;
    overflow: hidden;
    border: 1px solid rgba(0,229,255,0.28);
    width: 100% !important;
    max-width: 100% !important;
}
div[data-testid="stDataFrame"] > div { width: 100% !important; }
div[data-testid="stDataFrame"] iframe { width: 100% !important; }

.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
    background: linear-gradient(90deg, #00E5FF, #A855F7) !important;
    color: #050810 !important;
    border: 0 !important;
    border-radius: 12px !important;
    padding: 10px 16px !important;
    font-weight: 900 !important;
}
.stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover {
    filter: brightness(1.08);
}

.verdict {
    border-radius: 16px;
    border: 1px solid rgba(0,229,255,0.28);
    background: rgba(255,255,255,0.06);
    padding: 16px 18px;
    margin: 0.2rem 0 0.9rem;
    animation: fadeInUp 0.4s ease-out;
}
.verdict .eyebrow { color: #9AA4B2; font-size: 0.72rem; letter-spacing: 0.12em; text-transform: uppercase; }
.verdict .status { font-size: 1.65rem; font-weight: 900; letter-spacing: 0.06em; margin: 2px 0 6px; }
.verdict.paper { border-color: rgba(52,211,153,0.45); }
.verdict.paper .status { color: #34D399; }
.verdict.reject { border-color: rgba(248,113,113,0.45); }
.verdict.reject .status { color: #F87171; }
.verdict.inconclusive { border-color: rgba(251,191,36,0.45); }
.verdict.inconclusive .status { color: #FBBF24; }
.verdict.unscored .status { color: #9AA4B2; }

.small-muted { color: #9AA4B2; font-size: 12px; }
.eyebrow { color: #9AA4B2; font-size: 0.72rem; letter-spacing: 0.12em; text-transform: uppercase; }
.section-title { font-size: 1.05rem; font-weight: 800; margin: 0.9rem 0 0.45rem; color: #E6EAF2; }

footer { visibility: hidden; }

@media (max-width: 900px) {
    .st-key-split [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
    .st-key-split [data-testid="stColumn"] {
        flex: 1 1 100% !important;
        min-width: 100% !important;
    }
}
@media (max-width: 768px) {
    .hero { padding: 12px; }
    .hero h1 { font-size: 1.25rem; }
    .hero .tagline { font-size: 0.85rem; }
    .symbol-banner { padding: 10px 12px; }
    .symbol-banner .value { font-size: 1.4rem; }
    .symbol-banner .sub { font-size: 0.8rem; }
    .verdict .status { font-size: 1.25rem; }
    div[data-testid="stMetric"] { padding: 10px; border-radius: 12px; min-height: 92px; }
}
@media (max-width: 480px) {
    .hero h1 { font-size: 1.1rem; }
    .symbol-banner .value { font-size: 1.2rem; }
}
</style>
"""


def _formatter(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return html.escape(str(value))


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _load_index() -> list[dict[str, Any]]:
    path = runs_dir() / "index.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return sorted(rows, key=lambda row: str(row.get("created_at", "")), reverse=True)


def _load_run(run_id: str) -> dict[str, Any] | None:
    return _read_json(runs_dir() / run_id / "run.json")


def _load_trades(run_id: str) -> pd.DataFrame:
    path = runs_dir() / run_id / "trades.csv"
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except (OSError, pd.errors.ParserError):
        return pd.DataFrame()


def _verdict(payload: dict[str, Any]) -> dict[str, Any]:
    return (payload.get("validation") or {}).get("verdict", {}) or {}


def _status(payload: dict[str, Any]) -> str:
    return str(_verdict(payload).get("status", "UNSCORED"))


def _status_class(status: str) -> str:
    return {
        "PAPER-TEST": "paper",
        "REJECT": "reject",
        "INCONCLUSIVE": "inconclusive",
    }.get(status, "unscored")


def _status_label(payload: dict[str, Any]) -> str:
    return display_status(_status(payload))


def _row_status(row: dict[str, Any]) -> str:
    return display_status(str(row.get("verdict", "UNSCORED")))


def _verdict_summary(payload: dict[str, Any]) -> str:
    status = _status(payload)
    if status == "UNSCORED":
        if payload.get("mode") == "backtest":
            return (
                "This is one full-range backtest. It shows what happened in this range, "
                "but it does not test the setup on unseen data. Run Optimize to score it "
                "on the 25% train + 3 test folds."
            )
        return (
            "This is PyBroker's native walkforward output for fixed parameters. It is a "
            "useful method check, but it is not the guarded decision. Run Optimize for the "
            "25% train + 3 test-fold verdict."
        )
    return str(_verdict(payload).get("summary", "No summary was recorded."))


STRATEGY_LABELS = {
    "ema_cross": "EMA Cross",
    "rsi_reversion": "RSI Reversion",
}
MODE_LABELS = {
    "backtest": "Backtest",
    "optimize": "Optimize",
    "walkforward": "Walkforward",
}


def _run_label(payload: dict[str, Any]) -> str:
    label = payload.get("label")
    if label:
        return str(label)
    strategy = STRATEGY_LABELS.get(
        str(payload.get("strategy", "")),
        str(payload.get("strategy", "")).replace("_", " ").title(),
    )
    mode = MODE_LABELS.get(str(payload.get("mode", "")), str(payload.get("mode", "")).title())
    parts = [f"{payload.get('symbol', '')} {payload.get('timeframe', '')}", strategy, mode]
    params = payload.get("params") or {}
    if params:
        rendered = []
        for key, value in params.items():
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            rendered.append(f"{key}={value}")
        parts.append(", ".join(rendered))
    return " / ".join(part for part in parts if part.strip())


def _row_label(row: dict[str, Any]) -> str:
    if row.get("label"):
        return str(row["label"])
    payload = _load_run(str(row.get("run_id", "")))
    if payload:
        return _run_label(payload)
    return f"{row.get('symbol', '')} {row.get('timeframe', '')} / {str(row.get('mode', '')).title()} / {row.get('run_id', '')}"


def _badge(status: str) -> str:
    return f'<span class="status">{html.escape(status)}</span>'


def _currency(payload: dict[str, Any]) -> str:
    return str((payload.get("cost_model") or {}).get("currency", ""))


def _date(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return html.escape(str(value))


def _render_hero() -> None:
    st.markdown(
        """
        <div class="hero">
            <h1>📈 Edge Bench</h1>
            <div class="tagline">PyBroker research · chronological test folds · cost-aware verdicts</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="small-muted">Local research only. No broker, no live orders, no investment advice.</div>',
        unsafe_allow_html=True,
    )


def _render_verdict(payload: dict[str, Any]) -> None:
    verdict = _verdict(payload)
    status = _status(payload)
    label = _status_label(payload)
    summary = html.escape(_verdict_summary(payload))
    st.markdown(
        f"""
        <div class="verdict {_status_class(status)}">
            <div class="eyebrow">Decision</div>
            {_badge(label)}
            <p>{summary}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    reasons = verdict.get("reasons", [])
    if reasons:
        with st.expander("Why", expanded=False):
            for reason in reasons:
                st.write(f"- {reason}")


def _equity_figure(frame: pd.DataFrame) -> go.Figure:
    data = frame.copy()
    data["date"] = pd.to_datetime(data["fill_time"], errors="coerce")
    data = data.dropna(subset=["date", "equity"]).sort_values("date")
    figure = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.72, 0.28],
        vertical_spacing=0.04,
    )
    figure.add_trace(
        go.Scatter(
            x=data["date"],
            y=data["equity"],
            mode="lines",
            name="Equity",
            line={"color": ACCENT, "width": 2.2},
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=data["date"],
            y=data["drawdown"],
            mode="lines",
            name="Drawdown",
            line={"color": "rgba(248,113,113,0.85)", "width": 1.4},
            fill="tozeroy",
            fillcolor="rgba(248,113,113,0.18)",
        ),
        row=2,
        col=1,
    )
    figure.update_layout(
        template="plotly_dark",
        height=410,
        margin={"l": 8, "r": 8, "t": 8, "b": 8},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        hovermode="x unified",
    )
    figure.update_xaxes(showgrid=False, linecolor="rgba(154,164,178,0.18)")
    figure.update_yaxes(gridcolor="rgba(154,164,178,0.12)", zeroline=False)
    return figure


def _render_equity(run_id: str) -> None:
    path = runs_dir() / run_id / "equity.csv"
    if not path.exists():
        st.caption("No equity curve stored for this run.")
        return
    try:
        frame = pd.read_csv(path)
    except (OSError, pd.errors.ParserError):
        st.caption("Equity curve could not be read.")
        return
    if frame.empty:
        st.caption("No closed trades, so there is no equity curve.")
        return
    st.plotly_chart(
        _equity_figure(frame),
        width="stretch",
        theme=None,
        config={"displayModeBar": False},
        alt="Equity and drawdown over the run",
    )


def _render_metrics(payload: dict[str, Any]) -> None:
    summary = payload.get("summary", {})
    currency = _currency(payload)
    cols = st.columns(4)
    with cols[0]:
        st.metric("Trades", _formatter(summary.get("trades"), 0))
    with cols[1]:
        st.metric(f"Net P&L ({currency})", _formatter(summary.get("net_pnl")))
    with cols[2]:
        st.metric(f"Expectancy ({currency})", _formatter(summary.get("expectancy")))
    with cols[3]:
        st.metric("Max drawdown", f"{_formatter(summary.get('max_drawdown_pct'))}%")


def _render_costs(payload: dict[str, Any]) -> None:
    run_id = str(payload["run_id"])
    trades = _load_trades(run_id)
    if trades.empty:
        st.caption("No trades to decompose.")
        return
    totals = {
        "Spread": float(trades.get("spread_cost", pd.Series(dtype=float)).sum()),
        "Slippage": float(trades.get("slippage_cost", pd.Series(dtype=float)).sum()),
        "Commission": float(trades.get("commission", pd.Series(dtype=float)).sum()),
        "Carry": float(trades.get("carry", pd.Series(dtype=float)).sum()),
    }
    cols = st.columns(2)
    with cols[0]:
        st.metric("Spread", _formatter(totals["Spread"]))
        st.metric("Commission", _formatter(totals["Commission"]))
    with cols[1]:
        st.metric("Slippage", _formatter(totals["Slippage"]))
        st.metric("Carry", _formatter(totals["Carry"]))
    reconstructed = (
        trades["gross_pnl"]
        - trades["spread_cost"]
        - trades["slippage_cost"]
        - trades["commission"]
        - trades["carry"]
    )
    difference = float((reconstructed - trades["net_pnl"]).abs().max())
    st.caption(f"Ledger reconciliation: max difference {difference:.8f}.")


def _render_folds(payload: dict[str, Any]) -> None:
    validation = payload.get("validation") or {}
    folds = validation.get("folds", [])
    if not folds:
        st.caption("This mode has no guarded test folds.")
        return
    frame = pd.DataFrame(folds)
    display = frame[
        [
            "fold_id",
            "start",
            "end",
            "trades",
            "net_pnl",
            "stressed_net_pnl",
            "positive",
            "active_days",
            "max_gap_hours",
        ]
    ].copy()
    display.columns = [
        "Fold",
        "Start",
        "End",
        "Trades",
        "Base net",
        "Stressed net",
        "Positive",
        "Active days",
        "Max gap (h)",
    ]
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        column_config={
            "Base net": st.column_config.NumberColumn(format="%.2f"),
            "Stressed net": st.column_config.NumberColumn(format="%.2f"),
            "Max gap (h)": st.column_config.NumberColumn(format="%.1f"),
        },
        alt="Chronological test folds",
    )


def _render_trades(payload: dict[str, Any]) -> None:
    run_id = str(payload["run_id"])
    trades = _load_trades(run_id)
    if trades.empty:
        st.caption("No closed trades.")
        return
    columns = [
        "fill_time",
        "exit_fill_time",
        "instrument",
        "quantity",
        "reference_entry",
        "executed_entry",
        "executed_exit",
        "net_pnl",
        "exit_reason",
        "bars_held",
        "r_multiple",
    ]
    available = [column for column in columns if column in trades.columns]
    display = trades[available].copy()
    if "fill_time" in display:
        display["fill_time"] = pd.to_datetime(display["fill_time"], errors="coerce")
    if "exit_fill_time" in display:
        display["exit_fill_time"] = pd.to_datetime(display["exit_fill_time"], errors="coerce")
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        column_config={
            "quantity": st.column_config.NumberColumn(format="%.2f"),
            "reference_entry": st.column_config.NumberColumn(format="%.2f"),
            "executed_entry": st.column_config.NumberColumn(format="%.2f"),
            "executed_exit": st.column_config.NumberColumn(format="%.2f"),
            "net_pnl": st.column_config.NumberColumn(format="%.2f"),
            "r_multiple": st.column_config.NumberColumn(format="%.2f"),
        },
        alt="Canonical trade ledger",
    )
    left, right = st.columns(2)
    with left:
        st.download_button(
            "Download trades CSV",
            data=trades.to_csv(index=False).encode("utf-8"),
            file_name=f"{run_id}-trades.csv",
            mime="text/csv",
            width="stretch",
        )
    report = reports_dir() / f"{run_id}.html"
    with right:
        if report.exists():
            st.download_button(
                "Download HTML report",
                data=report.read_bytes(),
                file_name=f"{run_id}.html",
                mime="text/html",
                width="stretch",
            )


def _render_optimization(payload: dict[str, Any]) -> None:
    optimization = payload.get("optimization") or {}
    if payload.get("mode") != "optimize" or not optimization:
        return
    st.markdown('<div class="section-title">Optimization</div>', unsafe_allow_html=True)
    cols = st.columns(3)
    with cols[0]:
        st.metric("Best score", _formatter(optimization.get("best_score")))
    with cols[1]:
        st.metric("Trials", _formatter(optimization.get("trials"), 0))
    with cols[2]:
        st.metric(
            "Training fraction",
            f"{_formatter((optimization.get('train_fraction') or 0) * 100, 0)}%",
        )
    st.caption(
        f"Best parameters: {json.dumps(optimization.get('best_params', {}), ensure_ascii=False)}"
    )


def _render_run_detail(payload: dict[str, Any]) -> None:
    run_id = str(payload["run_id"])
    st.markdown(
        f"""
        <div class="eyebrow">Run detail</div>
        <div class="section-title">{html.escape(_run_label(payload))}</div>
        <div class="small-muted">{html.escape(run_id)}</div>
        """,
        unsafe_allow_html=True,
    )
    _render_verdict(payload)
    _render_metrics(payload)

    st.markdown('<div class="section-title">Equity and drawdown</div>', unsafe_allow_html=True)
    with st.container(key="split"):
        left, right = st.columns([1.65, 1])
        with left:
            with st.container(key="equity_card"):
                _render_equity(run_id)
        with right:
            st.markdown(
                '<div class="section-title">Cost decomposition</div>', unsafe_allow_html=True
            )
            _render_costs(payload)

    _render_optimization(payload)

    st.markdown('<div class="section-title">Test folds</div>', unsafe_allow_html=True)
    _render_folds(payload)

    st.markdown('<div class="section-title">Trade ledger</div>', unsafe_allow_html=True)
    _render_trades(payload)


def _render_dashboard() -> None:
    runs = _load_index()
    if not runs:
        st.info("No runs yet. Start with New run to execute a PyBroker backtest.")
        return
    latest_row = runs[0]
    payload = _load_run(str(latest_row["run_id"]))
    if payload is None:
        st.warning("The latest run index entry is missing its run.json.")
        return
    summary = payload.get("summary", {})
    st.markdown(
        f"""
        <div class="symbol-banner">
            <div class="label">Latest research run</div>
            <div class="value">{html.escape(str(payload.get("symbol", "")))} · {html.escape(str(payload.get("timeframe", "")))}</div>
            <div class="sub">{html.escape(str(payload.get("strategy", "")))} · {html.escape(str(payload.get("mode", "")))} · {_formatter(summary.get("trades"), 0)} trades · net {_formatter(summary.get("net_pnl"))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    cols = st.columns(4)
    with cols[0]:
        st.metric("Stored runs", _formatter(len(runs), 0))
    with cols[1]:
        st.metric("Latest trades", _formatter(summary.get("trades"), 0))
    with cols[2]:
        st.metric("Latest net", _formatter(summary.get("net_pnl")))
    with cols[3]:
        st.metric("Decision", _status_label(payload))

    st.markdown('<div class="section-title">Latest equity</div>', unsafe_allow_html=True)
    with st.container(key="split"):
        left, right = st.columns([1.65, 1])
        with left:
            with st.container(key="equity_card"):
                _render_equity(str(payload["run_id"]))
        with right:
            st.markdown('<div class="section-title">Recent runs</div>', unsafe_allow_html=True)
            recent = pd.DataFrame(
                {
                    "Name": [_row_label(row) for row in runs[:8]],
                    "ID": [str(row.get("run_id", ""))[2:8] for row in runs[:8]],
                    "Trades": [row.get("trades") for row in runs[:8]],
                    "Net": [row.get("net_pnl") for row in runs[:8]],
                    "Decision": [_row_status(row) for row in runs[:8]],
                }
            )
            st.dataframe(
                recent,
                hide_index=True,
                width="stretch",
                column_config={"Net": st.column_config.NumberColumn(format="%.2f")},
                alt="Recent research runs",
            )
            st.markdown('<div class="section-title">Stored data</div>', unsafe_allow_html=True)
            datasets = list_datasets()
            st.caption(f"{len(datasets)} local Parquet datasets · no live market feed")


def _bounds(symbol: str, timeframe: str) -> tuple[dt.date, dt.date]:
    bars = load_bars(symbol, timeframe)
    return bars.start.date(), bars.end.date()


@st.cache_data(show_spinner=False)
def _cached_bounds(symbol: str, timeframe: str) -> tuple[dt.date, dt.date]:
    return _bounds(symbol, timeframe)


def _render_new_run() -> None:
    context = ResearchContext.load(PROJECT_ROOT)
    symbols = available_symbols()
    if not symbols:
        st.error("No local datasets found in data/bars.")
        return
    st.markdown('<div class="section-title">Configure a run</div>', unsafe_allow_html=True)
    top = st.columns([1.2, 1.0, 1.2])
    with top[0]:
        symbol = st.selectbox("Symbol", symbols, key="new_symbol")
    timeframes = available_timeframes(symbol)
    if not timeframes:
        st.error(f"No timeframes found for {symbol}.")
        return
    default_timeframe = "1h" if "1h" in timeframes else timeframes[0]
    with top[1]:
        timeframe = st.selectbox(
            "Timeframe",
            timeframes,
            index=timeframes.index(default_timeframe),
            key="new_timeframe",
        )
    strategies = list(context.strategies)
    with top[2]:
        strategy = st.selectbox("Strategy", strategies, key="new_strategy")

    mode = st.segmented_control(
        "Mode",
        ["Backtest", "Optimize", "Walkforward"],
        default="Backtest",
        key="new_mode",
        width="stretch",
    )
    minimum, maximum = _cached_bounds(symbol, timeframe)
    default_start = max(minimum, maximum - dt.timedelta(days=730))
    strategy_config = context.strategies[strategy]

    with st.form("new_run_form", border=True):
        st.markdown('<div class="eyebrow">Parameters</div>', unsafe_allow_html=True)
        params: dict[str, Any] = {}
        if mode != "Optimize":
            param_cols = st.columns(len(strategy_config.get("params", [])) or 1)
            for column, item in zip(param_cols, strategy_config.get("params", []), strict=False):
                with column:
                    params[item["name"]] = st.number_input(
                        item["name"].title(),
                        min_value=float(item["low"]),
                        max_value=float(item["high"]),
                        value=float(item["default"]),
                        step=float(item["step"]),
                        key=f"param_{strategy}_{item['name']}",
                    )
        else:
            st.caption(
                "Optimize searches the ranges in config/strategies.json on the first 25% of the range."
            )

        date_cols = st.columns(2)
        with date_cols[0]:
            start_date = st.date_input(
                "Start",
                value=default_start,
                min_value=minimum,
                max_value=maximum,
                key="new_start",
            )
        with date_cols[1]:
            end_date = st.date_input(
                "End",
                value=maximum,
                min_value=minimum,
                max_value=maximum,
                key="new_end",
            )

        trials = None
        sampler = None
        max_loss = None
        windows = None
        train_fraction = None
        if mode == "Optimize":
            opt_cols = st.columns(3)
            with opt_cols[0]:
                trials = st.number_input(
                    "Trials",
                    min_value=1,
                    max_value=1000,
                    value=int(context.settings["optimize"]["trials"]),
                    step=10,
                    key="new_trials",
                )
            with opt_cols[1]:
                sampler = st.selectbox(
                    "Sampler",
                    ["tpe", "grid", "random"],
                    index=0,
                    key="new_sampler",
                )
            with opt_cols[2]:
                max_loss = st.number_input(
                    "Max tolerable loss",
                    min_value=0.0,
                    value=float(context.settings["validation"]["max_tolerable_loss"]),
                    step=100.0,
                    key="new_max_loss",
                )
        elif mode == "Walkforward":
            wf_cols = st.columns(2)
            with wf_cols[0]:
                windows = st.number_input(
                    "Windows",
                    min_value=1,
                    max_value=24,
                    value=int(context.settings["walkforward"]["windows"]),
                    step=1,
                    key="new_windows",
                )
            with wf_cols[1]:
                train_fraction = st.number_input(
                    "Train fraction",
                    min_value=0.05,
                    max_value=0.90,
                    value=float(context.settings["walkforward"]["train_fraction"]),
                    step=0.05,
                    key="new_train_fraction",
                )

        submitted = st.form_submit_button("Run PyBroker", width="stretch")

    if not submitted:
        st.caption(
            "Backtest is descriptive. Optimize is the guarded 25% train + 3 test-fold workflow."
        )
        return
    if start_date >= end_date:
        st.error("Start must be before end.")
        return

    try:
        with st.status(f"Running {mode.lower()} on {symbol} {timeframe}", expanded=True) as status:
            st.write("Loaded configuration and data bounds.")
            if mode == "Backtest":
                run_id, payload = run_backtest_job(
                    symbol=symbol,
                    timeframe=timeframe,
                    strategy=strategy,
                    params=params,
                    start=str(start_date),
                    end=str(end_date),
                    context=context,
                )
            elif mode == "Optimize":
                run_id, payload = run_optimize_job(
                    symbol=symbol,
                    timeframe=timeframe,
                    strategy=strategy,
                    start=str(start_date),
                    end=str(end_date),
                    trials=int(trials or context.settings["optimize"]["trials"]),
                    sampler=sampler,
                    max_tolerable_loss=float(max_loss or 0.0),
                    context=context,
                )
            else:
                run_id, payload = run_walkforward_job(
                    symbol=symbol,
                    timeframe=timeframe,
                    strategy=strategy,
                    params=params,
                    start=str(start_date),
                    end=str(end_date),
                    windows=int(windows or context.settings["walkforward"]["windows"]),
                    train_fraction=float(
                        train_fraction
                        if train_fraction is not None
                        else context.settings["walkforward"]["train_fraction"]
                    ),
                    context=context,
                )
            status.update(
                label=f"Run complete: {payload.get('label', run_id)}",
                state="complete",
                expanded=False,
            )
        st.session_state["selected_run"] = run_id
        st.session_state["nav_target"] = "🧾 Runs"
        st.rerun()
    except Exception as exc:  # noqa: BLE001 - the UI must show the actual failure
        st.error(f"Run failed: {type(exc).__name__}: {exc}")


def _render_runs() -> None:
    runs = _load_index()
    if not runs:
        st.info("No runs yet. Start with New run.")
        return
    statuses = sorted({_row_status(row) for row in runs})
    filter_cols = st.columns([1.5, 2.5])
    with filter_cols[0]:
        selected_status = st.multiselect("Decision", statuses, default=statuses)
    filtered = [row for row in runs if _row_status(row) in selected_status]
    if not filtered:
        st.caption("No runs match this filter.")
        return
    display = pd.DataFrame(
        {
            "Name": [_row_label(row) for row in filtered],
            "ID": [str(row.get("run_id", ""))[2:8] for row in filtered],
            "Date": [str(row.get("created_at", ""))[:10] for row in filtered],
            "Trades": [row.get("trades") for row in filtered],
            "Net": [row.get("net_pnl") for row in filtered],
            "Decision": [_row_status(row) for row in filtered],
        }
    )
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        column_config={"Net": st.column_config.NumberColumn(format="%.2f")},
        alt="Stored runs",
    )
    run_ids = [str(row["run_id"]) for row in filtered]
    labels = {str(row["run_id"]): _row_label(row) for row in filtered}
    selected = st.session_state.get("selected_run")
    index = run_ids.index(selected) if selected in run_ids else 0
    run_id = st.selectbox(
        "Open run",
        run_ids,
        index=index,
        key="run_selector",
        format_func=lambda value: f"{labels.get(value, value)} / {value}",
    )
    st.session_state["selected_run"] = run_id
    payload = _load_run(run_id)
    if payload:
        _render_run_detail(payload)


def _render_data() -> None:
    st.markdown('<div class="section-title">Local data</div>', unsafe_allow_html=True)
    datasets = list_datasets()
    if not datasets:
        st.error("No Parquet datasets found in data/bars.")
        return
    frame = pd.DataFrame(datasets)
    st.dataframe(
        frame[["symbol", "timeframe", "bytes", "path"]],
        hide_index=True,
        width="stretch",
        column_config={"bytes": st.column_config.NumberColumn("Bytes", format="%d")},
        alt="Local Parquet datasets",
    )
    st.caption("Local Parquet bar store. No live data provider is connected.")


def main() -> None:
    st.markdown(_css(), unsafe_allow_html=True)
    if "nav_target" in st.session_state:
        st.session_state["nav"] = st.session_state.pop("nav_target")
    with st.sidebar:
        st.markdown('<div class="brand">Edge Bench</div>', unsafe_allow_html=True)
        st.markdown('<div class="brand-sub">PyBroker research desk</div>', unsafe_allow_html=True)
        page = st.radio("Navigation", NAV, key="nav", label_visibility="collapsed")
        st.divider()
        runs = _load_index()
        st.caption(f"{len(runs)} stored runs")
        st.caption("PyBroker / local only")
        if runs:
            st.caption(f"Latest: {_row_label(runs[0])}")
    _render_hero()
    if page == NAV[0]:
        _render_dashboard()
    elif page == NAV[1]:
        _render_new_run()
    elif page == NAV[2]:
        _render_runs()
    else:
        _render_data()


if __name__ == "__main__":
    main()
