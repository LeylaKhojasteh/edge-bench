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
