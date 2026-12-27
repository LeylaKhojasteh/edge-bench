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

from edgebench.batch import list_batches, load_batch, run_batch_backtest_job
from edgebench.config import PROJECT_ROOT, reports_dir, runs_dir
from edgebench.data import (
    available_symbols,
    available_timeframes,
    list_datasets,
    load_panel,
)
from edgebench.i18n import (
    current_lang,
    help_labels,
    install_streamlit,
    translate_text,
)
from edgebench.labels import display_status, format_param
from edgebench.research import (
    ResearchContext,
    run_backtest_job,
    run_optimize_job,
    run_walkforward_job,
)
from edgebench.settings_ui import render_settings
from edgebench.strategies import (
    PLUGIN_ERRORS,
    PLUGIN_REGISTRY,
    STRATEGY_TEMPLATE,
    import_plugin_source,
)
from edgebench.trades import summary_metrics
from edgebench.validation import walkforward_windows

st.set_page_config(
    page_title="Edge Bench",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)
install_streamlit(st)

ACCENT = "#00E5FF"
ACCENT2 = "#A855F7"
GREEN = "#34D399"
RED = "#F87171"
AMBER = "#FBBF24"
MUTED = "#9AA4B2"

NAV = [
    "\U0001f3e0 Dashboard",
    "\U0001f9ea New run",
    "\U0001f9fe Runs",
    "\U0001f5c4\ufe0f Data",
    "\u2699\ufe0f Settings",
    "\U0001f9e9 Strategies",
]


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
section[data-testid="stSidebar"] p.eb-nav-text {
    display: flex !important;
    align-items: center;
    gap: 6px;
    direction: ltr;
}
section[data-testid="stSidebar"] p.eb-nav-text .eb-icon {
    order: -1;
    margin: 0;
}
section[data-testid="stSidebar"] p.eb-nav-text .eb-label {
    direction: rtl;
    unicode-bidi: isolate;
    text-align: right;
}
section[data-testid="stSidebar"] .stButton > button {
    justify-content: flex-start !important;
    text-align: left !important;
}
section[data-testid="stSidebar"] .stButton > button p.eb-nav-text {
    display: flex !important;
    align-items: center;
    gap: 6px;
    direction: ltr;
    width: 100%;
}
header [data-testid="stBaseButton-header"],
[data-testid="stAppDeployButton"] {
    display: none !important;
}
h1, h2, h3, h4 { color: #E6EAF2 !important; letter-spacing: -0.02em; }
p, label, .stMarkdown { color: #E6EAF2; }
[data-testid="stCaptionContainer"] { color: #9AA4B2; }
[data-testid="stWidgetLabel"] p { color: #9AA4B2; }
label[data-testid="stWidgetLabel"] [data-testid="stTooltipIcon"],
[data-testid="stTooltipIcon"] {
    display: none !important;
}

.preload-overlay {
    position: fixed;
    inset: 0;
    z-index: 999999;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(5, 8, 16, 0.94);
    backdrop-filter: blur(5px);
    opacity: 0;
    visibility: hidden;
    animation: preloadReveal 0.01s linear 0.3s forwards;
}
.preload-panel {
    text-align: center;
    direction: ltr;
}
.preload-brand {
    display: inline-block;
    overflow: hidden;
    white-space: nowrap;
    border-right: 1px solid #00E5FF;
    color: #E6EAF2;
    font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
    font-size: 1.05rem;
    font-weight: 900;
    letter-spacing: 0.12em;
    line-height: 1.2;
    text-transform: uppercase;
    direction: ltr;
    width: 0;
    animation: ebType 3.2s steps(12, end) infinite, ebCaret 0.8s step-end infinite;
}
@keyframes preloadReveal {
    to { opacity: 1; visibility: visible; }
}
@keyframes ebType {
    0% { width: 0; }
    45% { width: 12ch; }
    62% { width: 12ch; }
    100% { width: 0; }
}
@keyframes ebCaret {
    50% { border-color: transparent; }
}

.dash-decision {
    border: 1px solid rgba(0,229,255,0.28);
    border-radius: 20px;
    padding: 22px 24px;
    margin: 0.2rem 0 1rem;
    background:
        radial-gradient(circle at 85% 10%, rgba(168,85,247,0.20), transparent 38%),
        linear-gradient(120deg, rgba(0,229,255,0.10), rgba(255,255,255,0.03));
    box-shadow: 0 18px 44px rgba(0,0,0,0.22);
}
.dash-kicker {
    color: #00E5FF;
    font-size: 0.72rem;
    font-weight: 800;
    letter-spacing: 0.18em;
    text-transform: uppercase;
}
.dash-title {
    color: #F8FAFC;
    font-size: clamp(1.45rem, 2.4vw, 2.15rem);
    font-weight: 900;
    line-height: 1.2;
    margin-top: 8px;
}
.dash-sub { color: #9AA4B2; margin-top: 8px; line-height: 1.6; }
.dash-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 0.5rem 0 1rem; }
.dash-stat {
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 14px;
    padding: 12px 14px;
    background: rgba(255,255,255,0.045);
}
.dash-stat b { display: block; color: #F8FAFC; font-size: 1.35rem; }
.dash-stat span { color: #9AA4B2; font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.08em; }
.funnel-row {
    display: grid;
    grid-template-columns: 130px 44px 1fr;
    align-items: center;
    gap: 10px;
    margin: 8px 0;
    color: #E6EAF2;
    font-size: 0.86rem;
}
.funnel-row b { text-align: right; font-variant-numeric: tabular-nums; }
.funnel-track { height: 9px; border-radius: 999px; background: rgba(255,255,255,0.08); overflow: hidden; }
.funnel-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #00E5FF, #A855F7); }
.candidate-card {
    border: 1px solid rgba(0,229,255,0.24);
    border-radius: 16px;
    padding: 15px;
    background: rgba(255,255,255,0.045);
    min-height: 178px;
}
.candidate-symbol { font-size: 1.15rem; font-weight: 900; color: #F8FAFC; }
.candidate-symbol span { color: #00E5FF; font-size: 0.78rem; margin-left: 6px; }
.candidate-strategy { color: #9AA4B2; font-size: 0.78rem; margin: 3px 0 12px; text-transform: uppercase; letter-spacing: 0.06em; }
.candidate-metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.candidate-metrics b { display: block; color: #F8FAFC; font-size: 0.95rem; }
.candidate-metrics span { color: #9AA4B2; font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.05em; }
.candidate-period { color: #9AA4B2; font-size: 0.72rem; margin-top: 12px; }
@media (max-width: 760px) {
    .dash-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .funnel-row { grid-template-columns: 95px 34px 1fr; font-size: 0.78rem; }
}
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
    padding-top: 10px;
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
    background: linear-gradient(90deg, #006B78, #5A2D86) !important;
    color: #F2F6FF !important;
    border: 1px solid rgba(0,229,255,0.35) !important;
    border-radius: 12px !important;
    padding: 10px 16px !important;
    font-weight: 900 !important;
}
.stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover {
    filter: brightness(1.12);
}

.st-key-nav_menu button {
    justify-content: flex-start !important;
    text-align: left !important;
    direction: ltr !important;
    background: transparent !important;
    border: 0 !important;
    border-radius: 10px !important;
    padding: 2px 6px !important;
    min-height: 29px !important;
    color: #E6EAF2 !important;
    box-shadow: none !important;
}
.st-key-nav_menu button:hover {
    background: rgba(255,255,255,0.06) !important;
}
.st-key-nav_menu button::before {
    content: "";
    width: 13px;
    height: 13px;
    flex: 0 0 13px;
    border: 2px solid #9AA4B2;
    border-radius: 50%;
    margin-right: 8px;
    box-sizing: border-box;
}
.st-key-nav_menu button[kind="primary"]::before {
    border-color: #00E5FF;
    background: #00E5FF;
    box-shadow: inset 0 0 0 3px #070A12;
}
.st-key-nav_menu button p {
    font-size: 0.92rem !important;
    line-height: 1.25 !important;
}
.st-key-nav_menu button p.eb-nav-text {
    display: flex !important;
    align-items: center;
    gap: 6px;
    direction: ltr;
    width: 100%;
}
.st-key-nav_menu button p.eb-nav-text .eb-label {
    direction: rtl;
    unicode-bidi: isolate;
    text-align: right;
}
header[data-testid="stHeader"] {
    display: none !important;
}
section[data-testid="stSidebar"] > div {
    padding-top: 0.35rem !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    padding-top: 0 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    overflow: hidden !important;
}
[data-testid="stSidebarUserContent"] {
    height: auto !important;
    max-height: none !important;
    overflow: visible !important;
}
section[data-testid="stSidebar"] {
    overflow: hidden !important;
}
[data-testid="stSidebarHeader"] {
    display: none !important;
}
[data-testid="stSidebarUserContent"] {
    padding-top: 0 !important;
    padding-bottom: 0 !important;
}
.block-container {
    padding-top: 1.2rem !important;
}
.st-key-score_metric [data-testid="stMetricValue"] {
    font-size: 0.9rem !important;
    font-weight: 700 !important;
    line-height: 1.3 !important;
}
.verdict {
    display: grid;
    grid-template-columns: minmax(0, 1.45fr) minmax(230px, 0.75fr);
    gap: 18px;
    border-radius: 16px;
    border: 1px solid rgba(0,229,255,0.28);
    background: rgba(255,255,255,0.06);
    padding: 16px 18px;
    margin: 0.2rem 0 0.9rem;
    animation: fadeInUp 0.4s ease-out;
}
.verdict-main { min-width: 0; }
.verdict-checks {
    border-left: 1px solid rgba(255,255,255,0.10);
    padding-left: 16px;
    min-width: 0;
}
.verdict-checks-title {
    color: #9AA4B2;
    font-size: 0.72rem;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    margin-bottom: 8px;
}
.verdict-checks ul { list-style: none; padding: 0; margin: 0; }
.verdict-checks li {
    display: flex;
    gap: 7px;
    align-items: flex-start;
    font-size: 0.78rem;
    line-height: 1.45;
    margin: 5px 0;
    color: #CBD5E1;
}
.verdict-checks li.ok { color: #34D399; }
.verdict-checks li.bad { color: #F87171; }
@media (max-width: 800px) {
    .verdict { grid-template-columns: 1fr; }
    .verdict-checks { border-left: 0; border-top: 1px solid rgba(255,255,255,0.10); padding: 12px 0 0; }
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

.workspace {
    margin-top: 4px;
    padding: 5px 6px;
    border: 1px solid rgba(0,229,255,0.18);
    border-radius: 12px;
    background: rgba(255,255,255,0.04);
}
.workspace-title {
    color: #9AA4B2;
    font-size: 0.68rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    margin-bottom: 8px;
}
.workspace-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 4px;
    direction: ltr;
    text-align: center;
}
.workspace-item {
    color: #9AA4B2;
    font-size: 0.62rem;
    white-space: nowrap;
    text-align: center;
    direction: rtl;
    unicode-bidi: plaintext;
}
.workspace-value {
    display: block;
    color: #E6EAF2;
    font-size: 0.88rem;
    font-weight: 800;
    text-align: center;
}
    margin-top: 10px;
    padding-top: 8px;
    border-top: 1px solid rgba(154,164,178,0.18);
    color: #9AA4B2;
    font-size: 0.72rem;
}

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


def _rtl_css() -> str:
    return """
<style>
.stApp p,
.stApp label,
.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4,
.stApp [data-testid="stMarkdownContainer"],
.stApp [data-testid="stCaptionContainer"],
.stApp [data-testid="stMetricLabel"],
.stApp [data-testid="stWidgetLabel"] p,
.stApp [data-testid="stExpander"] summary p,
.stApp [data-baseweb="tab"] p {
    direction: rtl;
    text-align: right;
    unicode-bidi: embed;
}
.stApp button p {
    direction: rtl;
    text-align: center;
    unicode-bidi: embed;
}
.stApp input,
.stApp textarea,
.stApp code,
.stApp pre,
.stApp [data-testid="stDataFrame"],
.stApp .js-plotly-plot {
    direction: ltr;
    text-align: left;
}
.stApp .hero,
.stApp .symbol-banner,
.stApp .st-key-nav_menu button {
    justify-content: flex-start !important;
    text-align: left !important;
    direction: ltr !important;
    background: transparent !important;
    border: 0 !important;
    border-radius: 10px !important;
    padding: 2px 6px !important;
    min-height: 29px !important;
    color: #E6EAF2 !important;
    box-shadow: none !important;
}
.st-key-nav_menu button:hover {
    background: rgba(255,255,255,0.06) !important;
}
.st-key-nav_menu button::before {
    content: "";
    width: 13px;
    height: 13px;
    flex: 0 0 13px;
    border: 2px solid #9AA4B2;
    border-radius: 50%;
    margin-right: 8px;
    box-sizing: border-box;
}
.st-key-nav_menu button[kind="primary"]::before {
    border-color: #00E5FF;
    background: #00E5FF;
    box-shadow: inset 0 0 0 3px #070A12;
}
.st-key-nav_menu button p {
    font-size: 0.92rem !important;
    line-height: 1.25 !important;
}
.st-key-nav_menu button p.eb-nav-text {
    display: flex !important;
    align-items: center;
    gap: 6px;
    direction: ltr;
    width: 100%;
}
.st-key-nav_menu button p.eb-nav-text .eb-label {
    direction: rtl;
    unicode-bidi: isolate;
    text-align: right;
}
.verdict { text-align: right; }
.stApp .workspace { direction: rtl; text-align: right; }
section[data-testid="stSidebar"] [data-testid="stRadioOption"] { direction: ltr; }
section[data-testid="stSidebar"] [data-testid="stRadioOption"] p { direction: ltr; text-align: right; unicode-bidi: plaintext; }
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


STRATEGY_LABELS: dict[str, str] = {}
MODE_LABELS = {
    "backtest": "Backtest",
    "optimize": "Optimize",
    "walkforward": "Walkforward",
}


def _run_label(payload: dict[str, Any]) -> str:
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
            rendered.append(f"{key}={format_param(value)}")
        parts.append(", ".join(rendered))
    return " / ".join(part for part in parts if part.strip())


def _run_scope(payload: dict[str, Any]) -> str:
    mode = MODE_LABELS.get(str(payload.get("mode", "")), str(payload.get("mode", "")).title())
    symbols = ", ".join(
        str(symbol) for symbol in (payload.get("symbols") or [payload.get("symbol", "")]) if symbol
    )
    timeframe = str(payload.get("timeframe", ""))
    start = _stamp(payload.get("start"))
    end = _stamp(payload.get("end"))
    return f"{translate_text(mode)} · {symbols} · {timeframe} · {start} → {end}"


def _row_label(row: dict[str, Any]) -> str:
    payload = _load_run(str(row.get("run_id", "")))
    if payload:
        return _run_label(payload)
    return f"{row.get('symbol', '')} {row.get('timeframe', '')} / {str(row.get('mode', '')).title()} / {row.get('run_id', '')}"


def _badge(status: str) -> str:
    return f'<span class="status">{html.escape(status)}</span>'


def _currency(payload: dict[str, Any]) -> str:
    models = payload.get("cost_models") or {}
    currencies = sorted(
        {str(model.get("currency", "")) for model in models.values() if model.get("currency")}
    )
    if currencies:
        return "/".join(currencies)
    return str((payload.get("cost_model") or {}).get("currency", ""))


def _date(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return html.escape(str(value))


def _stamp(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return html.escape(str(value))


def _created(value: Any) -> str:
    if not value:
        return "—"
    return f"{_stamp(value)} UTC"


def _render_verdict(payload: dict[str, Any]) -> None:
    verdict = _verdict(payload)
    status = _status(payload)
    label = _status_label(payload)
    summary = html.escape(_verdict_summary(payload))
    criteria = verdict.get("criteria") or {}
    checks = "".join(
        f'<li class="{"ok" if passed else "bad"}">{"✓" if passed else "✗"} '
        f"<span>{html.escape(name)}</span></li>"
        for name, passed in criteria.items()
    )
    checks_html = (
        f'<div class="verdict-checks"><div class="verdict-checks-title">'
        f"{'معیارها' if current_lang() == 'fa' else 'Checks'}</div>"
        f"<ul>{checks}</ul></div>"
        if checks
        else ""
    )
    st.markdown(
        f"""
        <div class="verdict {_status_class(status)}">
            <div class="verdict-main">
                <div class="eyebrow">Decision</div>
                {_badge(label)}
                <p>{summary}</p>
            </div>
            {checks_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
    search = verdict.get("search") or {}
    if search.get("trials"):
        trials = int(search["trials"])
        st.caption(
            f"بهترین از {trials} تلاش" if current_lang() == "fa" else f"Best of {trials} trials"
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


def _run_help(key: str) -> str:
    texts = {
        "trades": ("تعداد معاملات بسته‌شده", "Number of closed trades."),
        "gross": ("سود/ضرر قبل از کسر هزینه‌ها", "Profit/loss before costs."),
        "net": (
            "سود/ضرر بعد از اسپرد، اسلیپیج، کمیسیون و هزینهٔ نگهداری",
            "Profit/loss after spread, slippage, commission, and carry.",
        ),
        "pf": (
            "سود ناخالص تقسیم بر ضرر ناخالص؛ بالای 1 یعنی سودده",
            "Gross profit divided by gross loss; above 1 is profitable.",
        ),
        "costs": ("مجموع هزینه‌های معاملات", "Total trading costs."),
        "expectancy": ("میانگین سود/ضرر خالص هر معامله", "Average net profit/loss per trade."),
        "win": ("درصد معاملات سودده", "Share of profitable trades."),
        "dd": ("بیشترین افت equity از سقف تا کف", "Largest equity peak-to-trough decline."),
        "annual_profit": (
            "سود خالص سالانه‌شده نسبت به سرمایه",
            "Net profit annualized as a share of capital.",
        ),
        "annual_trades": ("میانگین تعداد معاملات در سال", "Average number of trades per year."),
        "sharpe": (
            "بازده تعدیل‌شده بر نوسان؛ سالانه‌شده با تقویم همان دارایی",
            "Return adjusted for volatility, annualized on the asset's calendar.",
        ),
        "sortino": (
            "بازده تعدیل‌شده فقط بر نوسان منفی",
            "Return adjusted for downside volatility.",
        ),
        "calmar": ("سود سالانه تقسیم بر حداکثر افت", "Annual profit divided by maximum drawdown."),
    }
    fa, en = texts.get(key, ("", ""))
    return fa if current_lang() == "fa" else en


def _render_metrics(payload: dict[str, Any]) -> None:
    summary = payload.get("summary", {})
    currency = _currency(payload)
    first = st.columns(4)
    with first[0]:
        st.metric("Trades", _formatter(summary.get("trades"), 0))
    with first[1]:
        st.metric(f"Gross P&L ({currency})", _formatter(summary.get("gross_pnl")))
    with first[2]:
        st.metric(f"Net P&L ({currency})", _formatter(summary.get("net_pnl")))
    with first[3]:
        st.metric("Profit Factor", _formatter(summary.get("profit_factor"), 3))
    second = st.columns(4)
    with second[0]:
        st.metric(f"Costs ({currency})", _formatter(summary.get("costs")))
    with second[1]:
        st.metric(
            f"Expectancy ({currency})",
            _formatter(summary.get("expectancy")),
        )
    with second[2]:
        st.metric(
            "Win rate",
            f"{_formatter((summary.get('win_rate') or 0) * 100, 1)}%",
        )
    with second[3]:
        st.metric("Max drawdown", f"{_formatter(summary.get('max_drawdown_pct'))}%")


def _render_performance(payload: dict[str, Any]) -> None:
    verdict = _verdict(payload)
    performance = verdict.get("performance") or {}
    if not performance:
        return
    years = float(performance.get("years") or 0.0)
    if performance:
        cols = st.columns(5)
        index = 0
    if performance and years >= 1.0:
        with cols[index]:
            st.metric(
                "Annual profit",
                f"{_formatter(performance.get('annual_profit_pct'))}%",
            )
        index += 1
        with cols[index]:
            st.metric(
                "Trades / year",
                _formatter(performance.get("annual_trades"), 1),
            )
        index += 1
    if performance:
        with cols[index]:
            st.metric("Sharpe", _formatter(performance.get("sharpe"), 2))
        index += 1
        with cols[index]:
            st.metric("Sortino", _formatter(performance.get("sortino"), 2))
        index += 1
        with cols[index]:
            st.metric("Calmar", _formatter(performance.get("calmar"), 2))
    st.caption(
        "شارپ و افت از منحنی پیوستهٔ دورهٔ تست محاسبه شده‌اند."
        if current_lang() == "fa"
        else "Sharpe and drawdown use the continuous test-period equity curve."
    )
    drawdown = verdict.get("drawdown") or {}
    if drawdown.get("available"):
        currency = _currency(payload)
        if drawdown.get("limit_mode") == "percent":
            limit = f"{_formatter((drawdown.get('limit_pct') or 0) * 100, 2)}% of peak"
        else:
            limit = f"{_formatter(drawdown.get('limit_amount'))} {currency}"
        label = (
            f"حداکثر افت: {_formatter(drawdown.get('amount'))} {currency} "
            f"({_formatter(drawdown.get('pct'), 2)}% از قله) · سقف: {limit}"
            if current_lang() == "fa"
            else (
                f"Max DD: {_formatter(drawdown.get('amount'))} {currency} "
                f"({_formatter(drawdown.get('pct'), 2)}% of peak) · limit: {limit}"
            )
        )
        st.caption(label)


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


def _render_folds(payload: dict[str, Any]) -> None:
    validation = payload.get("validation") or {}
    folds = validation.get("folds", [])
    if not folds:
        st.caption("This mode has no guarded test folds.")
        return
    trades = _load_trades(str(payload["run_id"]))
    profit_factors: list[float | None] = []
    for fold in folds:
        subset = trades[trades["fold_id"] == fold["fold_id"]] if not trades.empty else trades
        if subset.empty:
            profit_factors.append(None)
            continue
        net = subset["net_pnl"].astype(float)
        losses = abs(float(net[net < 0].sum()))
        profit_factors.append(float(net[net > 0].sum()) / losses if losses else None)
    frame = pd.DataFrame(folds)
    frame["profit_factor"] = profit_factors
    display = frame[
        [
            "fold_id",
            "start",
            "end",
            "trades",
            "net_pnl",
            "profit_factor",
            "stressed_net_pnl",
            "positive",
            "active_days",
            "max_gap_hours",
        ]
    ].copy()
    display["start"] = display["start"].map(_stamp)
    display["end"] = display["end"].map(_stamp)
    display.columns = [
        "Fold",
        "Start",
        "End",
        "Trades",
        "Base net",
        "PF",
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
            "PF": st.column_config.NumberColumn(format="%.3f"),
            "Stressed net": st.column_config.NumberColumn(format="%.2f"),
            "Max gap (h)": st.column_config.NumberColumn(format="%.1f"),
        },
        alt="Chronological test folds",
    )


def _walkforward_window_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    stored = (payload.get("walkforward") or {}).get("windows")
    if stored:
        return stored
    settings = payload.get("settings") or {}
    optimization = payload.get("optimization") or {}
    windows = int(
        optimization.get("windows") or (settings.get("walkforward") or {}).get("windows") or 3
    )
    train_fraction = float(
        optimization.get("train_fraction")
        or (settings.get("walkforward") or {}).get("train_fraction")
        or 0.25
    )
    try:
        panel = load_panel(
            payload.get("symbols") or [payload["symbol"]],
            payload["timeframe"],
            start=payload.get("start"),
            end=payload.get("end"),
        )
        definitions = walkforward_windows(
            panel.frame,
            windows=windows,
            training_fraction=train_fraction,
        )
    except Exception:  # noqa: BLE001 - old runs must remain viewable
        return []
    trades = _load_trades(str(payload["run_id"]))
    initial_cash = float((settings.get("sizing") or {}).get("initial_cash", 100_000.0))
    rows = []
    for window in definitions:
        subset = (
            trades[
                (pd.to_datetime(trades["fill_time"]) >= window["start"])
                & (pd.to_datetime(trades["fill_time"]) <= window["end"])
            ]
            if not trades.empty
            else trades
        )
        stats = summary_metrics(subset, initial_cash)
        rows.append(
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
    return rows


def _render_walkforward(payload: dict[str, Any]) -> None:
    windows = _walkforward_window_rows(payload)
    if not windows:
        st.caption("No walkforward windows stored for this run.")
        return
    frame = pd.DataFrame(windows)
    display = frame[
        [
            "window_id",
            "train_start",
            "train_end",
            "start",
            "end",
            "bars",
            "trades",
            "net_pnl",
            "profit_factor",
            "win_rate",
            "max_drawdown",
            "max_drawdown_pct",
        ]
    ].copy()
    display["win_rate"] = display["win_rate"].astype(float) * 100.0
    for column in ("train_start", "train_end", "start", "end"):
        display[column] = display[column].map(_stamp)
    display.columns = [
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
        "Max DD %",
    ]
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        column_config={
            "Net": st.column_config.NumberColumn(format="%.2f"),
            "PF": st.column_config.NumberColumn(format="%.3f"),
            "Win rate": st.column_config.NumberColumn(format="%.1f%%"),
            "Max DD": st.column_config.NumberColumn(format="%.2f"),
            "Max DD %": st.column_config.NumberColumn(format="%.2f%%"),
        },
        alt="Walkforward windows",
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
        "initial_stop_loss",
        "initial_risk",
        "r_multiple",
        "risk_basis",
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
            "fill_time": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
            "exit_fill_time": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
            "quantity": st.column_config.NumberColumn(format="%.2f"),
            "reference_entry": st.column_config.NumberColumn(format="%.2f"),
            "executed_entry": st.column_config.NumberColumn(format="%.2f"),
            "executed_exit": st.column_config.NumberColumn(format="%.2f"),
            "net_pnl": st.column_config.NumberColumn(format="%.2f"),
            "initial_stop_loss": st.column_config.NumberColumn(format="%.2f"),
            "initial_risk": st.column_config.NumberColumn(format="%.2f"),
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


def _render_artifacts(payload: dict[str, Any]) -> None:
    artifacts = payload.get("artifacts") or {}
    if not artifacts:
        return
    st.markdown('<div class="section-title">PyBroker artifacts</div>', unsafe_allow_html=True)
    st.caption("CSV reports — open in Excel or any spreadsheet.")
    directory = runs_dir() / str(payload["run_id"])
    columns = st.columns(3)
    for index, (label, filename) in enumerate(artifacts.items()):
        path = directory / filename
        if not path.exists():
            continue
        if label.startswith("signals_"):
            display_label = f"Signals {label.removeprefix('signals_')}"
        else:
            display_label = label.replace("_", " ").title()
        with columns[index % 3]:
            st.download_button(
                display_label,
                data=path.read_bytes(),
                file_name=filename,
                mime="text/csv",
                width="stretch",
            )


def _render_optimization(payload: dict[str, Any]) -> None:
    optimization = payload.get("optimization") or {}
    if payload.get("mode") != "optimize" or not optimization:
        return
    st.markdown('<div class="section-title">Optimization</div>', unsafe_allow_html=True)
    cols = st.columns(6)
    with cols[0]:
        st.metric("Best train score", _formatter(optimization.get("best_score")))
    with cols[1]:
        st.metric("Test PF", _formatter((payload.get("summary") or {}).get("profit_factor"), 3))
    with cols[2]:
        st.metric("Trials", _formatter(optimization.get("trials"), 0))
    with cols[3]:
        st.metric(
            "Training fraction",
            f"{_formatter((optimization.get('train_fraction') or 0) * 100, 0)}%",
        )
    with cols[4]:
        with st.container(key="score_metric"):
            st.metric("Score", str(optimization.get("score", "")))
    with cols[5]:
        st.metric("Windows", _formatter(optimization.get("windows"), 0))
    best_params = optimization.get("best_params") or {}
    st.caption(
        "Best parameters: "
        + ", ".join(f"{key}={format_param(value)}" for key, value in best_params.items())
    )
    window_results = optimization.get("window_results") or []
    if window_results:
        st.dataframe(
            pd.DataFrame(window_results),
            hide_index=True,
            width="stretch",
            alt="Per-window optimization results",
        )


def _render_bootstrap(payload: dict[str, Any]) -> None:
    bootstrap = payload.get("bootstrap")
    if not bootstrap:
        return
    with st.expander("Bootstrap confidence intervals", expanded=False):
        intervals = bootstrap.get("conf_intervals") or []
        if intervals:
            st.dataframe(
                pd.DataFrame(intervals),
                hide_index=True,
                width="stretch",
                alt="Bootstrap confidence intervals",
            )
        drawdown = bootstrap.get("drawdown_conf") or []
        if drawdown:
            st.caption("Drawdown confidence intervals")
            st.dataframe(
                pd.DataFrame(drawdown),
                hide_index=True,
                width="stretch",
                alt="Bootstrap drawdown confidence intervals",
            )
        if not intervals and not drawdown:
            st.json(bootstrap)


def _render_run_detail(payload: dict[str, Any]) -> None:
    run_id = str(payload["run_id"])
    st.markdown(
        f"""
        <div class="eyebrow">Run detail</div>
        <div class="section-title">{html.escape(_run_label(payload))}</div>
        <div class="small-muted">{html.escape(_run_scope(payload))}</div>
        <div class="small-muted">{html.escape(run_id)} · {html.escape(_created(payload.get("created_at")))}</div>
        """,
        unsafe_allow_html=True,
    )
    _render_verdict(payload)
    actions = st.columns(2)
    with actions[0]:
        if st.button(
            "Optimize this setup",
            key=f"clone_optimize_{run_id}",
            width="stretch",
        ):
            _clone_to_new_run(run_id, "Optimize")
    with actions[1]:
        if st.button(
            "Walkforward this setup",
            key=f"clone_walkforward_{run_id}",
            width="stretch",
        ):
            _clone_to_new_run(run_id, "Walkforward")
    _render_metrics(payload)
    if payload.get("mode") == "optimize":
        st.caption(
            "??? ??????? ????? ??????? ????? ???? ?? ????? ?? ?????? ????????? ?????? ????? ????? ?? ????? ???? ???? ???."
            if current_lang() == "fa"
            else "These cards are out-of-sample test folds with the best parameters; the training period is excluded."
        )
    _render_performance(payload)

    if payload.get("mode") == "optimize":
        st.caption(
            "?????? equity ? ???? ??????? ???? ????? ????? ? ??????? ????? ???? ???????? ???? ??? ??????? ????? ?? ???? ???????."
            if current_lang() == "fa"
            else "The equity chart and trade ledger include training and test folds; the cards above are test-only."
        )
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

    if payload.get("mode") == "walkforward":
        st.markdown(
            '<div class="section-title">Walkforward windows</div>',
            unsafe_allow_html=True,
        )
        _render_walkforward(payload)
    _render_optimization(payload)
    _render_bootstrap(payload)
    if payload.get("mode") != "walkforward":
        st.markdown('<div class="section-title">Test folds</div>', unsafe_allow_html=True)
        _render_folds(payload)

    st.markdown('<div class="section-title">Trade ledger</div>', unsafe_allow_html=True)
    _render_trades(payload)
    _render_artifacts(payload)


def _render_dashboard() -> None:
    runs = _load_index()
    records: list[dict[str, Any]] = []
    for row in runs:
        payload = _load_run(str(row.get("run_id", "")))
        if payload is None:
            continue
        summary = payload.get("summary") or {}
        verdict = _verdict(payload)
        performance = verdict.get("performance") or {}
        settings = payload.get("settings") or {}
        sizing = settings.get("sizing") or payload.get("sizing") or {}
        initial_cash = float(sizing.get("initial_cash", 1000.0) or 1000.0)
        net_pct = float(summary.get("net_pnl") or 0.0) / initial_cash * 100.0
        annual = performance.get("annual_profit_pct")
        records.append(
            {
                "run_id": str(row.get("run_id", "")),
                "symbol": str(payload.get("symbol", "")),
                "timeframe": str(payload.get("timeframe", "")),
                "strategy": str(payload.get("strategy", "")),
                "start": str(payload.get("start", ""))[:10],
                "end": str(payload.get("end", ""))[:10],
                "trades": summary.get("trades"),
                "net_pct": net_pct,
                "annual": float(annual) if annual is not None else net_pct,
                "annual_label": "Annual" if annual is not None else "Return",
                "dd": summary.get("max_drawdown_pct"),
                "pf": summary.get("profit_factor"),
                "verdict": str(verdict.get("status") or row.get("verdict") or "UNSCORED"),
                "status": _row_status(row),
            }
        )

    candidates = [row for row in records if row["verdict"] == "PAPER-TEST"]
    rejected = [row for row in records if row["verdict"] == "REJECT"]
    needs_data = [row for row in records if row["verdict"] == "INCONCLUSIVE"]

    if current_lang() == "fa":
        decision_title = f"{len(candidates)} کاندید آمادهٔ paper test"
        decision_sub = (
            f"از {len(records)} اجرا، {len(rejected)} ایده رد شده و "
            f"{len(needs_data)} ایده هنوز داده یا شواهد کافی ندارد."
        )
    else:
        decision_title = f"{len(candidates)} candidate(s) ready for paper test"
        decision_sub = (
            f"Across {len(records)} runs, {len(rejected)} ideas were rejected and "
            f"{len(needs_data)} still need more evidence."
        )
    st.markdown(
        f"""
        <div class="dash-decision">
            <div class="dash-title">{decision_title}</div>
            <div class="dash-sub">{decision_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button(
        translate_text("New run"),
        key="dashboard_new_run",
        type="primary",
        width="stretch",
    ):
        st.session_state["nav_target"] = NAV[1]
        st.rerun()

    stats = [
        (translate_text("Runs"), len(records)),
        (translate_text("Candidates"), len(candidates)),
        (translate_text("Rejected"), len(rejected)),
        (translate_text("Needs more data"), len(needs_data)),
    ]
    st.markdown(
        '<div class="dash-stats">'
        + "".join(
            f'<div class="dash-stat"><b>{value}</b><span>{html.escape(label)}</span></div>'
            for label, value in stats
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f'<div class="section-title">{translate_text("Candidate spotlight")}</div>',
        unsafe_allow_html=True,
    )
    if candidates:
        top = sorted(candidates, key=lambda row: row["annual"], reverse=True)[:3]
        card_cols = st.columns(len(top))
        for index, row in enumerate(top):
            with card_cols[index]:
                with st.container(border=True):
                    st.markdown(
                        f"""
                        <div class="candidate-card">
                            <div class="candidate-symbol">{html.escape(row["symbol"])} <span>{html.escape(row["timeframe"])}</span></div>
                            <div class="candidate-strategy">{html.escape(row["strategy"])}</div>
                            <div class="candidate-metrics">
                                <div><b>{_formatter(row["annual"])}%</b><span>{row["annual_label"]}</span></div>
                                <div><b>{_formatter(row["dd"])}%</b><span>Max DD</span></div>
                                <div><b>{_formatter(row["pf"], 2)}</b><span>PF</span></div>
                            </div>
                            <div class="candidate-period">{html.escape(row["start"])} to {html.escape(row["end"])} · {_formatter(row["trades"], 0)} trades</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        translate_text("Open run"),
                        key=f"dashboard_open_{row['run_id']}",
                        width="stretch",
                    ):
                        _open_run_state(row["run_id"])
                        st.rerun()
    else:
        st.caption(
            "هنوز کاندید تأییدشده‌ای وجود ندارد. یک Optimize جدید اجرا کن."
            if current_lang() == "fa"
            else "No confirmed candidate yet. Start a new Optimize run."
        )

    st.markdown(
        f'<div class="section-title">{translate_text("Research pipeline")}</div>',
        unsafe_allow_html=True,
    )
    total = max(len(records), 1)
    funnel = [
        (translate_text("Runs"), len(records)),
        (translate_text("Candidates"), len(candidates)),
        (translate_text("Rejected"), len(rejected)),
        (translate_text("Needs more data"), len(needs_data)),
    ]
    funnel_html = "".join(
        f'<div class="funnel-row"><span>{html.escape(label)}</span><b>{value}</b>'
        f'<div class="funnel-track"><div class="funnel-fill" style="width:{value / total * 100:.1f}%"></div></div></div>'
        for label, value in funnel
    )
    st.markdown(funnel_html, unsafe_allow_html=True)


def _bounds(symbols: tuple[str, ...], timeframe: str) -> tuple[dt.date, dt.date]:
    panel = load_panel(symbols, timeframe)
    return panel.start.date(), panel.end.date()


@st.cache_data(show_spinner=False)
def _cached_bounds(symbols: tuple[str, ...], timeframe: str) -> tuple[dt.date, dt.date]:
    return _bounds(symbols, timeframe)


def _safe_bounds(symbols: tuple[str, ...], timeframe: str) -> tuple[dt.date, dt.date, list[str]]:
    minimums: list[dt.date] = []
    maximums: list[dt.date] = []
    failed: list[str] = []
    for symbol in symbols:
        try:
            minimum, maximum = _cached_bounds((symbol,), timeframe)
        except Exception:  # noqa: BLE001 - one broken symbol must not block the batch
            failed.append(symbol)
            continue
        minimums.append(minimum)
        maximums.append(maximum)
    if not minimums:
        raise ValueError("No usable symbol data for the selected timeframe")
    return min(minimums), max(maximums), failed


def _open_run_state(run_id: str) -> None:
    st.session_state["selected_run"] = run_id
    st.session_state["run_selector"] = run_id
    st.session_state["runs_view"] = "single"
    st.session_state["nav_target"] = NAV[2]
    st.session_state["skip_preload_once"] = True


def _remove_batch_symbol(symbol: str) -> None:
    current = list(st.session_state.get("new_batch_symbols", []))
    st.session_state["new_batch_symbols"] = [item for item in current if item != symbol]


def _clear_batch_symbols() -> None:
    st.session_state["new_batch_symbols"] = []


def _clone_to_new_run(run_id: str, mode: str) -> None:
    st.session_state["base_run_id"] = run_id
    st.session_state["base_run_mode"] = mode
    st.session_state["base_run_pending"] = True
    st.session_state["nav_target"] = NAV[1]
    st.rerun()


def _apply_base_run(context: ResearchContext) -> dict[str, Any] | None:
    run_id = st.session_state.get("base_run_id")
    if not run_id:
        return None
    payload = _load_run(str(run_id))
    if payload is None:
        return None
    if not st.session_state.pop("base_run_pending", False):
        return payload

    symbols = available_symbols()
    base_symbols = payload.get("symbols") or []
    base_symbol = payload.get("symbol") or (base_symbols[0] if base_symbols else "")
    if base_symbol not in symbols:
        base_symbol = ""
    if base_symbol:
        st.session_state["new_symbol"] = base_symbol
    timeframes = available_timeframes(base_symbol) if base_symbol else []
    timeframe = payload.get("timeframe")
    if timeframe in timeframes:
        st.session_state["new_timeframe"] = timeframe
    strategy = payload.get("strategy")
    if strategy in context.strategies:
        st.session_state["new_strategy"] = strategy

    st.session_state["new_mode"] = st.session_state.get(
        "base_run_mode", payload.get("mode", "Backtest").title()
    )
    start = pd.Timestamp(payload["start"]).date()
    end = pd.Timestamp(payload["end"]).date()
    st.session_state["new_start"] = start
    st.session_state["new_end"] = end

    settings = payload.get("settings", {})
    sizing = payload.get("sizing") or settings.get("sizing", {})
    st.session_state["new_sizing_mode"] = str(sizing.get("mode", "value"))
    st.session_state["new_target_percent"] = float(sizing.get("target_percent", 0.1))
    st.session_state["new_size_value"] = float(sizing.get("value", 10000.0))
    st.session_state["new_size_amount"] = float(sizing.get("amount", 0.01))

    execution = settings.get("execution", {})
    position_mode = str(execution.get("position_mode", "default"))
    st.session_state["new_position_mode"] = position_mode
    st.session_state["new_position_mode_fa"] = position_mode
    st.session_state["new_position_mode_en"] = position_mode
    max_long = execution.get("max_long_positions")
    max_short = execution.get("max_short_positions")
    st.session_state["new_cap_long"] = max_long is not None
    st.session_state["new_cap_short"] = max_short is not None
    if max_long is not None:
        st.session_state["new_max_long"] = int(max_long)
    if max_short is not None:
        st.session_state["new_max_short"] = int(max_short)
    st.session_state["new_leverage"] = float(execution.get("leverage", 1.0))
    st.session_state["new_interest_rate"] = float(execution.get("interest_rate", 0.0))
    st.session_state["new_rotation"] = bool(execution.get("rotation", False))
    st.session_state["new_worst_rank"] = int(execution.get("worst_rank_held", 1))
    risk = execution.get("risk", {})
    st.session_state["new_stop_loss"] = float(risk.get("stop_loss_pct") or 0.0)
    st.session_state["new_take_profit"] = float(risk.get("take_profit_pct") or 0.0)
    st.session_state["new_trailing_stop"] = float(risk.get("trailing_stop_pct") or 0.0)
    st.session_state["new_hold_bars"] = int(risk.get("hold_bars") or 0)
    orders = execution.get("orders", {})
    st.session_state["new_entry_order"] = str(orders.get("entry_type", "market"))
    st.session_state["new_exit_order"] = str(orders.get("exit_type", "market"))
    st.session_state["new_limit_offset"] = float(orders.get("limit_offset_bps", 0.0))
    st.session_state["new_timeout_bars"] = int(orders.get("timeout_bars") or 0)

    validation = settings.get("validation", {})
    optimize = settings.get("optimize", {})
    walkforward = settings.get("walkforward", {})
    st.session_state["new_max_loss_pct"] = (
        float(validation.get("max_tolerable_loss_pct", 0.4)) * 100.0
    )
    st.session_state["new_test_folds"] = int(validation.get("test_folds", 3))
    st.session_state["new_opt_train_fraction"] = float(validation.get("training_fraction", 0.25))
    st.session_state["new_trials"] = int(optimize.get("trials", 100))
    st.session_state["new_sampler"] = str(optimize.get("sampler", "tpe"))
    st.session_state["new_score"] = str(optimize.get("score", "return_drawdown"))
    st.session_state["new_opt_windows"] = int(optimize.get("windows", 1))
    st.session_state["new_windows"] = int(walkforward.get("windows", 3))
    st.session_state["new_train_fraction"] = float(walkforward.get("train_fraction", 0.25))

    for key, value in (payload.get("params") or {}).items():
        st.session_state[f"param_{strategy}_{key}"] = value
    return payload


def _render_new_run() -> None:
    context = ResearchContext.load(PROJECT_ROOT)
    max_loss_pct = float(context.settings["validation"].get("max_tolerable_loss_pct", 0.4)) * 100.0
    symbols = available_symbols()
    if not symbols:
        st.error("No local datasets found in data/bars.")
        return
    base_payload = _apply_base_run(context)
    if base_payload is not None:
        st.caption(f"Copied from {_run_label(base_payload)} · {base_payload['run_id']}")
    st.markdown('<div class="section-title">Configure a run</div>', unsafe_allow_html=True)
    mode = (
        st.segmented_control(
            "Mode",
            ["Backtest", "Optimize", "Walkforward", "Batch Backtest"],
            default="Backtest",
            format_func=translate_text,
            key="new_mode",
            width="stretch",
        )
        or "Backtest"
    )
    top = st.columns([1.6, 1.0, 1.2])
    if mode == "Batch Backtest":
        with top[0]:
            if "new_batch_symbols" not in st.session_state:
                preferred = [symbol for symbol in ("BTCUSDT", "XAUUSD") if symbol in symbols]
                st.session_state["new_batch_symbols"] = (
                    preferred if len(preferred) >= 2 else symbols[:2]
                )
            selected_symbols = st.multiselect(
                "Symbols",
                symbols,
                key="new_batch_symbols",
                help="Each symbol gets its own independent Backtest run.",
            )
        if len(selected_symbols) < 2:
            st.error(translate_text("Select at least two symbols."))
            return
        common_timeframes = [
            timeframe
            for timeframe in available_timeframes(selected_symbols[0])
            if all(timeframe in available_timeframes(symbol) for symbol in selected_symbols[1:])
        ]
        if not common_timeframes:
            st.error(translate_text("No common timeframe for the selected symbols."))
            return
    else:
        with top[0]:
            default_symbol = "BTCUSDT" if "BTCUSDT" in symbols else symbols[0]
            current_symbol = st.session_state.get("new_symbol", default_symbol)
            if current_symbol not in symbols:
                current_symbol = default_symbol
            selected_symbol = st.selectbox(
                "Symbol",
                symbols,
                index=symbols.index(current_symbol),
                key="new_symbol",
                help="One symbol per run. Use separate runs for different instruments.",
            )
        selected_symbols = [selected_symbol]
        common_timeframes = available_timeframes(selected_symbol)
        if not common_timeframes:
            st.error("The selected symbol has no timeframe data.")
            return
    default_timeframe = "1h" if "1h" in common_timeframes else common_timeframes[0]
    if (
        "new_timeframe" not in st.session_state
        or st.session_state["new_timeframe"] not in common_timeframes
    ):
        st.session_state["new_timeframe"] = default_timeframe
    with top[1]:
        timeframe = st.selectbox(
            "Timeframe",
            common_timeframes,
            key="new_timeframe",
        )
    strategies = list(context.strategies)
    with top[2]:
        strategy = st.selectbox(
            "Strategy", strategies, key="new_strategy", format_func=translate_text
        )
    if mode == "Batch Backtest":
        st.caption(translate_text("Selected symbols"))
        chip_cols = st.columns(min(len(selected_symbols), 5))
        for index, symbol in enumerate(selected_symbols):
            with chip_cols[index % len(chip_cols)]:
                st.button(
                    f"✕ {symbol}",
                    key=f"remove_batch_symbol_{symbol}",
                    on_click=_remove_batch_symbol,
                    args=(symbol,),
                    width="stretch",
                )
        st.button(
            translate_text("Clear symbols"),
            key="clear_batch_symbols",
            on_click=_clear_batch_symbols,
        )
        try:
            minimum, maximum, failed_bounds = _safe_bounds(tuple(selected_symbols), timeframe)
        except Exception as exc:  # noqa: BLE001 - show the actual data failure
            st.error(str(exc))
            return
        if failed_bounds:
            st.warning(f"Data bounds unavailable for: {', '.join(failed_bounds)}")
    else:
        minimum, maximum = _cached_bounds(tuple(selected_symbols), timeframe)
    default_start = max(minimum, maximum - dt.timedelta(days=730))
    bounds_key = (tuple(selected_symbols), timeframe, minimum, maximum)
    if (
        st.session_state.get("date_bounds_key") != bounds_key
        or "new_start" not in st.session_state
        or "new_end" not in st.session_state
    ):
        st.session_state["date_bounds_key"] = bounds_key
        start_value = st.session_state.get("new_start", default_start)
        end_value = st.session_state.get("new_end", maximum)
        if not isinstance(start_value, dt.date):
            start_value = default_start
        if not isinstance(end_value, dt.date):
            end_value = maximum
        if start_value < minimum or start_value > maximum:
            start_value = default_start
        if end_value < minimum or end_value > maximum:
            end_value = maximum
        if start_value >= end_value:
            start_value = max(minimum, end_value - dt.timedelta(days=1))
            if start_value >= end_value:
                start_value = minimum
        st.session_state["new_start"] = start_value
        st.session_state["new_end"] = end_value
    strategy_config = context.strategies[strategy]
    execution = context.settings.get("execution", {})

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
        date_cols = st.columns(2)
        with date_cols[0]:
            start_date = st.date_input(
                "Start",
                min_value=minimum,
                max_value=maximum,
                key="new_start",
            )
        with date_cols[1]:
            end_date = st.date_input(
                "End",
                min_value=minimum,
                max_value=maximum,
                key="new_end",
            )

        sizing_cols = st.columns(3)
        sizing_config = context.settings["sizing"]
        with sizing_cols[0]:
            sizing_mode = st.selectbox(
                "Sizing mode",
                ["target_percent", "value", "amount", "lots"],
                index=["target_percent", "value", "amount", "lots"].index(
                    str(sizing_config.get("mode", "value"))
                ),
                key="new_sizing_mode",
            )
            target_percent = float(sizing_config.get("target_percent", 0.1))
            size_value = float(sizing_config.get("value", sizing_config.get("notional", 10000.0)))
            size_amount = float(sizing_config.get("amount", 0.01))
        with sizing_cols[1]:
            if sizing_mode == "target_percent":
                target_percent = st.number_input(
                    "Target % of equity",
                    min_value=0.001,
                    max_value=1.0,
                    value=target_percent,
                    step=0.05,
                    key="new_target_percent",
                )
            elif sizing_mode == "value":
                size_value = st.number_input(
                    "Fixed value",
                    min_value=1.0,
                    value=size_value,
                    step=1000.0,
                    key="new_size_value",
                )
            else:
                size_amount = st.number_input(
                    "Fixed quantity",
                    min_value=0.000001,
                    value=size_amount,
                    step=0.01,
                    format="%.6f",
                    key="new_size_amount",
                )
        with sizing_cols[2]:
            position_mode = st.selectbox(
                "Position mode",
                ["default", "long_only", "short_only"],
                index=["default", "long_only", "short_only"].index(
                    str(execution.get("position_mode", "default"))
                ),
                format_func=translate_text,
                key=f"new_position_mode_{current_lang()}",
            )

        with st.expander("Execution limits", expanded=False):
            cap_long = st.checkbox(
                "Cap long positions",
                value=execution.get("max_long_positions") is not None,
                key="new_cap_long",
            )
            max_long = None
            if cap_long:
                max_long = st.number_input(
                    "Max long positions",
                    min_value=1,
                    value=int(execution.get("max_long_positions") or 1),
                    step=1,
                    key="new_max_long",
                )
            cap_short = st.checkbox(
                "Cap short positions",
                value=execution.get("max_short_positions") is not None,
                key="new_cap_short",
            )
            max_short = None
            if cap_short:
                max_short = st.number_input(
                    "Max short positions",
                    min_value=1,
                    value=int(execution.get("max_short_positions") or 1),
                    step=1,
                    key="new_max_short",
                )

            lev_cols = st.columns(2)
            with lev_cols[0]:
                leverage = st.number_input(
                    "Leverage",
                    min_value=1.0,
                    value=float(execution.get("leverage", 1.0)),
                    step=0.1,
                    key="new_leverage",
                )
            with lev_cols[1]:
                interest_rate = st.number_input(
                    "Interest rate",
                    min_value=0.0,
                    value=float(execution.get("interest_rate", 0.0)),
                    step=0.01,
                    key="new_interest_rate",
                )
            rotation = st.checkbox(
                "Enable rotation",
                value=bool(execution.get("rotation", False)),
                key="new_rotation",
            )
            worst_rank = st.number_input(
                "Worst rank held",
                min_value=1,
                value=int(execution.get("worst_rank_held", 1)),
                step=1,
                key="new_worst_rank",
                disabled=not rotation,
            )

            st.markdown('<div class="eyebrow">Risk</div>', unsafe_allow_html=True)
            risk = execution.get("risk", {})
            risk_cols = st.columns(4)
            with risk_cols[0]:
                stop_loss = st.number_input(
                    "Stop loss %",
                    min_value=0.0,
                    value=float(risk.get("stop_loss_pct") or 0.0),
                    step=0.1,
                    key="new_stop_loss",
                )
            with risk_cols[1]:
                take_profit = st.number_input(
                    "Take profit %",
                    min_value=0.0,
                    value=float(risk.get("take_profit_pct") or 0.0),
                    step=0.1,
                    key="new_take_profit",
                )
            with risk_cols[2]:
                trailing_stop = st.number_input(
                    "Trailing stop %",
                    min_value=0.0,
                    value=float(risk.get("trailing_stop_pct") or 0.0),
                    step=0.1,
                    key="new_trailing_stop",
                )
            with risk_cols[3]:
                hold_bars = st.number_input(
                    "Hold bars",
                    min_value=0,
                    value=int(risk.get("hold_bars") or 0),
                    step=1,
                    key="new_hold_bars",
                )

            st.markdown('<div class="eyebrow">Orders</div>', unsafe_allow_html=True)
            orders = execution.get("orders", {})
            order_cols = st.columns(4)
            with order_cols[0]:
                entry_order = st.selectbox(
                    "Entry order",
                    ["market", "limit"],
                    index=["market", "limit"].index(str(orders.get("entry_type", "market"))),
                    format_func=translate_text,
                    key="new_entry_order",
                )
            with order_cols[1]:
                exit_order = st.selectbox(
                    "Exit order",
                    ["market", "limit"],
                    index=["market", "limit"].index(str(orders.get("exit_type", "market"))),
                    format_func=translate_text,
                    key="new_exit_order",
                )
            with order_cols[2]:
                limit_offset = st.number_input(
                    "Limit offset bps",
                    min_value=0.0,
                    value=float(orders.get("limit_offset_bps", 0.0)),
                    step=1.0,
                    key="new_limit_offset",
                )
            with order_cols[3]:
                timeout_bars = st.number_input(
                    "Timeout bars",
                    min_value=0,
                    value=int(orders.get("timeout_bars") or 0),
                    step=1,
                    key="new_timeout_bars",
                )

        trials = None
        sampler = None
        windows = None
        train_fraction = None
        test_folds = None
        score = None
        opt_windows = None
        if mode == "Optimize":
            opt_cols = st.columns(4)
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
                    format_func=translate_text,
                    key="new_sampler",
                )
            with opt_cols[2]:
                train_fraction = st.number_input(
                    "Train fraction",
                    min_value=0.05,
                    max_value=0.90,
                    value=float(context.settings["validation"]["training_fraction"]),
                    step=0.05,
                    key="new_opt_train_fraction",
                )
            with opt_cols[3]:
                test_folds = st.number_input(
                    "Test folds",
                    min_value=1,
                    max_value=12,
                    value=int(context.settings["validation"]["test_folds"]),
                    step=1,
                    key="new_test_folds",
                )
            score_windows = st.columns(3)
            with score_windows[0]:
                score = st.selectbox(
                    "Score",
                    [
                        "return_drawdown",
                        "profit_factor",
                        "sharpe",
                        "sortino",
                        "expectancy",
                        "total_return",
                    ],
                    index=0,
                    format_func=translate_text,
                    key="new_score",
                )
            with score_windows[1]:
                opt_windows = st.number_input(
                    "Optimization windows",
                    min_value=1,
                    max_value=24,
                    value=int(context.settings["optimize"].get("windows", 1)),
                    step=1,
                    key="new_opt_windows",
                )
            with score_windows[2]:
                max_loss_pct = st.number_input(
                    "Max tolerable loss (% of capital)",
                    min_value=0.0,
                    max_value=100.0,
                    value=float(context.settings["validation"].get("max_tolerable_loss_pct", 0.4))
                    * 100.0,
                    step=1.0,
                    key="new_max_loss_pct",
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
        return
    if start_date >= end_date:
        st.error("Start must be before end.")
        return

    if rotation and max_long is None and max_short is None:
        st.error("Rotation requires at least one position cap.")
        return
    execution["position_mode"] = position_mode
    execution["max_long_positions"] = max_long
    execution["max_short_positions"] = max_short
    execution["leverage"] = float(leverage)
    execution["interest_rate"] = float(interest_rate)
    execution["rotation"] = bool(rotation)
    execution["worst_rank_held"] = int(worst_rank)
    execution["risk"] = {
        "stop_loss_pct": float(stop_loss) if stop_loss else None,
        "take_profit_pct": float(take_profit) if take_profit else None,
        "trailing_stop_pct": float(trailing_stop) if trailing_stop else None,
        "hold_bars": int(hold_bars) if hold_bars else None,
    }
    execution["orders"] = {
        "entry_type": entry_order,
        "exit_type": exit_order,
        "limit_offset_bps": float(limit_offset),
        "timeout_bars": int(timeout_bars) if timeout_bars else None,
    }
    context.settings["execution"] = execution
    context.settings["validation"]["max_tolerable_loss_pct"] = float(max_loss_pct) / 100.0
    context.settings["sizing"].update(
        {
            "mode": sizing_mode,
            "target_percent": float(target_percent),
            "value": float(size_value),
            "amount": float(size_amount),
        }
    )

    run_scope = " + ".join(selected_symbols)
    try:
        with st.status(
            f"Running {mode.lower()} on {run_scope} {timeframe}",
            expanded=True,
        ) as status:
            progress = st.progress(0.0, text="Preparing run...")
            completed_label: str | None = None
            if mode == "Backtest":
                progress.progress(0.15, text="Running backtest...")
                run_id, payload = run_backtest_job(
                    symbols=selected_symbols,
                    timeframe=timeframe,
                    strategy=strategy,
                    params=params,
                    start=str(start_date),
                    end=str(end_date),
                    context=context,
                )
            elif mode == "Batch Backtest":
                progress.progress(0.05, text="Starting batch backtest...")

                def update_batch(done: int, total: int, symbol: str) -> None:
                    progress.progress(
                        min(0.05 + 0.85 * done / max(total, 1), 0.9),
                        text=f"Batch symbol {done}/{total}: {symbol}",
                    )

                batch_id, _batch = run_batch_backtest_job(
                    symbols=selected_symbols,
                    timeframe=timeframe,
                    strategy=strategy,
                    params=params,
                    start=str(start_date),
                    end=str(end_date),
                    context=context,
                    on_progress=update_batch,
                )
                completed_label = f"Batch complete: {batch_id}"
            elif mode == "Optimize":
                trial_total = int(trials or context.settings["optimize"]["trials"])

                def update_trial(done: int, total: int) -> None:
                    progress.progress(
                        min(0.05 + 0.8 * done / max(total, 1), 0.85),
                        text=f"Optimization trial {done}/{total}",
                    )

                progress.progress(0.05, text="Starting optimization...")
                run_id, payload = run_optimize_job(
                    symbols=selected_symbols,
                    timeframe=timeframe,
                    strategy=strategy,
                    start=str(start_date),
                    end=str(end_date),
                    trials=trial_total,
                    sampler=sampler,
                    max_tolerable_loss=None,
                    train_fraction=float(train_fraction or 0.25),
                    test_folds=int(test_folds or 3),
                    score=score,
                    opt_windows=int(opt_windows or 1),
                    on_trial=update_trial,
                    context=context,
                )
            else:
                progress.progress(0.15, text="Running walkforward...")
                run_id, payload = run_walkforward_job(
                    symbols=selected_symbols,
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
            progress.progress(1.0, text="Run complete")
            status.update(
                label=completed_label or f"Run complete: {payload.get('label', run_id)}",
                state="complete",
                expanded=False,
            )
        if mode == "Batch Backtest":
            st.session_state["selected_batch"] = batch_id
            st.session_state["runs_view"] = "multi"
        else:
            st.session_state["selected_run"] = run_id
            st.session_state["run_selector"] = run_id
            st.session_state["runs_view"] = "single"
        st.session_state["nav_target"] = NAV[2]
        st.session_state["skip_preload_once"] = True
        st.rerun()
    except Exception as exc:  # noqa: BLE001 - the UI must show the actual failure
        st.error(f"Run failed: {type(exc).__name__}: {exc}")


def _render_runs() -> None:
    st.markdown(
        '<div class="section-title">{}</div>'.format(translate_text("Runs")),
        unsafe_allow_html=True,
    )
    if "runs_view" not in st.session_state:
        st.session_state["runs_view"] = "single"
    view = st.segmented_control(
        translate_text("Runs view"),
        ["single", "multi"],
        format_func=lambda value: translate_text(
            "Single runs" if value == "single" else "Multi symbol runs"
        ),
        key="runs_view",
    ) or st.session_state.get("runs_view", "single")
    if view == "multi":
        _render_multi_symbol_runs()
    else:
        _render_single_runs()


def _render_multi_symbol_runs() -> None:
    batches = list_batches(PROJECT_ROOT)
    if not batches:
        st.info(translate_text("No multi symbol batches yet."))
        return
    batch_ids = [str(item.get("batch_id", "")) for item in batches]
    if st.session_state.get("selected_batch") not in batch_ids:
        st.session_state["selected_batch"] = batch_ids[0]
    labels = {
        str(item.get("batch_id", "")): (
            f"{item.get('strategy', '')} · {item.get('timeframe', '')} · {item.get('batch_id', '')}"
        )
        for item in batches
    }
    selected_batch_id = st.selectbox(
        translate_text("Open batch"),
        batch_ids,
        key="selected_batch",
        format_func=lambda value: labels.get(value, value),
    )
    batch = load_batch(selected_batch_id, PROJECT_ROOT) or next(
        (item for item in batches if str(item.get("batch_id")) == selected_batch_id),
        {},
    )
    summary = batch.get("summary") or {}
    st.caption(
        f"{_created(batch.get('created_at'))} · {batch.get('strategy', '')} · "
        f"{batch.get('timeframe', '')} · {_stamp(batch.get('start'))} → "
        f"{_stamp(batch.get('end'))}"
    )
    summary_cards = [
        ("Symbols", len(batch.get("symbols") or [])),
        ("Successful", summary.get("successful", 0)),
        ("Failed", summary.get("failed", 0)),
        ("Profitable", summary.get("profitable", 0)),
        ("Unprofitable", summary.get("unprofitable", 0)),
        (
            "Median PF",
            _formatter(summary.get("median_profit_factor"), 2),
        ),
    ]
    card_cols = st.columns(len(summary_cards))
    for column, (label, value) in zip(card_cols, summary_cards, strict=False):
        with column:
            st.metric(translate_text(label), value)
    items = batch.get("items") or []
    records = []
    for item in items:
        metrics = item.get("metrics") or {}
        records.append(
            {
                "Symbol": item.get("symbol", ""),
                "Run": item.get("run_id") or "—",
                "Status": "ok" if item.get("ok") else "failed",
                "Trades": metrics.get("trades"),
                "Net": metrics.get("net_pnl"),
                "PF": metrics.get("profit_factor"),
                "Win rate": metrics.get("win_rate"),
                "Expectancy": metrics.get("expectancy"),
                "Max DD %": metrics.get("max_drawdown_pct"),
                "Sharpe": metrics.get("sharpe"),
                "Costs": metrics.get("costs"),
            }
        )
    if records:
        st.dataframe(
            pd.DataFrame(records),
            hide_index=True,
            width="stretch",
            column_config={"Net": st.column_config.NumberColumn(format="%.2f")},
            alt="Multi symbol comparison",
        )
    for item in items:
        if not item.get("ok") and item.get("error"):
            st.error(f"{item.get('symbol', '')}: {item.get('error')}")
    open_items = [item for item in items if item.get("ok") and item.get("run_id")]
    if open_items:
        st.markdown(f"**{translate_text('Open run')}**")
        cols = st.columns(min(len(open_items), 3))
        for index, item in enumerate(open_items):
            with cols[index % len(cols)]:
                st.button(
                    f"{item.get('symbol', '')} · {item.get('run_id', '')}",
                    key=f"open_batch_run_{item.get('run_id', '')}",
                    on_click=_open_run_state,
                    args=(item.get("run_id"),),
                )
    report_path = reports_dir(PROJECT_ROOT) / f"{selected_batch_id}.html"
    if report_path.exists():
        st.download_button(
            translate_text("Batch report"),
            report_path.read_bytes(),
            file_name=report_path.name,
            mime="text/html",
            key=f"batch_report_{selected_batch_id}",
        )


def _render_single_runs() -> None:
    runs = _load_index()
    if not runs:
        st.info("No runs yet. Start with New run.")
        return

    run_ids = [str(row["run_id"]) for row in runs]
    labels = {str(row["run_id"]): _row_label(row) for row in runs}
    payloads = {str(row["run_id"]): _load_run(str(row["run_id"])) or {} for row in runs}

    visible = pd.DataFrame(
        {
            "Created": [_created(row.get("created_at")) for row in runs],
            "Mode": [
                translate_text(
                    MODE_LABELS.get(str(row.get("mode", "")), str(row.get("mode", "")).title())
                )
                for row in runs
            ],
            "Name": [_row_label(row) for row in runs],
            "Period": [
                f"{_stamp(payloads[str(row['run_id'])].get('start'))} → "
                f"{_stamp(payloads[str(row['run_id'])].get('end'))}"
                for row in runs
            ],
            "ID": [str(row.get("run_id", ""))[2:8] for row in runs],
            "Trades": [row.get("trades") for row in runs],
            "Net": [row.get("net_pnl") for row in runs],
            "Decision": [translate_text(_row_status(row)) for row in runs],
        }
    )
    st.dataframe(
        visible,
        hide_index=True,
        width="stretch",
        column_config={"Net": st.column_config.NumberColumn(format="%.2f")},
        alt="Recent runs",
    )

    with st.container(border=True):
        st.markdown(f"**{translate_text('Open run')}**")
        selected = st.session_state.get("selected_run")
        index = run_ids.index(selected) if selected in run_ids else 0
        run_id = st.selectbox(
            translate_text("Open run"),
            run_ids,
            index=index,
            key="run_selector",
            format_func=lambda value: f"{labels.get(value, value)} / {value}",
            label_visibility="collapsed",
        )
        st.session_state["selected_run"] = run_id

    with st.container(border=True):
        st.markdown(f"**{translate_text('Find run')}**")
        show_cols = st.columns([1, 3])
        with show_cols[0]:
            if st.button(
                translate_text(
                    "Hide filters" if st.session_state.get("show_find_run") else "Show filters"
                ),
                key="toggle_find_run",
                width="stretch",
            ):
                st.session_state["show_find_run"] = not st.session_state.get("show_find_run", False)
                st.rerun()
        if st.session_state.get("show_find_run", False):
            statuses = sorted({_row_status(row) for row in runs})
            search = st.text_input("Search runs", key="run_search")
            selected_status = st.multiselect(
                "Decision",
                statuses,
                default=statuses,
                key="run_status_filter",
            )
            filtered = [
                row
                for row in runs
                if _row_status(row) in selected_status
                and (
                    not search
                    or search.lower() in _row_label(row).lower()
                    or search.lower() in str(row.get("run_id", "")).lower()
                )
            ]
            if not filtered:
                st.caption("No runs match this filter.")
            else:
                display = pd.DataFrame(
                    {
                        "Name": [_row_label(row) for row in filtered],
                        "ID": [str(row.get("run_id", ""))[2:8] for row in filtered],
                        "Created": [_created(row.get("created_at")) for row in filtered],
                        "Trades": [row.get("trades") for row in filtered],
                        "Net": [row.get("net_pnl") for row in filtered],
                        "Decision": [translate_text(_row_status(row)) for row in filtered],
                    }
                )
                st.dataframe(
                    display,
                    hide_index=True,
                    width="stretch",
                    column_config={"Net": st.column_config.NumberColumn(format="%.2f")},
                    alt="Stored runs",
                )

    payload = _load_run(run_id)
    if payload:
        st.markdown(
            '<div class="section-title">{}</div>'.format(translate_text("Run detail")),
            unsafe_allow_html=True,
        )
        _render_run_detail(payload)


def _render_strategy_runs(target: str, label: str) -> None:
    runs = [row for row in _load_index() if str(row.get("verdict", "")) == target]
    st.markdown(
        f'<div class="section-title">{html.escape(label)}</div>',
        unsafe_allow_html=True,
    )
    if not runs:
        st.info(translate_text("No runs match this view."))
        return
    frame = pd.DataFrame(
        {
            "Created": [_created(row.get("created_at")) for row in runs],
            "Strategy": [str(row.get("strategy", "")) for row in runs],
            "Symbol": [str(row.get("symbol", "")) for row in runs],
            "Timeframe": [str(row.get("timeframe", "")) for row in runs],
            "Trades": [row.get("trades") for row in runs],
            "Net": [row.get("net_pnl") for row in runs],
            "Decision": [translate_text(_row_status(row)) for row in runs],
        }
    )
    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        column_config={"Net": st.column_config.NumberColumn(format="%.2f")},
        alt=label,
    )
    run_ids = [str(row["run_id"]) for row in runs]
    run_by_id = {str(row["run_id"]): row for row in runs}
    open_cols = st.columns([2, 1])
    with open_cols[0]:
        open_id = st.selectbox(
            translate_text("Open run"),
            run_ids,
            key=f"strategy_open_{target}",
            format_func=lambda value: (
                f"{_row_label(run_by_id[value])} / {value}" if value in run_by_id else value
            ),
        )
    with open_cols[1]:
        if st.button(
            translate_text("Open run"),
            key=f"strategy_open_button_{target}",
            width="stretch",
        ):
            _open_run_state(open_id)
            st.rerun()


def _render_strategy_import() -> None:
    feedback = st.session_state.pop("strategy_import_feedback", None)
    if feedback:
        status, message = feedback
        if status == "success":
            st.session_state["strategy_upload_version"] = (
                st.session_state.get("strategy_upload_version", 0) + 1
            )
            st.success(message)
        else:
            st.error(message)

    uploaded = st.file_uploader(
        translate_text("Import strategy (.py)"),
        type=["py"],
        key=f"strategy_upload_{st.session_state.get('strategy_upload_version', 0)}",
    )
    if uploaded is None:
        return
    try:
        source = uploaded.getvalue().decode("utf-8")
    except UnicodeDecodeError:
        st.error(translate_text("Strategy file must be UTF-8 encoded."))
        return
    if len(source) > 200_000:
        st.error(translate_text("Strategy file is larger than 200 KB."))
        return
    if st.button(translate_text("Import strategy"), key="import_strategy", width="stretch"):
        try:
            metadata = import_plugin_source(source, root=PROJECT_ROOT)
        except Exception as exc:  # noqa: BLE001 - show the plugin error
            st.session_state["strategy_import_feedback"] = (
                "error",
                f"{translate_text('Import failed:')} {type(exc).__name__}: {exc}",
            )
        else:
            st.session_state["strategy_import_feedback"] = (
                "success",
                f"{translate_text('Imported')} {metadata['name']}",
            )
        st.rerun()


def _render_strategy_library() -> None:
    _render_strategy_import()
    context = ResearchContext.load(PROJECT_ROOT)
    st.markdown('<div class="section-title">Strategy library</div>', unsafe_allow_html=True)
    rows = []
    for name, metadata in context.strategies.items():
        params = ", ".join(item.get("name", "?") for item in metadata.get("params", []))
        rows.append(
            {
                "Name": name,
                "Display": metadata.get("display_name", name),
                "Parameters": params or "—",
                "Source": ("Plugin" if name in PLUGIN_REGISTRY else "Built-in"),
            }
        )
    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        width="stretch",
        alt="Installed strategies",
    )
    if current_lang() == "fa":
        st.markdown("### افزودن استراتژی جدید")
        st.markdown(
            "برای اضافه‌کردن استراتژی، یک فایل پایتون می‌سازیم که دو چیز داشته باشد: "
            "دیکشنری `STRATEGY` برای نام و پارامترها، و تابع `build` که `StrategySpec` "
            "برمی‌گرداند. فایل را از همین صفحه ایمپورت می‌کنیم و در New run انتخاب می‌شود."
        )
        st.markdown(
            "**قواعد مهم:** فقط از دادهٔ گذشته استفاده کن، ورود و خروج را روی کندل بسته تعریف کن، "
            "هم‌زمان long و short باز نکن، و کد را فقط از منبع مورد اعتماد ایمپورت کن."
        )
    else:
        st.markdown("### Add a new strategy")
        st.markdown(
            "A strategy is a Python file with a `STRATEGY` dictionary for its name and "
            "parameters and a `build` function that returns a `StrategySpec`. Import it "
            "on this page and select it in New run."
        )
        st.markdown(
            "**Rules:** use past data only, define entries and exits on closed bars, never "
            "hold long and short at the same time, and import code only from a source you trust."
        )
    with st.expander(
        "نمونهٔ کامل فایل استراتژی" if current_lang() == "fa" else "Full strategy file example",
        expanded=False,
    ):
        st.code(STRATEGY_TEMPLATE, language="python")
    prompt = """You are writing a strategy plugin for the Edge Bench PyBroker research system.

Return exactly one UTF-8 Python file. Do not add markdown fences or explanations.

Required file contract:
1) Define STRATEGY = {
  "name": "lower_snake_case_name",
  "display_name": "...",
  "description": "...",
  "params": [max 2 items, each with name/default/low/high/step],
  "warmup": integer
}
2) Decorate build with @register_strategy(STRATEGY):
   def build(name, spec, *, sizing, step, precision, timeframe=None):
3) Import:
   from edgebench.strategies import StrategySpec, register_strategy
   from pybroker import ExecContext, hyperparam, indicator
4) Create indicators with unique names prefixed by `name`. Do not use future data:
   only close/open/high/low arrays up to the current bar; use [-2] for prior-bar levels
   when the current bar must be excluded.
5) Define execute(ctx: ExecContext):
   - one position at a time; never open long and short simultaneously;
   - enter only when flat;
   - size with sizing.shares(ctx, step=step, precision=precision);
   - long: ctx.buy_shares; short: ctx.sell_shares;
   - exit long: ctx.sell_all_shares(); exit short: ctx.cover_all_shares().
   - optional risk exits on the entry bar: use exactly one loss method from
     ctx.stop_loss, ctx.stop_loss_pct, ctx.stop_loss_price and exactly one profit
     method from ctx.stop_profit, ctx.stop_profit_pct, ctx.stop_profit_price,
     ctx.stop_profit_r. stop_loss_price and stop_profit_price are fixed levels
     independent of entry price. stop_profit_r is an R multiple of the actual
     stop-loss risk and requires a stop loss. Never combine two methods on the
     same side, and never use stop_loss_limit/stop_loss_exit_price or
     stop_profit_limit/stop_profit_exit_price with absolute/R stops. Fixed levels
     must be on the correct side of both the entry reference price and the
     slipped fill, otherwise the entry component is rejected.
6) Define score(ctx) and set both ctx.long_score and ctx.short_score.
7) Return StrategySpec with name, display_name, hyperparams, indicators, execute,
   score, defaults, user_to_internal, warmup.
8) Do not import os, subprocess, sys, shutil, eval, exec, open, requests, or network code.
9) Do not hardcode prices, dates, symbols, account sizes, or future values.
   Use only past-bar levels (for example [-2]) when defining fixed SL/TP prices.

Use the provided Edge Bench strategy_template.py as the structural reference.
Implement the trading idea I describe next. Keep the code deterministic and self-contained.
"""

    st.markdown(
        "### پرامپت ساخت استراتژی با AI" if current_lang() == "fa" else "### AI strategy prompt"
    )
    st.caption(
        "برای کپی، روی آیکون کپی گوشهٔ کد بزنید."
        if current_lang() == "fa"
        else "Click the copy icon in the corner of the code block."
    )
    st.code(prompt, language="text")
    st.download_button(
        "Download template",
        data=STRATEGY_TEMPLATE.encode("utf-8"),
        file_name="strategy_template.py",
        mime="text/x-python",
        width="stretch",
    )
    if PLUGIN_ERRORS:
        with st.expander("Plugin errors", expanded=False):
            for error in PLUGIN_ERRORS:
                st.write(f"- {error}")


def _render_strategies() -> None:
    view = st.segmented_control(
        "Strategy view",
        ["all", "candidates", "rejected"],
        default="all",
        format_func=lambda value: translate_text(
            {"all": "All strategies", "candidates": "Candidates", "rejected": "Rejected"}[value]
        ),
        key="strategy_view_menu",
        label_visibility="collapsed",
    )
    if view in (None, "all"):
        _render_strategy_library()
    elif view == "candidates":
        _render_strategy_runs("PAPER-TEST", translate_text("Candidates"))
    else:
        _render_strategy_runs("REJECT", translate_text("Rejected"))


def _dataset_health(path: str) -> dict[str, Any]:
    try:
        frame = pd.read_parquet(path)
    except Exception as exc:  # noqa: BLE001 - surface the actual file problem
        return {
            "status": "?",
            "issues": f"{type(exc).__name__}: {exc}",
            "from": "",
            "to": "",
            "rows": 0,
        }
    required = {"timestamp", "open", "high", "low", "close"}
    missing = required.difference(frame.columns)
    if missing:
        return {
            "status": "?",
            "issues": "missing: " + ", ".join(sorted(missing)),
            "from": "",
            "to": "",
            "rows": len(frame),
        }
    issues: list[str] = []
    timestamps = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    if timestamps.isna().any():
        issues.append(f"{int(timestamps.isna().sum())} invalid timestamps")
    if not timestamps.is_monotonic_increasing:
        issues.append("timestamps not sorted")
    duplicates = int(timestamps.duplicated().sum())
    if duplicates:
        issues.append(f"{duplicates} duplicate timestamps")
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
    return {
        "status": "?" if not issues else "?",
        "issues": "; ".join(issues),
        "from": str(timestamps.min()) if not timestamps.empty else "",
        "to": str(timestamps.max()) if not timestamps.empty else "",
        "rows": len(frame),
    }


def _render_data() -> None:
    st.markdown(
        f'<div class="section-title">{translate_text("Local data")}</div>',
        unsafe_allow_html=True,
    )
    datasets = list_datasets()
    if not datasets:
        st.error("No Parquet datasets found in data/bars.")
        return
    rows = []
    for dataset in datasets:
        health = _dataset_health(str(dataset["path"]))
        rows.append(
            {
                "Status": health["status"],
                "Symbol": dataset["symbol"],
                "Timeframe": dataset["timeframe"],
                "From": health["from"],
                "To": health["to"],
                "Rows": health["rows"],
                "Bytes": dataset["bytes"],
                "Issues": health["issues"],
            }
        )
    frame = pd.DataFrame(rows)
    healthy = int((frame["Status"] == "✅").sum())
    st.caption(
        f"{healthy} / {len(frame)} datasets healthy. "
        "Green check means schema, timestamps, and OHLC checks passed."
        if current_lang() != "fa"
        else f"{healthy} از {len(frame)} دیتاست سالم است. تیک سبز یعنی اسکیما، زمان‌ها و OHLC سالم‌اند."
    )
    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        column_config={
            "Bytes": st.column_config.NumberColumn("Bytes", format="%d"),
            "Rows": st.column_config.NumberColumn("Rows", format="%d"),
        },
        alt="Local data health",
    )


def _inject_label_help() -> None:
    payload = json.dumps(help_labels(), ensure_ascii=False)
    section_help = {
        "Equity and drawdown": (
            "منحنی equity و افت سرمایه در طول اجرا"
            if current_lang() == "fa"
            else "Equity curve and drawdown over the run."
        ),
        "Cost decomposition": (
            "تفکیک هزینه‌ها به اسپرد، اسلیپیج، کمیسیون و هزینهٔ نگهداری"
            if current_lang() == "fa"
            else "Costs split into spread, slippage, commission, and carry."
        ),
        "Test folds": (
            "فولدهای زمانی آزمون که verdict روی آن‌ها سنجیده می‌شود"
            if current_lang() == "fa"
            else "Chronological test folds used by the verdict."
        ),
        "Trade ledger": (
            "فهرست کامل معاملات بسته‌شده"
            if current_lang() == "fa"
            else "Full list of closed trades."
        ),
        "Optimization": (
            "خلاصهٔ جست‌وجوی Optuna و بهترین پارامترها"
            if current_lang() == "fa"
            else "Optuna search summary and best parameters."
        ),
        "Walkforward windows": (
            "پنجره‌های آموزش و آزمون Walkforward"
            if current_lang() == "fa"
            else "Walkforward train and test windows."
        ),
        "PyBroker artifacts": (
            "فایل‌های CSV خام خروجی PyBroker"
            if current_lang() == "fa"
            else "Raw PyBroker CSV artifacts."
        ),
        "Runs": (
            "آرشیو اجراها و انتخاب یک ران برای بررسی"
            if current_lang() == "fa"
            else "Run archive and selection."
        ),
        "Run detail": (
            "جزئیات کامل یک اجرا شامل تصمیم، معیارها و آرتیفکت‌ها"
            if current_lang() == "fa"
            else "Full details for one run, including verdict and artifacts."
        ),
        "Local data": (
            "وضعیت و بازهٔ زمانی دیتاست‌های محلی"
            if current_lang() == "fa"
            else "Health and date coverage of local datasets."
        ),
        "Candidate spotlight": (
            "بهترین کاندیدهای فعلی بر اساس سود سالانه"
            if current_lang() == "fa"
            else "Current top candidates ranked by annual profit."
        ),
        "Research pipeline": (
            "نسبت اجراها به کاندید، ردشده و نیازمند داده بیشتر"
            if current_lang() == "fa"
            else "Runs broken down into candidates, rejects, and insufficient evidence."
        ),
        "Risk / return map": (
            "نقشهٔ سود سالانه در برابر حداکثر افت برای همهٔ اجراها"
            if current_lang() == "fa"
            else "Annual return versus max drawdown across all runs."
        ),
    }
    sections = json.dumps(section_help, ensure_ascii=False)
    metric_help = {
        "Trades": _run_help("trades"),
        "Gross P&L": _run_help("gross"),
        "Net P&L": _run_help("net"),
        "Profit Factor": _run_help("pf"),
        "Costs": _run_help("costs"),
        "Expectancy": _run_help("expectancy"),
        "Win rate": _run_help("win"),
        "Max drawdown": _run_help("dd"),
        "Annual profit": _run_help("annual_profit"),
        "Trades / year": _run_help("annual_trades"),
        "Sharpe": _run_help("sharpe"),
        "Sortino": _run_help("sortino"),
        "Calmar": _run_help("calmar"),
        "معاملات": _run_help("trades"),
        "سود ناخالص": _run_help("gross"),
        "سود/زیان": _run_help("net"),
        "ضریب سود": _run_help("pf"),
        "هزینه‌ها": _run_help("costs"),
        "انتظار": _run_help("expectancy"),
        "نرخ برد": _run_help("win"),
        "حداکثر افت": _run_help("dd"),
        "سود سالانه": _run_help("annual_profit"),
        "معاملات / سال": _run_help("annual_trades"),
        "شارپ": _run_help("sharpe"),
        "سورتینو": _run_help("sortino"),
        "کالمار": _run_help("calmar"),
    }
    for key, value in list(section_help.items()):
        translated = translate_text(key)
        if translated != key:
            section_help[translated] = value
    metrics = json.dumps(metric_help, ensure_ascii=False)
    script = (
        r"""
<script>
const HELP = __HELP__;
const SECTIONS = __SECTIONS__;
const METRICS = __METRICS__;
const doc = window.parent.document;
function applyHelp() {
    doc.querySelectorAll('label[data-testid="stWidgetLabel"]').forEach((label) => {
        const text = ((label.querySelector('p') || {}).innerText || '').trim();
        if (HELP[text]) {
            label.setAttribute('title', HELP[text]);
        }
        const icon = label.querySelector('[data-testid="stTooltipIcon"]');
        if (icon) {
            icon.style.display = 'none';
        }
    });
    doc.querySelectorAll('.section-title').forEach((title) => {
        const text = (title.innerText || '').trim();
        if (SECTIONS[text]) {
            title.setAttribute('title', SECTIONS[text]);
        }
    });
    doc.querySelectorAll('[data-testid="stMetricLabel"]').forEach((label) => {
        const text = (label.innerText || '').trim();
        const key = Object.keys(METRICS).find((name) => text.startsWith(name));
        if (key) {
            label.setAttribute('title', METRICS[key]);
            const inner = label.querySelector('p');
            if (inner) inner.setAttribute('title', METRICS[key]);
        }
    });
    doc.querySelectorAll('section[data-testid="stSidebar"] [data-testid="stRadioOption"] p, section[data-testid="stSidebar"] .stButton > button p, section[data-testid="stSidebar"] .st-key-nav_menu button p').forEach((label) => {
        if (label.dataset.ebIcon === '1') return;
        const text = (label.innerText || '').trim();
        const parts = text.split(/\s+/).filter(Boolean);
        if (parts.length > 1) {
            const icon = parts.shift();
            label.innerHTML = `<span class="eb-icon">${icon}</span><span class="eb-label">${parts.join(' ')}</span>`;
            label.classList.add('eb-nav-text');
            label.dataset.ebIcon = '1';
        }
    });
}
applyHelp();
let ebPending = false;
function ebSchedule() {
    if (ebPending) return;
    ebPending = true;
    setTimeout(() => {
        ebPending = false;
        applyHelp();
    }, 50);
}
const ebObserver = new MutationObserver(ebSchedule);
ebObserver.observe(doc.body, { childList: true, subtree: true });
</script>
""".replace("__HELP__", payload)
        .replace("__SECTIONS__", sections)
        .replace("__METRICS__", metrics)
    )
    st.iframe(script, height=1)


def main() -> None:
    st.session_state.setdefault("lang", "fa")
    st.markdown(_css(), unsafe_allow_html=True)
    if current_lang() == "fa":
        st.markdown(_rtl_css(), unsafe_allow_html=True)
    if "nav_target" in st.session_state:
        st.session_state["nav_page"] = st.session_state.pop("nav_target")
    page = st.session_state.get("nav_page", NAV[0])
    if page not in NAV:
        page = NAV[0]
    skip_preload = st.session_state.pop("skip_preload_once", False)
    with st.sidebar:
        st.markdown('<div class="brand">Edge Bench</div>', unsafe_allow_html=True)
        st.markdown('<div class="brand-sub">PyBroker research desk</div>', unsafe_allow_html=True)
        language_button = "English" if current_lang() == "fa" else "فارسی"
        if st.button(language_button, key="lang_toggle"):
            new_lang = "en" if current_lang() == "fa" else "fa"
            position_mode_key = f"new_position_mode_{current_lang()}"
            if position_mode_key in st.session_state:
                position_mode = st.session_state[position_mode_key]
                st.session_state["new_position_mode"] = position_mode
                st.session_state[f"new_position_mode_{new_lang}"] = position_mode
            st.session_state["lang"] = new_lang
            st.rerun()
        with st.container(key="nav_menu"):
            for index, item in enumerate(NAV):
                if st.button(
                    translate_text(item),
                    key=f"nav_button_{index}",
                    type="primary" if page == item else "secondary",
                    width="stretch",
                ):
                    st.session_state["nav_page"] = item
                    st.rerun()
        st.session_state["nav_page"] = page
    preload = st.empty()
    if page != NAV[1] and not skip_preload:
        preload.markdown(
            """
            <div class="preload-overlay">
                <div class="preload-panel">
                    <div class="preload-brand">Edge Bench</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    try:
        if page == NAV[0]:
            _render_dashboard()
        elif page == NAV[1]:
            _render_new_run()
        elif page == NAV[2]:
            _render_runs()
        elif page == NAV[3]:
            _render_data()
        elif page == NAV[4]:
            render_settings(ResearchContext.load(PROJECT_ROOT))
        else:
            _render_strategies()
    finally:
        preload.empty()
    _inject_label_help()


if __name__ == "__main__":
    main()
