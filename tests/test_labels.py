from __future__ import annotations

from edgebench.labels import display_status


def test_status_labels_are_human_readable():
    assert display_status("PAPER-TEST") == "CANDIDATE"
    assert display_status("REJECT") == "REJECTED"
    assert display_status("INCONCLUSIVE") == "NEEDS MORE DATA"
    assert display_status("UNSCORED") == "NO VERDICT"
