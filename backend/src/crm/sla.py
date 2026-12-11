"""SLA targets, timers and pausing.

Targets come from the rule for the company tier and ticket priority. Time is counted
in calendar minutes (24/7). While a ticket waits for the customer (pending) the
resolution timer is paused; on resume the deadline moves by the paused time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

PAUSED_STATUSES = {"pending"}
DONE_STATUSES = {"resolved", "closed"}
AT_RISK_SHARE = 0.25  # the last quarter of the window counts as "at risk"


@dataclass(frozen=True)
class Target:
    first_response_min: int
    resolution_min: int


def deadlines(created: datetime, target: Target) -> tuple[datetime, datetime]:
    return (
        created + timedelta(minutes=target.first_response_min),
        created + timedelta(minutes=target.resolution_min),
    )


def _clock(
    due: datetime, start: datetime, done_at: datetime | None, now: datetime
) -> dict[str, Any]:
    window = max((due - start).total_seconds(), 60.0)
    if done_at is not None:
        state = "met" if done_at <= due else "breached"
        return {"due": due.isoformat(), "state": state, "remaining_min": None}
    remaining = (due - now).total_seconds()
    if remaining < 0:
        state = "breached"
    elif remaining < window * AT_RISK_SHARE:
        state = "at_risk"
    else:
        state = "ok"
    return {"due": due.isoformat(), "state": state, "remaining_min": round(remaining / 60)}


def status(
    *,
    created: datetime,
    first_due: datetime,
    resolution_due: datetime,
    first_responded_at: datetime | None,
    resolved_at: datetime | None,
    paused_at: datetime | None,
    now: datetime,
) -> dict[str, Any]:
    """Both timers plus one overall state used for filters and colours."""
    first = _clock(first_due, created, first_responded_at, now)
    # A paused ticket is measured at the moment it was paused.
    res_now = paused_at or now
    resolution = _clock(resolution_due, created, resolved_at, res_now)
    if paused_at is not None and resolved_at is None:
        resolution["state"] = "paused" if resolution["state"] != "breached" else "breached"
    states = {first["state"], resolution["state"]}
    if "breached" in states:
        overall = "breached"
    elif "at_risk" in states:
        overall = "at_risk"
    elif resolved_at is not None:
        overall = "met"
    elif "paused" in states:
        overall = "paused"
    else:
        overall = "ok"
    return {"first_response": first, "resolution": resolution, "overall": overall}


def on_status_change(
    old: str,
    new: str,
    *,
    paused_at: datetime | None,
    resolution_due: datetime,
    now: datetime,
) -> tuple[datetime | None, datetime]:
    """Return the new (paused_at, resolution_due) after a status change."""
    if new in PAUSED_STATUSES and paused_at is None:
        return now, resolution_due
    if new not in PAUSED_STATUSES and paused_at is not None:
        return None, resolution_due + (now - paused_at)
    return paused_at, resolution_due
