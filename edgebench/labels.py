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
