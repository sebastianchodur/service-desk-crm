"""One place for "now", so tests can freeze time."""

from __future__ import annotations

from datetime import datetime

_frozen: datetime | None = None


def now() -> datetime:
    """Local wall-clock time without tzinfo, rounded to the second."""
    if _frozen is not None:
        return _frozen
    return datetime.now().replace(microsecond=0)


def freeze(at: datetime | None) -> None:
    global _frozen
    _frozen = at
