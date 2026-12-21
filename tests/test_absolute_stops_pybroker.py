from __future__ import annotations

import warnings
from decimal import Decimal

import pandas as pd
import pytest
from pybroker import ExecContext, PriceType, Strategy, StrategyConfig
from pybroker.portfolio import Stop
from pybroker.slippage import SlippageContext, SlippageModel

assert "price" in Stop._fields and "r_multiple" in Stop._fields, (
    "The pinned lib-pybroker build with absolute stops is not installed."
)


def _make_df(rows):
    frame = pd.DataFrame(rows)
    frame["symbol"] = "TEST"
    frame["date"] = pd.date_range("2024-01-01", periods=len(frame), freq="1h")
    return frame


def _run(
    rows,
    setup,
    *,
    fee: float = 0.0,
    slippage_bps: float = 0.0,
    execute_fn=None,
    exit_on_last_bar: bool = False,
):
    frame = _make_df(rows)

    def fee_fn(info):
        return info.shares * info.fill_price * Decimal(str(fee))

    config = StrategyConfig(
        initial_cash=100_000.0,
        fee_mode=fee_fn if fee else None,
        fee_amount=0.0,
        enable_fractional_shares=True,
        round_fill_price=False,
        round_test_result=False,
        return_stops=True,
        exit_on_last_bar=exit_on_last_bar,
        exit_sell_fill_price=PriceType.OPEN,
        exit_cover_fill_price=PriceType.OPEN,
        record_portfolio_bars=True,
        record_position_bars=True,
    )
    strategy = Strategy(
        frame,
        frame["date"].iloc[0],
        frame["date"].iloc[-1],
        config,
    )
    if slippage_bps:

        class TestSlippage(SlippageModel):
            def apply_slippage(self, ctx: SlippageContext):
                bps = Decimal(str(slippage_bps)) / Decimal("10000")
                multiplier = Decimal("1") + bps if ctx.side == "buy" else Decimal("1") - bps
                return ctx.shares, ctx.fill_price * multiplier

        strategy.set_slippage_model(TestSlippage())

    if execute_fn is None:

        def execute(ctx: ExecContext):
            if ctx.session.get("signaled"):
                return
            if ctx.long_pos() is None and ctx.short_pos() is None:
                ctx.session["signaled"] = True
                setup(ctx)

    else:
        execute = execute_fn

    strategy.add_execution(execute, ["TEST"])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = strategy.backtest(timeframe="1h", warmup=2, calc_bootstrap=False)
    return result, caught


BASE = [
    {"open": 2300.0, "high": 2301.0, "low": 2299.0, "close": 2300.0},
    {"open": 2300.0, "high": 2301.0, "low": 2299.0, "close": 2300.0},
    {"open": 2300.0, "high": 2301.0, "low": 2299.0, "close": 2300.0},
    {"open": 2305.0, "high": 2306.0, "low": 2290.0, "close": 2300.0},
    {"open": 2300.0, "high": 2301.0, "low": 2270.0, "close": 2290.0},
    {"open": 2290.0, "high": 2295.0, "low": 2288.0, "close": 2292.0},
]


def _long_sl(ctx: ExecContext):
    ctx.buy_shares = 1.0
    ctx.buy_fill_price = PriceType.OPEN
    ctx.stop_loss_price = 2280.0


def _long_sl_tp(ctx: ExecContext):
    ctx.buy_shares = 1.0
    ctx.buy_fill_price = PriceType.OPEN
    ctx.stop_loss_price = 2280.0
    ctx.stop_profit_price = 2330.0


def _short_sl_tp(ctx: ExecContext):
    ctx.sell_shares = 1.0
    ctx.sell_fill_price = PriceType.OPEN
    ctx.stop_loss_price = 2330.0
    ctx.stop_profit_price = 2280.0


def test_long_absolute_stop_keeps_fixed_price():
    result, _ = _run(BASE, _long_sl)
    trade = result.trades.iloc[0]
    assert float(trade.entry) == 2305.0
    assert float(trade.exit) == 2280.0
    assert trade.stop == "loss"
    assert pd.Timestamp(trade.exit_date) == pd.Timestamp("2024-01-01 04:00")


