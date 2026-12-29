"""Display labels kept separate from persisted status values."""

from __future__ import annotations

STATUS_LABELS = {
    "PAPER-TEST": "CANDIDATE",
    "REJECT": "REJECTED",
    "INCONCLUSIVE": "NEEDS MORE DATA",
    "UNSCORED": "NO VERDICT",
}


def display_status(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def format_param(value: object) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.6g}"
    return str(value)


BARS_PER_YEAR = {
    "1m": 252 * 1440,
    "5m": 252 * 288,
    "15m": 252 * 96,
    "30m": 252 * 48,
    "1h": 252 * 24,
    "4h": 252 * 6,
    "1d": 252,
    "1w": 52,
    "1M": 12,
}


BARS_PER_YEAR_CRYPTO = {
    "1m": 365 * 1440,
    "5m": 365 * 288,
    "15m": 365 * 96,
    "30m": 365 * 48,
    "1h": 365 * 24,
    "4h": 365 * 6,
    "1d": 365,
    "1w": 52,
    "1M": 12,
}


def _is_crypto_symbol(name: str) -> bool:
    upper = name.upper()
    if upper.endswith("_PERP"):
        upper = upper[: -len("_PERP")]
    return upper.endswith(("USDT", "USDC", "BUSD"))


def bars_per_year(timeframe: str | None, symbols: list[str] | tuple[str, ...] | None = None) -> int:
    names = [str(symbol) for symbol in (symbols or [])]
    is_crypto = bool(names) and all(_is_crypto_symbol(name) for name in names)
    table = BARS_PER_YEAR_CRYPTO if is_crypto else BARS_PER_YEAR
    return int(table.get(timeframe or "1d", 252))
