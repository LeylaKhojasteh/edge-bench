from __future__ import annotations

import pytest

from edgebench.config import load_costs
from edgebench.costs import CostModel


def test_btc_cost_model_units():
    model = CostModel.from_mapping(load_costs(), "BTCUSDT")
    assert model.complete
    assert model.fee_percent == pytest.approx(0.1)
    assert model.price_impact_bps_per_side == pytest.approx(0.3)
    assert model.commission_fraction == pytest.approx(0.001)


def test_perp_commission_matches_taker_rate():
    costs = load_costs()
    perp = {key: value for key, value in costs.items() if key.endswith("_PERP")}
    assert len(perp) == 8
    assert all(value["commission_bps"] == pytest.approx(5.0) for value in perp.values())
    assert CostModel.from_mapping(costs, "BTCUSDT_PERP").commission_bps == pytest.approx(5.0)


def test_spot_crypto_commission_matches_vip0_fee():
    costs = load_costs()
    spot_crypto = {
        key: value
        for key, value in costs.items()
        if key.endswith("USDT") and not key.endswith("_PERP")
    }
    assert len(spot_crypto) == 8
    assert all(value["commission_bps"] == pytest.approx(10.0) for value in spot_crypto.values())
    assert CostModel.from_mapping(costs, "BTCUSDT").commission_bps == pytest.approx(10.0)
    assert CostModel.from_mapping(costs, "XAUUSD").commission_bps == pytest.approx(0.1)


def test_stress_multiplies_only_selected_inputs():
    model = CostModel.from_mapping(load_costs(), "XAUUSD")
    stressed = model.stressed(spread_multiplier=2.0, slippage_multiplier=2.0)
    assert stressed.spread_bps == pytest.approx(model.spread_bps * 2)
    assert stressed.slippage_bps == pytest.approx(model.slippage_bps * 2)
    assert stressed.commission_bps == pytest.approx(model.commission_bps)
    assert stressed.carry_bps_per_day == pytest.approx(model.carry_bps_per_day)


def test_missing_material_cost_is_incomplete():
    model = CostModel.from_mapping(
        {"X": {"currency": "USD", "spread_bps": 1.0}},
        "X",
    )
    assert not model.complete
    assert set(model.missing_material) == {"slippage", "commission", "carry"}


def test_negative_carry_is_a_credit():
    model = CostModel.from_mapping(
        {
            "X": {
                "currency": "USD",
                "spread_bps": 0.0,
                "slippage_bps": 0.0,
                "commission_bps": 0.0,
                "carry_bps_per_day": -2.0,
                "material": {
                    "spread": True,
                    "slippage": True,
                    "commission": True,
                    "carry": True,
                },
            }
        },
        "X",
    )
    assert model.complete
    assert model.carry_bps_per_day == pytest.approx(-2.0)
    assert model.carry_fraction_per_day == pytest.approx(-0.0002)