def test_long_absolute_stop_gap_fills_at_open():
    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2260.0,
        "high": 2270.0,
        "low": 2250.0,
        "close": 2265.0,
    }
    result, _ = _run(rows, _long_sl)
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2260.0
    assert trade.stop == "loss"


def test_absolute_stop_active_on_entry_bar():
    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2305.0,
        "high": 2306.0,
        "low": 2270.0,
        "close": 2290.0,
    }
    result, _ = _run(rows, _long_sl)
    trade = result.trades.iloc[0]
    assert pd.Timestamp(trade.entry_date) == pd.Timestamp(trade.exit_date)
    assert float(trade.exit) == 2280.0
    assert trade.stop == "loss"


def test_simultaneous_levels_prefer_stop_loss():
    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2300.0,
        "high": 2400.0,
        "low": 2200.0,
        "close": 2300.0,
    }
    result, _ = _run(rows, _long_sl_tp)
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2280.0
    assert trade.stop == "loss"


def test_open_gap_checked_before_intrabar_sl_priority():
    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2350.0,
        "high": 2360.0,
        "low": 2270.0,
        "close": 2355.0,
    }
    result, _ = _run(rows, _long_sl_tp)
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2350.0
    assert trade.stop == "profit"


def test_short_absolute_stop_and_gap():
    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2305.0,
        "high": 2310.0,
        "low": 2300.0,
        "close": 2305.0,
    }
    rows[4] = {
        "open": 2340.0,
        "high": 2350.0,
        "low": 2330.0,
        "close": 2345.0,
    }
    result, _ = _run(rows, _short_sl_tp)
    trade = result.trades.iloc[0]
    assert float(trade.entry) == 2305.0
    assert float(trade.exit) == 2340.0
    assert trade.stop == "loss"


def test_short_entry_bar_prefers_stop_loss_when_both_levels_touched():
    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2305.0,
        "high": 2350.0,
        "low": 2250.0,
        "close": 2300.0,
    }
    result, _ = _run(rows, _short_sl_tp)
    trade = result.trades.iloc[0]
    assert pd.Timestamp(trade.entry_date) == pd.Timestamp(trade.exit_date)
    assert float(trade.exit) == 2330.0
    assert trade.stop == "loss"


def test_short_profit_gap_fills_at_open():
    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2305.0,
        "high": 2310.0,
        "low": 2300.0,
        "close": 2305.0,
    }
    rows[4] = {
        "open": 2250.0,
        "high": 2260.0,
        "low": 2240.0,
        "close": 2255.0,
    }
    result, _ = _run(rows, _short_sl_tp)
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2250.0
    assert trade.stop == "profit"


@pytest.mark.parametrize(
    ("side", "setup", "bars", "expected_exit"),
    [
        (
            "long",
            lambda ctx: (
                setattr(ctx, "buy_shares", 1.0),
                setattr(ctx, "buy_fill_price", PriceType.OPEN),
                setattr(ctx, "stop_loss_price", 2280.0),
                setattr(ctx, "stop_profit_r", 2.0),
            ),
            {
                4: {
                    "open": 2300.0,
                    "high": 2360.0,
                    "low": 2290.0,
                    "close": 2350.0,
                }
            },
            2355.0,
        ),
        (
            "short",
            lambda ctx: (
                setattr(ctx, "sell_shares", 1.0),
                setattr(ctx, "sell_fill_price", PriceType.OPEN),
                setattr(ctx, "stop_loss_price", 2330.0),
                setattr(ctx, "stop_profit_r", 2.0),
            ),
            {
                4: {
                    "open": 2300.0,
                    "high": 2310.0,
                    "low": 2240.0,
                    "close": 2250.0,
                }
            },
            2255.0,
        ),
    ],
)
def test_stop_profit_r_uses_actual_entry(side, setup, bars, expected_exit):
    rows = [dict(row) for row in BASE]
    for index, values in bars.items():
        rows[index] = values
    result, _ = _run(rows, setup)
    trade = result.trades.iloc[0]
    assert float(trade.entry) == 2305.0
    assert float(trade.exit) == expected_exit
    assert trade.stop == "profit"


