"""PyBroker-style order sizing, kept separate from risk and exit logic."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, Decimal
from typing import Any

import numpy as np
from pybroker import ExecContext

SIZE_MODES = {
    "target_percent": "Target % of deployable capital",
    "value": "Fixed quote value",
    "amount": "Fixed quantity",
    "lots": "Fixed lots",
}


@dataclass(frozen=True)
class SizingConfig:
    mode: str = "value"
    target_percent: float = 0.1
    value: float = 10_000.0
    amount: float = 0.01
    contract_sizes: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_settings(
        cls,
        settings: dict[str, Any],
        *,
        notional: float | None = None,
        instruments: dict[str, Any] | None = None,
    ) -> SizingConfig:
        raw = settings.get("sizing", {})
        if notional is not None:
            return cls(mode="value", value=float(notional))
        contracts = {
            symbol: float(spec.get("contract_size", 1.0))
            for symbol, spec in (instruments or {}).items()
        }
        return cls(
            mode=str(raw.get("mode", "value")),
            target_percent=float(raw.get("target_percent", 0.1)),
            value=float(raw.get("value", raw.get("notional", 10_000.0))),
            amount=float(raw.get("amount", 0.01)),
            contract_sizes=contracts,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "target_percent": self.target_percent,
            "value": self.value,
            "amount": self.amount,
        }

    def shares(
        self,
        ctx: ExecContext,
        *,
        step: float,
        precision: int,
    ) -> float:
        price = Decimal(str(float(np.asarray(ctx.close).reshape(-1)[-1])))
        if not price.is_finite() or price <= 0:
            return 0.0
        if self.mode == "target_percent":
            raw = ctx.calc_target_shares(self.target_percent, price)
        elif self.mode == "value":
            raw = ctx.calc_target_shares(
                1.0,
                price,
                cash=Decimal(str(self.value)),
            )
        elif self.mode == "amount":
            raw = Decimal(str(self.amount))
        elif self.mode == "lots":
            contract_size = Decimal(
                str(self.contract_sizes.get(str(getattr(ctx, "symbol", "")), 1.0))
            )
            raw = Decimal(str(self.amount)) * contract_size
        else:
            raise ValueError(f"Unsupported sizing mode: {self.mode!r}")
        shares = Decimal(str(raw))
        step_decimal = Decimal(str(step))
        shares = (shares / step_decimal).to_integral_value(rounding=ROUND_FLOOR) * step_decimal
        return max(round(float(shares), precision), 0.0)
