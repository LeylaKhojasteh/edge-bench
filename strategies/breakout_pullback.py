"""Two-bar breakout followed by a pullback entry."""

from __future__ import annotations

import numpy as np
import pandas as pd
from pybroker import ExecContext, hyperparam, indicator

from edgebench.strategies import StrategySpec, register_strategy

STRATEGY = {
    "name": "breakout_pullback",
    "display_name": "Breakout Pullback",
    "description": (
        "Previous bar closes above the prior channel high; current bar pulls "
        "back near that breakout level and closes bullish above it."
    ),
    "params": [
        {
            "name": "lookback",
            "default": 20,
            "low": 10,
            "high": 100,
            "step": 1,
        },
        {
            "name": "pullback_atr",
            "default": 0.5,
            "low": 0.1,
            "high": 1.5,
            "step": 0.1,
        },
    ],
    "warmup": 30,
}


def _rolling_high(data, lookback):
    window = int(lookback)
    return pd.Series(data.high, dtype="float64").rolling(window).max().to_numpy()


def _atr(data, period):
    high = pd.Series(data.high, dtype="float64")
    low = pd.Series(data.low, dtype="float64")
    close = pd.Series(data.close, dtype="float64")
    previous_close = close.shift(1)
    true_range = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    ).max(axis=1)
    return true_range.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean().to_numpy()


def _ema(data, period):
    return (
        pd.Series(data.close, dtype="float64")
        .ewm(span=period, adjust=False, min_periods=period)
        .mean()
        .to_numpy()
    )


@register_strategy(STRATEGY)
def build(name, spec, *, sizing, step, precision):
    lookback = hyperparam(
        "lookback",
        default=20,
        low=10,
        high=100,
        step=1,
    )
    pullback_atr = hyperparam(
        "pullback_atr",
        default=0.5,
        low=0.1,
        high=1.5,
        step=0.1,
    )
    channel = indicator("breakout_pullback_channel", _rolling_high, lookback=lookback)
    atr = indicator("breakout_pullback_atr", _atr, period=14)
    exit_ema = indicator("breakout_pullback_exit_ema", _ema, period=20)

    def execute(ctx: ExecContext) -> None:
        highs = ctx.indicator("breakout_pullback_channel")
        atr_values = ctx.indicator("breakout_pullback_atr")
        ema_values = ctx.indicator("breakout_pullback_exit_ema")
        if (
            len(highs) < 3
            or np.isnan(highs[-3])
            or np.isnan(atr_values[-1])
            or np.isnan(ema_values[-1])
        ):
            return

        closes = np.asarray(ctx.close, dtype=float)
        opens = np.asarray(ctx.open, dtype=float)
        lows = np.asarray(ctx.low, dtype=float)
        breakout_level = float(highs[-3])
        threshold = breakout_level + float(ctx.hyperparam("pullback_atr")) * float(atr_values[-1])

        position = ctx.long_pos()
        if position is None:
            breakout_bar = closes[-2] > breakout_level
            pullback = lows[-1] <= threshold
            resumed = closes[-1] > breakout_level and closes[-1] > opens[-1]
            if breakout_bar and pullback and resumed:
                shares = sizing.shares(ctx, step=step, precision=precision)
                if shares > 0:
                    ctx.buy_shares = shares
        elif closes[-1] < float(ema_values[-1]):
            ctx.sell_all_shares()

    def score(ctx: ExecContext) -> None:
        ema_values = ctx.indicator("breakout_pullback_exit_ema")
        if len(ema_values) < 1 or np.isnan(ema_values[-1]):
            return
        ctx.long_score = float(np.asarray(ctx.close)[-1] - ema_values[-1])

    return StrategySpec(
        name=name,
        display_name=STRATEGY["display_name"],
        hyperparams=[lookback, pullback_atr],
        indicators=[channel, atr, exit_ema],
        execute=execute,
        score=score,
        defaults={"lookback": 20.0, "pullback_atr": 0.5},
        user_to_internal={
            "lookback": "lookback",
            "pullback_atr": "pullback_atr",
        },
        warmup=30,
    )