@pytest.mark.parametrize(
    ("setup", "entry_open", "message"),
    [
        (
            _long_sl,
            2270.0,
            "stop_loss_price 2280.0 must be below the long entry reference price 2270.0",
        ),
        (
            lambda ctx: (
                setattr(ctx, "buy_shares", 1.0),
                setattr(ctx, "buy_fill_price", PriceType.OPEN),
                setattr(ctx, "stop_profit_price", 2300.0),
            ),
            2310.0,
            "stop_profit_price 2300.0 must be above the long entry reference price 2310.0",
        ),
    ],
)
def test_invalid_entry_level_rejects_order_before_trade(setup, entry_open, message):
    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": entry_open,
        "high": entry_open + 5.0,
        "low": entry_open - 5.0,
        "close": entry_open,
    }
    result, caught = _run(rows, setup)
    assert result.trades.empty
    assert result.orders.empty
    assert any(
        "Rejected buy order" in str(item.message) and message in str(item.message)
        for item in caught
    )


def test_absolute_and_r_combinations():
    def long_pct_tp(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2280.0
        ctx.stop_profit_pct = 2.0

    def long_pct_r(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_pct = 1.0
        ctx.stop_profit_r = 2.0

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2300.0,
        "high": 2360.0,
        "low": 2270.0,
        "close": 2350.0,
    }
    first, _ = _run(rows, long_pct_tp)
    assert float(first.trades.iloc[0].exit) == 2280.0
    second, _ = _run(rows, long_pct_r)
    assert float(second.trades.iloc[0].entry) == 2305.0
    assert float(second.trades.iloc[0].exit) == pytest.approx(2281.95)


@pytest.mark.parametrize(
    ("attribute", "value", "match"),
    [
        ("stop_loss_pct", 1.0, "Only one of stop_loss"),
        ("stop_loss_limit", 2270.0, "cannot be used with absolute"),
        ("stop_loss_exit_price", PriceType.OPEN, "cannot be used"),
    ],
)
def test_conflicting_stop_settings_raise_clear_error(attribute, value, match):
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2280.0
        setattr(ctx, attribute, value)

    with pytest.raises(ValueError, match=match):
        _run(BASE, setup)


def test_stop_profit_r_requires_loss_stop():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_profit_r = 2.0

    with pytest.raises(ValueError, match="stop_profit_r requires"):
        _run(BASE, setup)


def test_conflicting_profit_settings_raise_clear_error():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2280.0
        ctx.stop_profit_price = 2330.0
        ctx.stop_profit_r = 2.0

    with pytest.raises(ValueError, match="Only one of stop_profit"):
        _run(BASE, setup)


def test_costs_and_slippage_applied_once():
    result, _ = _run(BASE, _long_sl, fee=0.001, slippage_bps=5.0)
    orders = result.orders.set_index("order_type")
    entry = orders.loc["market"]
    exit_order = orders.loc["stop_loss"]
    assert float(entry.market_price) == 2305.0
    assert float(entry.fill_price) == pytest.approx(2305.0 * (1.0 + 5.0 / 10_000.0))
    assert float(exit_order.market_price) == 2280.0
    assert float(exit_order.fill_price) == pytest.approx(2280.0 * (1.0 - 5.0 / 10_000.0))
    assert float(entry.fees) == pytest.approx(float(entry.fill_price) * 0.001)
    assert float(exit_order.fees) == pytest.approx(float(exit_order.fill_price) * 0.001)


def test_limit_entry_absolute_stop_active_on_entry_bar():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.buy_limit_price = 2305.0
        ctx.stop_loss_price = 2280.0

    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2305.0,
        "high": 2306.0,
        "low": 2270.0,
        "close": 2290.0,
    }
    result, _ = _run(rows, setup)
    assert result.orders.iloc[0]["order_type"] == "limit"
    trade = result.trades.iloc[0]
    assert pd.Timestamp(trade.entry_date) == pd.Timestamp(trade.exit_date)
    assert float(trade.exit) == 2280.0
    assert trade.stop == "loss"


def test_non_open_fill_starts_stop_checks_next_bar():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.CLOSE
        ctx.stop_loss_price = 2280.0

    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2305.0,
        "high": 2306.0,
        "low": 2270.0,
        "close": 2305.0,
    }
    rows[4] = {
        "open": 2300.0,
        "high": 2301.0,
        "low": 2275.0,
        "close": 2290.0,
    }
    result, _ = _run(rows, setup)
    trade = result.trades.iloc[0]
    assert pd.Timestamp(trade.entry_date) == pd.Timestamp("2024-01-01 03:00")
    assert pd.Timestamp(trade.exit_date) == pd.Timestamp("2024-01-01 04:00")
    assert float(trade.exit) == 2280.0
    assert trade.stop == "loss"


