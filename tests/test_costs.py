from __future__ import annotations

import pytest

from edgebench.config import load_costs
from edgebench.costs import CostModel


def test_btc_cost_model_units():
    model = CostModel.from_mapping(load_costs(), "BTCUSDT")
    assert model.complete
    assert model.fee_percent == pytest.approx(0.04)
    assert model.price_impact_bps_per_side == pytest.approx(2.0)
    assert model.commission_fraction == pytest.approx(0.0004)


def test_stress_multiplies_only_selected_inputs():
    model = CostModel.from_mapping(load_costs(), "XAUUSD")
    stressed = model.stressed(spread_multiplier=2.0, slippage_multiplier=2.0)
    assert stressed.spread_bps == pytest.approx(model.spread_bps * 2)
    assert stressed.slippage_bps == pytest.approx(model.slippage_bps * 2)
    assert stressed.commission_bps == pytest.approx(model.commission_bps)
    assert stressed.carry_bps_per_day == pytest.approx(model.carry_bps_per_day)
