from __future__ import annotations

from edgebench.labels import bars_per_year, display_status


def test_status_labels_are_human_readable():
    assert display_status("PAPER-TEST") == "CANDIDATE"
    assert display_status("REJECT") == "REJECTED"
    assert display_status("INCONCLUSIVE") == "NEEDS MORE DATA"
    assert display_status("UNSCORED") == "NO VERDICT"


def test_crypto_calendar_includes_tagged_perpetual_symbols():
    assert bars_per_year("1h", ["BTCUSDT_PERP"]) == 365 * 24
    assert bars_per_year("1d", ["BTCUSDT_PERP"]) == 365
    assert bars_per_year("1d", ["XAUUSD"]) == 252