def test_trailing_stop_remains_available_with_absolute_stop():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2200.0
        ctx.stop_trailing_pct = 2.0

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2300.0,
        "high": 2400.0,
        "low": 2360.0,
        "close": 2390.0,
    }
    rows[5] = {
        "open": 2390.0,
        "high": 2395.0,
        "low": 2300.0,
        "close": 2310.0,
    }
    result, _ = _run(rows, setup)
    trade = result.trades.iloc[0]
    assert trade.stop == "trailing"
    assert float(trade.exit) == pytest.approx(2352.0)


def test_scheduled_open_exit_precedes_intrabar_stop_hit():
    def execute(ctx: ExecContext):
        if not ctx.session.get("entered"):
            if ctx.long_pos() is None and ctx.short_pos() is None:
                ctx.session["entered"] = True
                _long_sl(ctx)
        elif not ctx.session.get("exited") and ctx.long_pos() is not None:
            ctx.session["exited"] = True
            ctx.sell_fill_price = PriceType.OPEN
            ctx.sell_all_shares()

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2300.0,
        "high": 2305.0,
        "low": 2270.0,
        "close": 2290.0,
    }
    result, _ = _run(rows, None, execute_fn=execute)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2300.0
    assert trade.stop is None
    assert (result.orders["order_type"] == "stop_loss").sum() == 0


def test_open_gap_stop_precedes_scheduled_exit():
    def execute(ctx: ExecContext):
        if not ctx.session.get("entered"):
            if ctx.long_pos() is None and ctx.short_pos() is None:
                ctx.session["entered"] = True
                _long_sl(ctx)
        elif not ctx.session.get("exited") and ctx.long_pos() is not None:
            ctx.session["exited"] = True
            ctx.sell_fill_price = PriceType.OPEN
            ctx.sell_all_shares()

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2260.0,
        "high": 2270.0,
        "low": 2250.0,
        "close": 2265.0,
    }
    result, _ = _run(rows, None, execute_fn=execute)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2260.0
    assert trade.stop == "loss"
    assert (result.orders["type"] == "sell").sum() == 1


def test_rejected_entry_component_does_not_block_valid_exit():
    def execute(ctx: ExecContext):
        if not ctx.session.get("entered"):
            if ctx.long_pos() is None and ctx.short_pos() is None:
                ctx.session["entered"] = True
                ctx.sell_shares = 1.0
                ctx.sell_fill_price = PriceType.OPEN
                ctx.stop_loss_price = 2330.0
        elif not ctx.session.get("flipped") and ctx.short_pos() is not None:
            ctx.session["flipped"] = True
            ctx.buy_shares = 2.0
            ctx.buy_fill_price = PriceType.OPEN
            ctx.stop_loss_price = 2310.0

    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2305.0,
        "high": 2308.0,
        "low": 2300.0,
        "close": 2305.0,
    }
    rows[4] = {
        "open": 2305.0,
        "high": 2310.0,
        "low": 2300.0,
        "close": 2305.0,
    }
    result, caught = _run(rows, None, execute_fn=execute)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert trade.type == "short"
    assert float(trade.exit) == 2305.0
    assert trade.stop is None
    assert (result.orders["type"] == "buy").sum() == 1
    assert result.orders.loc[result.orders["type"] == "buy", "shares"].sum() == 1
    assert any(
        "Rejected buy order" in str(item.message) and "stop_loss_price 2310.0" in str(item.message)
        for item in caught
    )


def test_entry_validation_checks_raw_open_even_when_slipped_fill_is_valid():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2280.0

    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2270.0,
        "high": 2295.0,
        "low": 2265.0,
        "close": 2290.0,
    }
    result, caught = _run(rows, setup, slippage_bps=200.0)
    assert result.trades.empty
    assert result.orders.empty
    assert any(
        "must be below the long entry reference price 2270.0" in str(item.message)
        for item in caught
    )


