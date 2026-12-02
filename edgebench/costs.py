"""Explicit cost model shared by execution, stress tests, and reports."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class CostError(RuntimeError):
    """Raised when a cost definition is internally inconsistent."""


@dataclass(frozen=True)
class CostModel:
    symbol: str
    currency: str
    spread_bps: float
    slippage_bps: float
    commission_bps: float
    carry_bps_per_day: float
    material: dict[str, bool]

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any], symbol: str) -> CostModel:
        if symbol not in payload:
            raise CostError(f"No cost definition for {symbol}")
        raw = payload[symbol]
        material = dict(raw.get("material", {}))
        values = {
            "spread_bps": raw.get("spread_bps"),
            "slippage_bps": raw.get("slippage_bps"),
            "commission_bps": raw.get("commission_bps"),
            "carry_bps_per_day": raw.get("carry_bps_per_day"),
        }
        for name, value in values.items():
            if value is None:
                if material.get(name.replace("_bps_per_day", "").replace("_bps", ""), False):
                    raise CostError(f"{symbol} is missing material cost input {name!r}")
                continue
            if float(value) < 0:
                raise CostError(f"{symbol} cost {name!r} cannot be negative")
        return cls(
            symbol=symbol,
            currency=str(raw.get("currency", "")),
            spread_bps=float(values["spread_bps"] or 0.0),
            slippage_bps=float(values["slippage_bps"] or 0.0),
            commission_bps=float(values["commission_bps"] or 0.0),
            carry_bps_per_day=float(values["carry_bps_per_day"] or 0.0),
            material=material,
        )

    @property
    def complete(self) -> bool:
        required = {
            "spread": self.spread_bps,
            "slippage": self.slippage_bps,
            "commission": self.commission_bps,
            "carry": self.carry_bps_per_day,
        }
        return all(
            required[name] is not None for name, is_material in self.material.items() if is_material
        )

    @property
    def missing_material(self) -> list[str]:
        required = {
            "spread": self.spread_bps,
            "slippage": self.slippage_bps,
            "commission": self.commission_bps,
            "carry": self.carry_bps_per_day,
        }
        return [
            name
            for name, is_material in self.material.items()
            if is_material and name not in required
        ]

    @property
    def fee_percent(self) -> float:
        """PyBroker's ORDER_PERCENT unit is percent, not a fraction."""
        return self.commission_bps / 100.0

    @property
    def price_impact_bps_per_side(self) -> float:
        return self.spread_bps / 2.0 + self.slippage_bps

    @property
    def carry_fraction_per_day(self) -> float:
        return self.carry_bps_per_day / 10_000.0

    @property
    def commission_fraction(self) -> float:
        return self.commission_bps / 10_000.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "currency": self.currency,
            "spread_bps": self.spread_bps,
            "slippage_bps": self.slippage_bps,
            "commission_bps": self.commission_bps,
            "carry_bps_per_day": self.carry_bps_per_day,
            "material": dict(self.material),
            "complete": self.complete,
            "price_impact_bps_per_side": self.price_impact_bps_per_side,
        }

    def stressed(
        self,
        *,
        spread_multiplier: float = 2.0,
        slippage_multiplier: float = 2.0,
        commission_multiplier: float = 1.0,
        carry_multiplier: float = 1.0,
    ) -> CostModel:
        return CostModel(
            symbol=self.symbol,
            currency=self.currency,
            spread_bps=self.spread_bps * spread_multiplier,
            slippage_bps=self.slippage_bps * slippage_multiplier,
            commission_bps=self.commission_bps * commission_multiplier,
            carry_bps_per_day=self.carry_bps_per_day * carry_multiplier,
            material=dict(self.material),
        )


def load_cost_model(costs_payload: Mapping[str, Any], symbol: str) -> CostModel:
    return CostModel.from_mapping(costs_payload, symbol)
