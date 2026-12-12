"""Explicit cost model shared by execution, stress tests, and reports."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class CostError(RuntimeError):
    """Raised when a cost definition is internally inconsistent."""


COST_FIELDS = {
    "spread": "spread_bps",
    "slippage": "slippage_bps",
    "commission": "commission_bps",
    "carry": "carry_bps_per_day",
}


@dataclass(frozen=True)
class CostModel:
    symbol: str
    currency: str
    spread_bps: float
    slippage_bps: float
    commission_bps: float
    carry_bps_per_day: float
    material: dict[str, bool]
    missing: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any], symbol: str) -> CostModel:
        if symbol not in payload:
            raise CostError(f"No cost definition for {symbol}")
        raw = payload[symbol]
        raw_material = dict(raw.get("material") or {})
        # Fail closed: an omitted key is treated as material, not as a free
        # cost. To opt out, set the flag to false explicitly.
        unknown = set(raw_material).difference(COST_FIELDS)
        if unknown:
            raise CostError(f"{symbol} has unknown material cost keys: {sorted(unknown)}")
        material = {name: bool(raw_material.get(name, True)) for name in COST_FIELDS}

        values: dict[str, float] = {}
        missing: list[str] = []
        for name, field in COST_FIELDS.items():
            value = raw.get(field)
            if value is None:
                if material.get(name, False):
                    missing.append(name)
                values[field] = 0.0
                continue
            number = float(value)
            # Carry is signed: positive is a cost, negative is a credit.
            if number < 0 and name != "carry":
                raise CostError(f"{symbol} cost {field!r} cannot be negative")
            values[field] = number

        return cls(
            symbol=symbol,
            currency=str(raw.get("currency", "")),
            spread_bps=values["spread_bps"],
            slippage_bps=values["slippage_bps"],
            commission_bps=values["commission_bps"],
            carry_bps_per_day=values["carry_bps_per_day"],
            material=material,
            missing=tuple(missing),
        )

    @property
    def complete(self) -> bool:
        return not self.missing

    @property
    def missing_material(self) -> list[str]:
        return list(self.missing)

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
            "missing": list(self.missing),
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
            missing=tuple(self.missing),
        )


def load_cost_model(costs_payload: Mapping[str, Any], symbol: str) -> CostModel:
    return CostModel.from_mapping(costs_payload, symbol)