def test_entry_validation_checks_slipped_fill_price():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_profit_price = 2300.0

    rows = [dict(row) for row in BASE]
    rows[3] = {
        "open": 2290.0,
        "high": 2305.0,
        "low": 2285.0,
        "close": 2300.0,
    }
    result, caught = _run(rows, setup, slippage_bps=200.0)
    assert result.trades.empty
    assert result.orders.empty
    assert any(
        "must be above the long executed entry price" in str(item.message) for item in caught
    )


def test_partial_exit_then_remaining_stop_same_bar():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 2.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2280.0

    def execute(ctx: ExecContext):
        if not ctx.session.get("entered"):
            if ctx.long_pos() is None and ctx.short_pos() is None:
                ctx.session["entered"] = True
                setup(ctx)
        elif not ctx.session.get("partial") and ctx.long_pos() is not None:
            ctx.session["partial"] = True
            ctx.sell_shares = 1.0
            ctx.sell_fill_price = PriceType.OPEN

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2300.0,
        "high": 2305.0,
        "low": 2270.0,
        "close": 2290.0,
    }
    result, _ = _run(rows, None, execute_fn=execute)
    assert len(result.trades) == 2
    ordered = result.trades.sort_values("exit")
    assert [float(value) for value in ordered["exit"]] == [2280.0, 2300.0]
    assert [float(value) for value in ordered["shares"]] == [1.0, 1.0]
    assert ordered.iloc[0]["stop"] == "loss"
    assert pd.isna(ordered.iloc[1]["stop"])
    assert all(float(value) == 2280.0 for value in ordered["initial_stop"])
    assert bool(ordered.iloc[0]["uses_absolute_stops"])


def test_forced_end_of_backtest_exit_with_absolute_stop():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2200.0

    rows = [dict(row) for row in BASE]
    rows[5] = {
        "open": 2290.0,
        "high": 2295.0,
        "low": 2288.0,
        "close": 2292.0,
    }
    result, _ = _run(rows, setup, exit_on_last_bar=True)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2290.0
    assert trade.stop is None
    assert float(trade.initial_stop) == 2200.0


def test_forced_open_exit_precedes_intrabar_stop_and_updates_capture():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2280.0

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2300.0,
        "high": 2305.0,
        "low": 2290.0,
        "close": 2300.0,
    }
    rows[5] = {
        "open": 2300.0,
        "high": 2305.0,
        "low": 2270.0,
        "close": 2290.0,
    }
    result, _ = _run(rows, setup, exit_on_last_bar=True)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2300.0
    assert trade.stop is None
    final_positions = result.positions.xs("TEST", level="symbol")
    last_date = pd.Timestamp("2024-01-01 05:00")
    if last_date in final_positions.index:
        assert float(final_positions.loc[last_date]["long_shares"]) == 0.0
    else:
        assert final_positions.index.max() < last_date
    final_bar = result.portfolio.loc[pd.Timestamp("2024-01-01 05:00")]
    assert float(final_bar["notional"]) == 0.0


@pytest.mark.parametrize(
    "setup",
    [
        lambda ctx: (
            setattr(ctx, "buy_shares", 1.0),
            setattr(ctx, "buy_fill_price", PriceType.CLOSE),
            setattr(ctx, "stop_loss_price", 2280.0),
        ),
        lambda ctx: (
            setattr(ctx, "sell_shares", 1.0),
            setattr(ctx, "sell_fill_price", PriceType.CLOSE),
            setattr(ctx, "stop_loss_price", 2310.0),
        ),
    ],
)
def test_non_open_entry_on_last_bar_blocked_after_forced_open_exit(setup):
    def execute(ctx: ExecContext):
        if ctx.session.get("signaled"):
            return
        if ctx.long_pos() is not None or ctx.short_pos() is not None:
            return
        count = ctx.session.get("count", 0) + 1
        ctx.session["count"] = count
        if count < 3:
            return
        ctx.session["signaled"] = True
        setup(ctx)

    result, _ = _run(BASE, None, execute_fn=execute, exit_on_last_bar=True)
    assert result.trades.empty
    assert result.orders.empty
    assert result.positions.empty


def test_hold_bars_open_exit_precedes_intrabar_stop():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.sell_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2280.0
        ctx.hold_bars = 1

    result, _ = _run(BASE, setup)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2300.0
    assert trade.stop == "bar"
    assert pd.Timestamp(trade.exit_date) == pd.Timestamp("2024-01-01 04:00")


