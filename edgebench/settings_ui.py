"""Streamlit editor for global research defaults: simple and advanced tabs."""

from __future__ import annotations

import copy
import json
from typing import Any

import streamlit as st

from edgebench.config import load_strategies
from edgebench.i18n import translate_text
from edgebench.research import ResearchContext
from edgebench.settings import SettingsError, save_config


def _number(value: Any, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _render_costs(costs: dict[str, Any]) -> None:
    for symbol, raw in list(costs.items()):
        if symbol.startswith("_") or not isinstance(raw, dict):
            continue
        st.markdown(f"**{symbol}**")
        material = raw.get("material", {})
        cols = st.columns(4)
        with cols[0]:
            raw["currency"] = st.text_input(
                "ارز",
                value=str(raw.get("currency", "")),
                key=f"cost_{symbol}_currency",
            )
            raw["spread_bps"] = st.number_input(
                "اسپرد (bps)",
                min_value=0.0,
                value=_number(raw.get("spread_bps")),
                step=0.1,
                key=f"cost_{symbol}_spread",
            )
        with cols[1]:
            raw["slippage_bps"] = st.number_input(
                "اسلیپیج (bps)",
                min_value=0.0,
                value=_number(raw.get("slippage_bps")),
                step=0.1,
                key=f"cost_{symbol}_slippage",
            )
            raw["commission_bps"] = st.number_input(
                "کمیسیون (bps)",
                min_value=0.0,
                value=_number(raw.get("commission_bps")),
                step=0.1,
                key=f"cost_{symbol}_commission",
            )
        with cols[2]:
            raw["carry_bps_per_day"] = st.number_input(
                "هزینهٔ نگهداری (bps/روز)",
                min_value=0.0,
                value=_number(raw.get("carry_bps_per_day")),
                step=0.1,
                key=f"cost_{symbol}_carry",
            )
        with cols[3]:
            raw["material"] = {
                "spread": st.checkbox(
                    "اسپرد مهم",
                    value=bool(material.get("spread", True)),
                    key=f"cost_{symbol}_m_spread",
                ),
                "slippage": st.checkbox(
                    "اسلیپیج مهم",
                    value=bool(material.get("slippage", True)),
                    key=f"cost_{symbol}_m_slippage",
                ),
                "commission": st.checkbox(
                    "کمیسیون مهم",
                    value=bool(material.get("commission", True)),
                    key=f"cost_{symbol}_m_commission",
                ),
                "carry": st.checkbox(
                    "هزینهٔ نگهداری مهم",
                    value=bool(material.get("carry", False)),
                    key=f"cost_{symbol}_m_carry",
                ),
            }
        costs[symbol] = raw


def render_settings(context: ResearchContext) -> None:
    settings = copy.deepcopy(context.settings)
    costs = copy.deepcopy(context.costs)
    strategies = copy.deepcopy(load_strategies(context.root))
    execution = settings.setdefault("execution", {})
    risk = execution.setdefault("risk", {})
    orders = execution.setdefault("orders", {})
    margin_call = execution.setdefault("margin_call", {})
    capture = execution.setdefault("capture", {})
    sizing = settings.setdefault("sizing", {})
    validation = settings.setdefault("validation", {})
    optimize = settings.setdefault("optimize", {})
    walkforward = settings.setdefault("walkforward", {})

    st.markdown(
        '<div class="section-title">پیش‌فرض‌های سراسری پژوهش</div>',
        unsafe_allow_html=True,
    )

    with st.form("global_settings", border=True):
        simple_tab, advanced_tab = st.tabs([translate_text("ساده"), translate_text("پیشرفته")])

        with simple_tab:
            core = st.columns(2)
            with core[0]:
                initial_cash = st.number_input(
                    "سرمایهٔ اولیه",
                    min_value=1.0,
                    value=_number(sizing.get("initial_cash", 100000.0), 100000.0),
                    step=1000.0,
                    key="settings_initial_cash",
                )
                position_mode = st.selectbox(
                    "حالت پوزیشن",
                    ["default", "long_only", "short_only"],
                    index=["default", "long_only", "short_only"].index(
                        str(execution.get("position_mode", "default"))
                    ),
                    key="settings_position_mode",
                )
                stop_loss = st.number_input(
                    "حد ضرر (%)",
                    min_value=0.0,
                    value=_number(risk.get("stop_loss_pct")),
                    step=0.1,
                    key="settings_stop_loss",
                )
                training_fraction = st.number_input(
                    "نسبت آموزش",
                    min_value=0.01,
                    max_value=0.99,
                    value=_number(validation.get("training_fraction", 0.25), 0.25),
                    step=0.05,
                    key="settings_training_fraction",
                )
            with core[1]:
                sizing_mode = st.selectbox(
                    "حالت حجم",
                    ["target_percent", "value", "amount", "lots"],
                    index=["target_percent", "value", "amount", "lots"].index(
                        str(sizing.get("mode", "value"))
                    ),
                    key="settings_size_mode",
                )
                target_percent = _number(sizing.get("target_percent", 0.1), 0.1)
                size_value = _number(
                    sizing.get("value", sizing.get("notional", 10000.0)),
                    10000.0,
                )
                size_amount = _number(sizing.get("amount", 0.01), 0.01)
                if sizing_mode == "target_percent":
                    target_percent = st.number_input(
                        "درصد سرمایه",
                        min_value=0.001,
                        max_value=1.0,
                        value=target_percent,
                        step=0.05,
                        key="settings_target_percent",
                    )
                elif sizing_mode == "value":
                    size_value = st.number_input(
                        "ارزش ثابت",
                        min_value=1.0,
                        value=size_value,
                        step=1000.0,
                        key="settings_size_value",
                    )
                else:
                    size_amount = st.number_input(
                        "تعداد ثابت",
                        min_value=0.000001,
                        value=size_amount,
                        step=0.01,
                        format="%.6f",
                        key="settings_size_amount",
                    )
                max_loss_pct = st.number_input(
                    "حداکثر ضرر قابل تحمل (% سرمایه)",
                    min_value=0.0,
                    max_value=100.0,
                    value=_number(validation.get("max_tolerable_loss_pct", 0.4), 0.4) * 100.0,
                    step=1.0,
                    key="settings_max_loss_pct",
                )
                take_profit = st.number_input(
                    "حد سود (%)",
                    min_value=0.0,
                    value=_number(risk.get("take_profit_pct")),
                    step=0.1,
                    key="settings_take_profit",
                )
                test_folds = st.number_input(
                    "تعداد فولدهای تست",
                    min_value=1,
                    value=int(validation.get("test_folds", 3)),
                    step=1,
                    key="settings_test_folds",
                )
            trials = st.number_input(
                "تعداد Trial در Optimize",
                min_value=1,
                value=int(optimize.get("trials", 100)),
                step=10,
                key="settings_trials",
            )
            st.markdown(f"### {translate_text('هزینه‌ها')}")
            _render_costs(costs)

        with advanced_tab:
            with st.expander(translate_text("اجرا و ریسک پیشرفته"), expanded=False):
                cap_long = st.checkbox(
                    "محدودیت پوزیشن خرید",
                    value=execution.get("max_long_positions") is not None,
                    key="settings_cap_long",
                )
                max_long = None
                if cap_long:
                    max_long = st.number_input(
                        "حداکثر پوزیشن خرید",
                        min_value=1,
                        value=int(execution.get("max_long_positions") or 1),
                        step=1,
                        key="settings_max_long",
                    )
                cap_short = st.checkbox(
                    "محدودیت پوزیشن فروش",
                    value=execution.get("max_short_positions") is not None,
                    key="settings_cap_short",
                )
                max_short = None
                if cap_short:
                    max_short = st.number_input(
                        "حداکثر پوزیشن فروش",
                        min_value=1,
                        value=int(execution.get("max_short_positions") or 1),
                        step=1,
                        key="settings_max_short",
                    )
                rotation = st.checkbox(
                    "فعال‌سازی چرخش",
                    value=bool(execution.get("rotation", False)),
                    key="settings_rotation",
                )
                worst_rank = st.number_input(
                    "بدترین رتبهٔ نگه‌داشته‌شده",
                    min_value=1,
                    value=int(execution.get("worst_rank_held", 1)),
                    step=1,
                    key="settings_worst_rank",
                    disabled=not rotation,
                )
                lev_cols = st.columns(2)
                with lev_cols[0]:
                    leverage = st.number_input(
                        "اهرم",
                        min_value=1.0,
                        value=_number(execution.get("leverage", 1.0), 1.0),
                        step=0.1,
                        key="settings_leverage",
                    )
                with lev_cols[1]:
                    interest_rate = st.number_input(
                        "نرخ بهره",
                        min_value=0.0,
                        value=_number(execution.get("interest_rate", 0.0)),
                        step=0.01,
                        key="settings_interest",
                    )
                margin_cols = st.columns(2)
                with margin_cols[0]:
                    call_level = st.number_input(
                        "سطح Margin Call (%)",
                        min_value=0.0,
                        value=_number(margin_call.get("call_level_pct", 100.0), 100.0),
                        step=1.0,
                        key="settings_call_level",
                    )
                with margin_cols[1]:
                    stop_out_level = st.number_input(
                        "سطح Stop Out (%)",
                        min_value=0.0,
                        value=_number(margin_call.get("stop_out_level_pct", 50.0), 50.0),
                        step=1.0,
                        key="settings_stop_out_level",
                    )
                round_cols = st.columns(2)
                with round_cols[0]:
                    round_fill_price = st.checkbox(
                        "گرد کردن قیمت اجرا به سنت",
                        value=bool(execution.get("round_fill_price", False)),
                        key="settings_round_fill",
                    )
                with round_cols[1]:
                    round_test_result = st.checkbox(
                        "گرد کردن نتیجهٔ تست به سنت",
                        value=bool(execution.get("round_test_result", False)),
                        key="settings_round_test",
                    )
                risk_cols = st.columns(2)
                with risk_cols[0]:
                    trailing = st.number_input(
                        "حد ضرر متحرک (%)",
                        min_value=0.0,
                        value=_number(risk.get("trailing_stop_pct")),
                        step=0.1,
                        key="settings_trailing",
                    )
                with risk_cols[1]:
                    hold_bars = st.number_input(
                        "نگه‌داری (کندل)",
                        min_value=0,
                        value=int(risk.get("hold_bars") or 0),
                        step=1,
                        key="settings_hold_bars",
                    )
                order_cols = st.columns(4)
                with order_cols[0]:
                    entry_order = st.selectbox(
                        "سفارش ورود",
                        ["market", "limit"],
                        index=["market", "limit"].index(str(orders.get("entry_type", "market"))),
                        key="settings_entry_order",
                    )
                with order_cols[1]:
                    exit_order = st.selectbox(
                        "سفارش خروج",
                        ["market", "limit"],
                        index=["market", "limit"].index(str(orders.get("exit_type", "market"))),
                        key="settings_exit_order",
                    )
                with order_cols[2]:
                    limit_offset = st.number_input(
                        "آفست لیمیت (bps)",
                        min_value=0.0,
                        value=_number(orders.get("limit_offset_bps")),
                        step=1.0,
                        key="settings_limit_offset",
                    )
                with order_cols[3]:
                    timeout_bars = st.number_input(
                        "تایم‌اوت (کندل)",
                        min_value=0,
                        value=int(orders.get("timeout_bars") or 0),
                        step=1,
                        key="settings_timeout_bars",
                    )
                st.markdown('<div class="eyebrow">ثبت خروجی‌ها</div>', unsafe_allow_html=True)
                capture_cols = st.columns(4)
                with capture_cols[0]:
                    capture["signals"] = st.checkbox(
                        "سیگنال‌ها",
                        value=bool(capture.get("signals", True)),
                        key="settings_cap_signals",
                    )
                with capture_cols[1]:
                    capture["stops"] = st.checkbox(
                        "حدود ضرر/سود",
                        value=bool(capture.get("stops", True)),
                        key="settings_cap_stops",
                    )
                with capture_cols[2]:
                    capture["portfolio_bars"] = st.checkbox(
                        "کندل‌های پرتفوی",
                        value=bool(capture.get("portfolio_bars", True)),
                        key="settings_cap_portfolio",
                    )
                with capture_cols[3]:
                    capture["position_bars"] = st.checkbox(
                        "کندل‌های پوزیشن",
                        value=bool(capture.get("position_bars", True)),
                        key="settings_cap_positions",
                    )

            with st.expander(translate_text("حجم پیشرفته"), expanded=False):
                qty_cols = st.columns(2)
                with qty_cols[0]:
                    quantity_step = st.number_input(
                        "گام حجم",
                        min_value=0.000001,
                        value=_number(sizing.get("quantity_step", 0.01), 0.01),
                        step=0.01,
                        format="%.6f",
                        key="settings_quantity_step",
                    )
                with qty_cols[1]:
                    quantity_precision = st.number_input(
                        "دقت اعشار حجم",
                        min_value=0,
                        max_value=8,
                        value=int(sizing.get("quantity_precision", 2)),
                        step=1,
                        key="settings_quantity_precision",
                    )

            with st.expander(translate_text("گاردهای اعتبارسنجی"), expanded=False):
                guard_cols = st.columns(3)
                with guard_cols[0]:
                    min_trades = st.number_input(
                        "حداقل معامله در هر فولد",
                        min_value=1,
                        value=int(validation.get("min_trades_per_test_fold", 20)),
                        step=1,
                        key="settings_min_trades",
                    )
                    min_positive = st.number_input(
                        "حداقل فولدهای مثبت",
                        min_value=0,
                        value=int(validation.get("min_positive_test_folds", 2)),
                        step=1,
                        key="settings_min_positive",
                    )
                    min_active = st.number_input(
                        "حداقل روزهای فعال",
                        min_value=0,
                        value=int(validation.get("min_active_days", 10)),
                        step=1,
                        key="settings_min_active",
                    )
                with guard_cols[1]:
                    max_day_share = st.number_input(
                        "حداکثر سهم یک روز",
                        min_value=0.0,
                        max_value=1.0,
                        value=_number(validation.get("max_single_day_share", 0.5), 0.5),
                        step=0.05,
                        key="settings_max_day_share",
                    )
                    max_trade_share = st.number_input(
                        "حداکثر سهم بهترین معامله",
                        min_value=0.0,
                        max_value=1.0,
                        value=_number(validation.get("max_single_trade_profit_share", 0.5), 0.5),
                        step=0.05,
                        key="settings_max_trade_share",
                    )
                    max_gap = st.number_input(
                        "حداکثر شکاف زمانی (ساعت)",
                        min_value=0.0,
                        value=_number(validation.get("max_unexplained_gap_hours", 96)),
                        step=1.0,
                        key="settings_max_gap",
                    )
                with guard_cols[2]:
                    stress = validation.get("cost_stress", {})
                    spread_mult = st.number_input(
                        "ضریب استرس اسپرد",
                        min_value=0.0,
                        value=_number(stress.get("spread_multiplier", 2.0), 2.0),
                        step=0.1,
                        key="settings_stress_spread",
                    )
                    slippage_mult = st.number_input(
                        "ضریب استرس اسلیپیج",
                        min_value=0.0,
                        value=_number(stress.get("slippage_multiplier", 2.0), 2.0),
                        step=0.1,
                        key="settings_stress_slippage",
                    )
                    commission_mult = st.number_input(
                        "ضریب استرس کمیسیون",
                        min_value=0.0,
                        value=_number(stress.get("commission_multiplier", 1.0), 1.0),
                        step=0.1,
                        key="settings_stress_commission",
                    )
                    carry_mult = st.number_input(
                        "ضریب استرس هزینهٔ نگهداری",
                        min_value=0.0,
                        value=_number(stress.get("carry_multiplier", 1.0), 1.0),
                        step=0.1,
                        key="settings_stress_carry",
                    )

                st.markdown("**معیارهای سود و ریسک**")
                return_cols = st.columns(3)
                with return_cols[0]:
                    min_annual_profit_pct = st.number_input(
                        "حداقل سود سالانه (%)",
                        min_value=0.0,
                        value=_number(validation.get("min_annual_profit_pct", 0.1), 0.1) * 100.0,
                        step=1.0,
                        key="settings_min_annual_profit",
                    )
                with return_cols[1]:
                    min_annual_trades = st.number_input(
                        "حداقل معامله در سال",
                        min_value=0.0,
                        value=_number(validation.get("min_annual_trades", 12.0), 12.0),
                        step=1.0,
                        key="settings_min_annual_trades",
                    )
                with return_cols[2]:
                    min_sharpe = st.number_input(
                        "حداقل Sharpe",
                        min_value=0.0,
                        value=_number(validation.get("min_sharpe", 1.0), 1.0),
                        step=0.1,
                        key="settings_min_sharpe",
                    )

                optional_cols = st.columns(2)
                with optional_cols[0]:
                    sortino_enabled = st.checkbox(
                        "فعال‌کردن معیار Sortino",
                        value=bool(validation.get("sortino_enabled", False)),
                        key="settings_sortino_enabled",
                    )
                    min_sortino = st.number_input(
                        "حداقل Sortino",
                        min_value=0.0,
                        value=_number(validation.get("min_sortino", 1.5), 1.5),
                        step=0.1,
                        key="settings_min_sortino",
                        disabled=not sortino_enabled,
                    )
                with optional_cols[1]:
                    calmar_enabled = st.checkbox(
                        "فعال‌کردن معیار Calmar",
                        value=bool(validation.get("calmar_enabled", False)),
                        key="settings_calmar_enabled",
                    )
                    min_calmar = st.number_input(
                        "حداقل Calmar",
                        min_value=0.0,
                        value=_number(validation.get("min_calmar", 1.0), 1.0),
                        step=0.1,
                        key="settings_min_calmar",
                        disabled=not calmar_enabled,
                    )

            with st.expander(translate_text("بهینه‌سازی پیشرفته"), expanded=False):
                opt_cols = st.columns(4)
                with opt_cols[0]:
                    sampler = st.selectbox(
                        "نمونه‌گیر",
                        ["tpe", "grid", "random"],
                        index=["tpe", "grid", "random"].index(str(optimize.get("sampler", "tpe"))),
                        key="settings_sampler",
                    )
                    min_train_trades = st.number_input(
                        "حداقل معاملهٔ آموزش",
                        min_value=0,
                        value=int(optimize.get("min_train_trades", 10)),
                        step=1,
                        key="settings_min_train_trades",
                    )
                with opt_cols[1]:
                    seed = st.number_input(
                        "Seed",
                        min_value=0,
                        value=int(optimize.get("seed", 42)),
                        step=1,
                        key="settings_seed",
                    )
                    opt_windows = st.number_input(
                        "پنجره‌های بهینه‌سازی",
                        min_value=1,
                        value=int(optimize.get("windows", 1)),
                        step=1,
                        key="settings_opt_windows",
                    )
                with opt_cols[2]:
                    score = st.selectbox(
                        "معیار امتیاز",
                        [
                            "return_drawdown",
                            "profit_factor",
                            "sharpe",
                            "sortino",
                            "expectancy",
                            "total_return",
                        ],
                        index=[
                            "return_drawdown",
                            "profit_factor",
                            "sharpe",
                            "sortino",
                            "expectancy",
                            "total_return",
                        ].index(str(optimize.get("score", "return_drawdown"))),
                        key="settings_score",
                    )
                with opt_cols[3]:
                    wf_windows = st.number_input(
                        "پنجره‌های واک‌فوروارد",
                        min_value=1,
                        value=int(walkforward.get("windows", 3)),
                        step=1,
                        key="settings_wf_windows",
                    )
                    wf_train = st.number_input(
                        "نسبت آموزش واک‌فوروارد",
                        min_value=0.01,
                        max_value=0.99,
                        value=_number(walkforward.get("train_fraction", 0.25), 0.25),
                        step=0.05,
                        key="settings_wf_train",
                    )

            with st.expander(translate_text("بازهٔ پارامترهای استراتژی"), expanded=False):
                strategy_text = st.text_area(
                    "JSON استراتژی‌ها",
                    value=json.dumps(strategies, indent=2, ensure_ascii=False),
                    height=320,
                    key="settings_strategies_json",
                    help="ویرایشگر پیشرفته. JSON نامعتبر یا بازهٔ نامعتبر مانع ذخیره می‌شود.",
                )

        submitted = st.form_submit_button("ذخیرهٔ تنظیمات سراسری", width="stretch")

    if not submitted:
        return

    execution.update(
        {
            "position_mode": position_mode,
            "max_long_positions": max_long,
            "max_short_positions": max_short,
            "leverage": float(leverage),
            "interest_rate": float(interest_rate),
            "margin_call": {
                "call_level_pct": float(call_level),
                "stop_out_level_pct": float(stop_out_level),
            },
            "round_fill_price": bool(round_fill_price),
            "round_test_result": bool(round_test_result),
            "rotation": bool(rotation),
            "worst_rank_held": int(worst_rank),
            "risk": {
                "stop_loss_pct": float(stop_loss) if stop_loss else None,
                "take_profit_pct": float(take_profit) if take_profit else None,
                "trailing_stop_pct": float(trailing) if trailing else None,
                "hold_bars": int(hold_bars) if hold_bars else None,
            },
            "orders": {
                "entry_type": entry_order,
                "exit_type": exit_order,
                "limit_offset_bps": float(limit_offset),
                "timeout_bars": int(timeout_bars) if timeout_bars else None,
            },
            "capture": capture,
        }
    )
    sizing.update(
        {
            "initial_cash": float(initial_cash),
            "mode": sizing_mode,
            "target_percent": float(target_percent),
            "value": float(size_value),
            "amount": float(size_amount),
            "quantity_step": float(quantity_step),
            "quantity_precision": int(quantity_precision),
        }
    )
    validation.update(
        {
            "training_fraction": float(training_fraction),
            "test_folds": int(test_folds),
            "min_trades_per_test_fold": int(min_trades),
            "min_positive_test_folds": int(min_positive),
            "min_active_days": int(min_active),
            "max_single_day_share": float(max_day_share),
            "max_single_trade_profit_share": float(max_trade_share),
            "max_unexplained_gap_hours": float(max_gap),
            "max_tolerable_loss_pct": float(max_loss_pct) / 100.0,
            "min_annual_profit_pct": float(min_annual_profit_pct) / 100.0,
            "min_annual_trades": float(min_annual_trades),
            "min_sharpe": float(min_sharpe),
            "sortino_enabled": bool(sortino_enabled),
            "min_sortino": float(min_sortino),
            "calmar_enabled": bool(calmar_enabled),
            "min_calmar": float(min_calmar),
            "cost_stress": {
                "spread_multiplier": float(spread_mult),
                "slippage_multiplier": float(slippage_mult),
                "commission_multiplier": float(commission_mult),
                "carry_multiplier": float(carry_mult),
            },
        }
    )
    optimize.update(
        {
            "sampler": sampler,
            "trials": int(trials),
            "min_train_trades": int(min_train_trades),
            "seed": int(seed),
            "score": score,
            "windows": int(opt_windows),
        }
    )
    walkforward.update({"windows": int(wf_windows), "train_fraction": float(wf_train)})

    try:
        strategy_payload = json.loads(strategy_text)
        if not isinstance(strategy_payload, dict):
            raise SettingsError("JSON استراتژی‌ها باید یک شیء باشد.")
        save_config(settings=settings, costs=costs, strategies=strategy_payload)
    except (json.JSONDecodeError, SettingsError) as exc:
        st.error(f"ذخیره نشد: {exc}")
        return
    st.success(
        "تنظیمات سراسری ذخیره شد. Runهای جدید از آن استفاده می‌کنند؛ Runهای قبلی تغییری نمی‌کنند."
    )
