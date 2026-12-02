"""Convert PyBroker fills into a transparent, canonical trade ledger."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from pybroker import TestResult

from edgebench.costs import CostModel

TRADE_COLUMNS = [
    "run_id",
    "fold_id",
    "trade_id",
    "instrument",
    "side",
    "signal_time",
    "fill_time",
    "exit_signal_time",
    "exit_fill_time",
    "quantity",
    "multiplier",
    "reference_entry",
    "executed_entry",
    "reference_exit",
    "executed_exit",
    "entry_notional",
    "gross_pnl",
    "spread_cost",
    "slippage_cost",
    "commission",
    "carry",
    "net_pnl",
    "broker_pnl",
    "currency",
    "exit_reason",
    "bars_held",
    "mae_bps",
    "mfe_bps",
    "initial_risk",
    "r_multiple",
]


def empty_trades() -> pd.DataFrame:
    return pd.DataFrame({column: pd.Series(dtype="object") for column in TRADE_COLUMNS})


def _atr(bars: pd.DataFrame, period: int = 14) -> pd.Series:
    high = bars["high"].astype(float)
    low = bars["low"].astype(float)
    close = bars["close"].astype(float)
    previous_close = close.shift(1)
    true_range = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    ).max(axis=1)
    return true_range.rolling(period, min_periods=period).mean()


def _bar_lookup(bars: pd.DataFrame, column: str) -> dict[pd.Timestamp, float]:
    return {
        pd.Timestamp(date): float(value)
        for date, value in zip(bars["date"], bars[column], strict=False)
    }


def _order_times(result: TestResult) -> tuple[dict[pd.Timestamp, Any], dict[pd.Timestamp, Any]]:
    buys: dict[pd.Timestamp, Any] = {}
    sells: dict[pd.Timestamp, Any] = {}
    for row in result.orders.itertuples(index=False):
        date = pd.Timestamp(row.date)
        if row.type == "buy":
            buys.setdefault(date, row.created)
        elif row.type == "sell":
            sells.setdefault(date, row.created)
    return buys, sells


def build_trades(
    result: TestResult,
    bars: pd.DataFrame,
    *,
    run_id: str,
    fold_id: str,
    symbol: str,
    costs: CostModel,
    multiplier: float = 1.0,
) -> pd.DataFrame:
    """Build one row per closed PyBroker trade with explicit cost arithmetic."""
    if result.trades.empty:
        return empty_trades()

    open_by_date = _bar_lookup(bars, "open")
    atr = _atr(bars)
    atr_by_date = {pd.Timestamp(date): value for date, value in atr.items()}
    buy_created, sell_created = _order_times(result)
    final_date = pd.Timestamp(bars["date"].iloc[-1])
    total_impact = costs.spread_bps / 2.0 + costs.slippage_bps
    spread_share = (costs.spread_bps / 2.0) / total_impact if total_impact > 0 else 0.0

    rows: list[dict[str, Any]] = []
    for position, trade in enumerate(result.trades.itertuples(), start=1):
        entry_date = pd.Timestamp(trade.entry_date)
        exit_date = pd.Timestamp(trade.exit_date)
        reference_entry = open_by_date.get(entry_date)
        reference_exit = open_by_date.get(exit_date)
        if reference_entry is None or reference_exit is None:
            continue

        shares = float(trade.shares)
        executed_entry = float(trade.entry)
        executed_exit = float(trade.exit)
        entry_notional = shares * multiplier * executed_entry
        exit_notional = shares * multiplier * executed_exit
        gross_pnl = shares * multiplier * (reference_exit - reference_entry)
        price_cost = (
            shares
            * multiplier
            * ((executed_entry - reference_entry) + (reference_exit - executed_exit))
        )
        spread_cost = price_cost * spread_share
        slippage_cost = price_cost - spread_cost
        commission = costs.commission_fraction * (entry_notional + exit_notional)
        holding_days = max((exit_date - entry_date).total_seconds() / 86_400.0, 0.0)
        carry = costs.carry_fraction_per_day * entry_notional * holding_days
        net_pnl = gross_pnl - spread_cost - slippage_cost - commission - carry

        risk = atr_by_date.get(entry_date)
        initial_risk = (
            float(risk) * shares * multiplier if risk is not None and np.isfinite(risk) else np.nan
        )
        mae_bps = float(trade.mae) / (shares * reference_entry) * 10_000.0
        mfe_bps = float(trade.mfe) / (shares * reference_entry) * 10_000.0
        if trade.stop is not None:
            exit_reason = "stop"
        elif exit_date == final_date:
            exit_reason = "window_end"
        else:
            exit_reason = "signal"

        entry_signal = pd.Timestamp(buy_created.get(entry_date, entry_date))
        exit_signal = pd.Timestamp(sell_created.get(exit_date, exit_date))
        rows.append(
            {
                "run_id": run_id,
                "fold_id": fold_id,
                "trade_id": f"{fold_id}-{position:05d}",
                "instrument": symbol,
                "side": "long",
                "signal_time": entry_signal,
                "fill_time": entry_date,
                "exit_signal_time": exit_signal,
                "exit_fill_time": exit_date,
                "quantity": shares,
                "multiplier": multiplier,
                "reference_entry": reference_entry,
                "executed_entry": executed_entry,
                "reference_exit": reference_exit,
                "executed_exit": executed_exit,
                "entry_notional": entry_notional,
                "gross_pnl": gross_pnl,
                "spread_cost": spread_cost,
                "slippage_cost": slippage_cost,
                "commission": commission,
                "carry": carry,
                "net_pnl": net_pnl,
                "broker_pnl": float(trade.pnl),
                "currency": costs.currency,
                "exit_reason": exit_reason,
                "bars_held": int(trade.bars),
                "mae_bps": mae_bps,
                "mfe_bps": mfe_bps,
                "initial_risk": initial_risk,
                "r_multiple": net_pnl / initial_risk if initial_risk > 0 else np.nan,
            }
        )
    if not rows:
        return empty_trades()
    return pd.DataFrame(rows, columns=TRADE_COLUMNS)


def net_after_stress(
    trades: pd.DataFrame,
    *,
    spread_multiplier: float = 2.0,
    slippage_multiplier: float = 2.0,
    commission_multiplier: float = 1.0,
    carry_multiplier: float = 1.0,
) -> pd.Series:
    if trades.empty:
        return pd.Series(dtype="float64")
    return (
        trades["gross_pnl"].astype(float)
        - trades["spread_cost"].astype(float) * spread_multiplier
        - trades["slippage_cost"].astype(float) * slippage_multiplier
        - trades["commission"].astype(float) * commission_multiplier
        - trades["carry"].astype(float) * carry_multiplier
    )


def concat_trades(parts: Sequence[pd.DataFrame]) -> pd.DataFrame:
    usable = [part for part in parts if not part.empty]
    if not usable:
        return empty_trades()
    return pd.concat(usable, ignore_index=True)[TRADE_COLUMNS]


def summary_metrics(trades: pd.DataFrame, initial_cash: float) -> dict[str, Any]:
    if trades.empty:
        return {
            "trades": 0,
            "net_pnl": 0.0,
            "gross_pnl": 0.0,
            "costs": 0.0,
            "expectancy": None,
            "win_rate": None,
            "profit_factor": None,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "active_days": 0,
            "largest_day_share": None,
            "dominant_trade_share": None,
        }

    net = trades["net_pnl"].astype(float)
    wins = net[net > 0]
    losses = net[net < 0]
    equity = initial_cash + net.cumsum()
    peaks = equity.cummax()
    drawdown = equity - peaks
    max_drawdown = float(-drawdown.min())
    days = pd.to_datetime(trades["fill_time"]).dt.date
    day_counts = days.value_counts()
    positive_total = float(wins.sum())
    return {
        "trades": int(len(trades)),
        "net_pnl": float(net.sum()),
        "gross_pnl": float(trades["gross_pnl"].astype(float).sum()),
        "costs": float(
            (
                trades["spread_cost"].astype(float)
                + trades["slippage_cost"].astype(float)
                + trades["commission"].astype(float)
                + trades["carry"].astype(float)
            ).sum()
        ),
        "expectancy": float(net.mean()),
        "win_rate": float(len(wins) / len(trades)),
        "profit_factor": float(positive_total / abs(float(losses.sum())))
        if len(losses) and losses.sum() != 0
        else None,
        "max_drawdown": max_drawdown,
        "max_drawdown_pct": max_drawdown / initial_cash * 100.0 if initial_cash else 0.0,
        "active_days": int(days.nunique()),
        "largest_day_share": float(day_counts.max() / len(trades)),
        "dominant_trade_share": float(wins.max() / positive_total)
        if len(wins) and positive_total
        else None,
    }