def test_initial_stop_metadata_survives_stop_cancel():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2200.0

    def execute(ctx: ExecContext):
        if not ctx.session.get("entered"):
            if ctx.long_pos() is None and ctx.short_pos() is None:
                ctx.session["entered"] = True
                setup(ctx)
        elif not ctx.session.get("canceled") and ctx.long_pos() is not None:
            ctx.session["canceled"] = True
            ctx.cancel_stops("TEST")

    result, _ = _run(rows=BASE, setup=None, execute_fn=execute, exit_on_last_bar=True)
    trade = result.trades.iloc[0]
    assert trade.stop is None
    assert float(trade.initial_stop) == 2200.0
    assert bool(trade.uses_absolute_stops)


def test_profit_only_new_interface_has_no_initial_stop():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_profit_price = 2330.0

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2320.0,
        "high": 2350.0,
        "low": 2310.0,
        "close": 2340.0,
    }
    result, _ = _run(rows, setup)
    trade = result.trades.iloc[0]
    assert trade.stop == "profit"
    assert bool(trade.uses_absolute_stops)
    assert trade.initial_stop is None or pd.isna(trade.initial_stop)


def test_non_open_exit_runs_after_intrabar_stops():
    def execute(ctx: ExecContext):
        if not ctx.session.get("entered"):
            if ctx.long_pos() is None and ctx.short_pos() is None:
                ctx.session["entered"] = True
                _long_sl(ctx)
        elif not ctx.session.get("exited") and ctx.long_pos() is not None:
            ctx.session["exited"] = True
            ctx.sell_fill_price = PriceType.CLOSE
            ctx.sell_all_shares()

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2300.0,
        "high": 2305.0,
        "low": 2270.0,
        "close": 2290.0,
    }
    result, _ = _run(rows, None, execute_fn=execute)
    assert len(result.trades) == 1
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2280.0
    assert trade.stop == "loss"


def test_time_stop_combines_with_absolute_stop():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.sell_fill_price = PriceType.OPEN
        ctx.stop_loss_price = 2200.0
        ctx.hold_bars = 1

    rows = [dict(row) for row in BASE]
    result, _ = _run(rows, setup)
    trade = result.trades.iloc[0]
    assert trade.stop == "bar"
    assert float(trade.exit) == 2300.0
    assert pd.Timestamp(trade.exit_date) == pd.Timestamp("2024-01-01 04:00")


def test_trade_order_ids_match_multiple_same_direction_orders():
    from decimal import Decimal

    from pybroker.portfolio import Portfolio

    portfolio = Portfolio(
        cash=100_000.0,
        fee_mode=None,
        fee_amount=0,
        enable_fractional_shares=True,
    )
    date = pd.Timestamp("2024-01-01 00:00").to_datetime64()
    first_entry = portfolio.buy(
        date,
        "TEST",
        Decimal("1"),
        Decimal("100"),
        market_price=Decimal("100"),
    )
    second_entry = portfolio.buy(
        date,
        "TEST",
        Decimal("1"),
        Decimal("105"),
        market_price=Decimal("105"),
    )
    assert [entry.entry_order_id for entry in portfolio.long_positions["TEST"].entries] == [
        first_entry.id,
        second_entry.id,
    ]
    first_exit = portfolio.sell(
        date,
        "TEST",
        Decimal("1"),
        Decimal("110"),
        market_price=Decimal("110"),
    )
    second_exit = portfolio.sell(
        date,
        "TEST",
        Decimal("1"),
        Decimal("115"),
        market_price=Decimal("115"),
    )
    trades = list(portfolio.trades)
    assert [(trade.entry_order_id, trade.exit_order_id) for trade in trades] == [
        (first_entry.id, first_exit.id),
        (second_entry.id, second_exit.id),
    ]


def test_legacy_distance_stop_behavior_is_preserved():
    def setup(ctx: ExecContext):
        ctx.buy_shares = 1.0
        ctx.buy_fill_price = PriceType.OPEN
        ctx.stop_loss = 20.0

    rows = [dict(row) for row in BASE]
    rows[4] = {
        "open": 2260.0,
        "high": 2270.0,
        "low": 2250.0,
        "close": 2265.0,
    }
    result, _ = _run(rows, setup)
    trade = result.trades.iloc[0]
    assert float(trade.exit) == 2270.0
    assert trade.stop == "loss"
