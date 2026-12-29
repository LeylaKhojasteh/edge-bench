"""Convert PyBroker fills into a transparent, canonical trade ledger."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd
from pybroker import TestResult

from edgebench.costs import CostModel
from edgebench.funding import FundingRates, prepare_funding_series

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
    "funding",
    "net_pnl",
    "broker_pnl",
    "currency",
    "exit_reason",
    "bars_held",
    "mae_bps",
    "mfe_bps",
    "initial_risk",
    "r_multiple",
    "initial_stop_loss",
    "risk_basis",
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


def _bar_lookup(bars: pd.DataFrame, column: str) -> dict[tuple[str, pd.Timestamp], float]:
    return {
        (str(symbol), pd.Timestamp(date)): float(value)
        for symbol, date, value in zip(bars["symbol"], bars["date"], bars[column], strict=False)
    }


def _order_map(
    result: TestResult,
) -> tuple[
    dict[tuple[str, pd.Timestamp], tuple[Any, float | None]],
    dict[tuple[str, pd.Timestamp], tuple[Any, float | None]],
    dict[int, tuple[Any, float | None]],
]:
    buys: dict[tuple[str, pd.Timestamp], tuple[Any, float | None]] = {}
    sells: dict[tuple[str, pd.Timestamp], tuple[Any, float | None]] = {}
    by_id: dict[int, tuple[Any, float | None]] = {}
    orders = result.orders
    if "id" in orders.columns:
        ids = orders["id"]
    else:
        ids = pd.Series(orders.index, index=orders.index)
    for order_id, row in zip(ids, orders.itertuples(index=False), strict=False):
        key = (str(row.symbol), pd.Timestamp(row.date))
        market = float(row.market_price) if row.market_price is not None else None
        value = (row.created, market)
        if not pd.isna(order_id):
            by_id[int(order_id)] = value
        if row.type == "buy":
            buys.setdefault(key, value)
        elif row.type == "sell":
            sells.setdefault(key, value)
    return buys, sells, by_id


def _resolve_order(
    order_id: Any,
    by_id: Mapping[int, tuple[Any, float | None]],
    fallback: Mapping[tuple[str, pd.Timestamp], tuple[Any, float | None]],
    key: tuple[str, pd.Timestamp],
) -> tuple[Any, float | None] | None:
    if order_id is not None and not pd.isna(order_id):
        matched = by_id.get(int(order_id))
        if matched is not None:
            return matched
    return fallback.get(key)


def build_trades(
    result: TestResult,
    bars: pd.DataFrame,
    *,
    run_id: str,
    fold_id: str,
    symbols: Sequence[str],
    costs: Mapping[str, CostModel],
    multipliers: Mapping[str, float] | None = None,
    funding: Mapping[str, FundingRates] | None = None,
) -> pd.DataFrame:
    """Build one row per closed PyBroker trade with explicit cost arithmetic."""
    if result.trades.empty:
        return empty_trades()

    symbol_list = tuple(dict.fromkeys(str(symbol) for symbol in symbols))
    multiplier_map = dict(multipliers or {})
    funding_series = {
        symbol: prepare_funding_series(rates, bars, symbol=symbol)
        for symbol, rates in (funding or {}).items()
        if symbol in symbol_list
    }
    open_by_key = _bar_lookup(bars, "open")
    atr_by_key: dict[tuple[str, pd.Timestamp], float] = {}
    for symbol in symbol_list:
        subset = bars[bars["symbol"] == symbol]
        atr = _atr(subset)
        for date, value in zip(subset["date"], atr, strict=False):
            atr_by_key[(symbol, pd.Timestamp(date))] = float(value)
    final_dates = {
        symbol: pd.Timestamp(bars.loc[bars["symbol"] == symbol, "date"].max())
        for symbol in symbol_list
    }
    buy_orders, sell_orders, orders_by_id = _order_map(result)

    rows: list[dict[str, Any]] = []
    for position, trade in enumerate(result.trades.itertuples(), start=1):
        symbol = str(
            getattr(trade, "symbol", "") or (symbol_list[0] if len(symbol_list) == 1 else "")
        )
        if symbol not in costs:
            continue
        cost = costs[symbol]
        multiplier = float(multiplier_map.get(symbol, 1.0))
        entry_date = pd.Timestamp(trade.entry_date)
        exit_date = pd.Timestamp(trade.exit_date)
        side = str(getattr(trade, "type", "long"))
        entry_key = (symbol, entry_date)
        exit_key = (symbol, exit_date)
        entry_order = _resolve_order(
            getattr(trade, "entry_order_id", None),
            orders_by_id,
            sell_orders if side == "short" else buy_orders,
            entry_key,
        )
        exit_order = _resolve_order(
            getattr(trade, "exit_order_id", None),
            orders_by_id,
            buy_orders if side == "short" else sell_orders,
            exit_key,
        )
        reference_entry = (
            entry_order[1]
            if entry_order is not None and entry_order[1] is not None
            else open_by_key.get(entry_key)
        )
        reference_exit = (
            exit_order[1]
            if exit_order is not None and exit_order[1] is not None
            else open_by_key.get(exit_key)
        )
        if reference_entry is None or reference_exit is None:
            continue

        shares = float(trade.shares)
        executed_entry = float(trade.entry)
        executed_exit = float(trade.exit)
        entry_notional = shares * multiplier * executed_entry
        exit_notional = shares * multiplier * executed_exit
        if side == "short":
            gross_pnl = shares * multiplier * (reference_entry - reference_exit)
            price_cost = (
                shares
                * multiplier
                * ((reference_entry - executed_entry) + (executed_exit - reference_exit))
            )
        else:
            gross_pnl = shares * multiplier * (reference_exit - reference_entry)
            price_cost = (
                shares
                * multiplier
                * ((executed_entry - reference_entry) + (reference_exit - executed_exit))
            )
        total_impact = cost.spread_bps / 2.0 + cost.slippage_bps
        spread_share = (cost.spread_bps / 2.0) / total_impact if total_impact > 0 else 0.0
        spread_cost = price_cost * spread_share
        slippage_cost = price_cost - spread_cost
        commission = cost.commission_fraction * (entry_notional + exit_notional)
        holding_days = max((exit_date - entry_date).total_seconds() / 86_400.0, 0.0)
        carry = cost.carry_fraction_per_day * entry_notional * holding_days
        funding_cost = 0.0
        series = funding_series.get(symbol)
        if series is not None:
            funding_cost = series.cost(
                entry_time=entry_date,
                exit_time=exit_date,
                side=side,
                quantity=shares,
                multiplier=multiplier,
            )
        net_pnl = gross_pnl - spread_cost - slippage_cost - commission - carry - funding_cost

        uses_absolute = bool(getattr(trade, "uses_absolute_stops", False))
        raw_initial_stop = getattr(trade, "initial_stop", None)
        initial_stop_value = (
            float(raw_initial_stop)
            if raw_initial_stop is not None and pd.notna(raw_initial_stop)
            else np.nan
        )
        if uses_absolute:
            risk_distance = (
                abs(executed_entry - initial_stop_value)
                if np.isfinite(initial_stop_value)
                else np.nan
            )
            risk_amount = risk_distance * shares * multiplier
            if np.isfinite(risk_amount) and risk_amount > 0 and initial_stop_value > 0:
                initial_risk = float(risk_amount)
                risk_basis = "initial_stop"
            else:
                initial_risk = np.nan
                initial_stop_value = np.nan
                risk_basis = "unavailable"
        else:
            risk = atr_by_key.get((symbol, entry_date))
            initial_risk = (
                float(risk) * shares * multiplier
                if risk is not None and np.isfinite(risk)
                else np.nan
            )
            initial_stop_value = np.nan
            risk_basis = "atr"
        r_multiple = (
            float(net_pnl) / initial_risk
            if np.isfinite(initial_risk) and initial_risk > 0
            else np.nan
        )
        denom = shares * reference_entry
        mae_bps = float(trade.mae) / denom * 10_000.0 if denom else 0.0
        mfe_bps = float(trade.mfe) / denom * 10_000.0 if denom else 0.0
        if trade.stop is not None:
            exit_reason = "stop"
        elif exit_date == final_dates.get(symbol):
            exit_reason = "window_end"
        else:
            exit_reason = "signal"

        entry_signal = pd.Timestamp(entry_order[0] if entry_order is not None else entry_date)
        exit_signal = pd.Timestamp(exit_order[0] if exit_order is not None else exit_date)
        rows.append(
            {
                "run_id": run_id,
                "fold_id": fold_id,
                "trade_id": f"{fold_id}-{position:05d}",
                "instrument": symbol,
                "side": side,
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
                "funding": funding_cost,
                "net_pnl": net_pnl,
                "broker_pnl": float(trade.pnl),
                "currency": cost.currency,
                "exit_reason": exit_reason,
                "bars_held": int(trade.bars),
                "mae_bps": mae_bps,
                "mfe_bps": mfe_bps,
                "initial_risk": initial_risk,
                "r_multiple": r_multiple,
                "initial_stop_loss": initial_stop_value,
                "risk_basis": risk_basis,
            }
        )
    if not rows:
        return empty_trades()
    return pd.DataFrame(rows, columns=TRADE_COLUMNS)


def _cost_column(trades: pd.DataFrame, name: str) -> pd.Series:
    if name in trades.columns:
        return trades[name].astype(float)
    return pd.Series(0.0, index=trades.index, dtype="float64")


def net_after_stress(
    trades: pd.DataFrame,
    *,
    spread_multiplier: float = 2.0,
    slippage_multiplier: float = 2.0,
    commission_multiplier: float = 1.0,
    carry_multiplier: float = 1.0,
    funding_multiplier: float = 1.0,
) -> pd.Series:
    if trades.empty:
        return pd.Series(dtype="float64")
    return (
        trades["gross_pnl"].astype(float)
        - _cost_column(trades, "spread_cost") * spread_multiplier
        - _cost_column(trades, "slippage_cost") * slippage_multiplier
        - _cost_column(trades, "commission") * commission_multiplier
        - _cost_column(trades, "carry") * carry_multiplier
        - _cost_column(trades, "funding") * funding_multiplier
    )


def concat_trades(parts: Sequence[pd.DataFrame]) -> pd.DataFrame:
    usable = []
    for part in parts:
        if part.empty:
            continue
        if "funding" not in part.columns:
            part = part.copy()
            part["funding"] = 0.0
        usable.append(part)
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
            "funding": 0.0,
            "expectancy": None,
            "win_rate": None,
            "profit_factor": None,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "active_days": 0,
            "dominant_trade_share": None,
        }

    net = trades["net_pnl"].astype(float)
    wins = net[net > 0]
    losses = net[net < 0]
    equity = initial_cash + net.cumsum()
    peaks = equity.cummax()
    drawdown = equity - peaks
    max_drawdown = float(-drawdown.min())
    drawdown_pct = float(((-drawdown) / peaks).max() * 100.0) if len(equity) else 0.0
    days = pd.to_datetime(trades["fill_time"]).dt.date
    positive_total = float(wins.sum())
    funding_total = float(_cost_column(trades, "funding").sum())
    return {
        "trades": int(len(trades)),
        "net_pnl": float(net.sum()),
        "gross_pnl": float(trades["gross_pnl"].astype(float).sum()),
        "costs": float(
            (
                _cost_column(trades, "spread_cost")
                + _cost_column(trades, "slippage_cost")
                + _cost_column(trades, "commission")
                + _cost_column(trades, "carry")
                + _cost_column(trades, "funding")
            ).sum()
        ),
        "funding": funding_total,
        "expectancy": float(net.mean()),
        "win_rate": float(len(wins) / len(trades)),
        "profit_factor": float(positive_total / abs(float(losses.sum())))
        if len(losses) and losses.sum() != 0
        else None,
        "max_drawdown": max_drawdown,
        "max_drawdown_pct": drawdown_pct,
        "active_days": int(days.nunique()),
        "dominant_trade_share": float(wins.max() / positive_total)
        if len(wins) and positive_total
        else None,
    }
