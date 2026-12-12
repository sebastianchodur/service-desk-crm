"""SLA targets, timers and pausing.

Targets come from the rule for the company tier and ticket priority. Each rule counts
time on one of two calendars: around the clock (24x7) or business hours (working days
between the opening and closing time, Slovak days of rest excluded). While a ticket
waits for the customer (pending) the resolution timer is paused; on resume the deadline
moves by the paused time, measured on the same calendar.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any

PAUSED_STATUSES = {"pending"}
DONE_STATUSES = {"resolved", "closed"}
AT_RISK_SHARE = 0.25  # the last quarter of the window counts as "at risk"


@dataclass(frozen=True)
class Target:
    first_response_min: int
    resolution_min: int


# ---- Slovak days of rest -----------------------------------------------------------------
# Zákon 241/1993 Z. z., § 2 (version effective 29. 10. 2026). 1 Sep, 28 Oct and 17 Nov are
# state holidays but not days of rest (§ 2 ods. 3). § 4b: in 2026 only, 8 May and 15 Sep
# are not days of rest either.
FIXED_DAYS_OF_REST: dict[tuple[int, int], str] = {
    (1, 1): "Deň vzniku Slovenskej republiky",
    (1, 6): "Zjavenie Pána",
    (5, 1): "Sviatok práce",
    (5, 8): "Deň víťazstva nad fašizmom",
    (7, 5): "Sviatok svätého Cyrila a Metoda",
    (8, 29): "Výročie SNP",
    (9, 15): "Sedembolestná Panna Mária",
    (11, 1): "Sviatok Všetkých svätých",
    (12, 24): "Štedrý deň",
    (12, 25): "Prvý sviatok vianočný",
    (12, 26): "Druhý sviatok vianočný",
}
NOT_DAYS_OF_REST_IN_YEAR: dict[int, set[tuple[int, int]]] = {2026: {(5, 8), (9, 15)}}


def easter_sunday(year: int) -> date:
    """Gregorian Easter (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    day = (h + m - 7 * n + 114) % 31 + 1
    return date(year, month, day)


@lru_cache(maxsize=64)
def days_of_rest(year: int) -> dict[date, str]:
    skip = NOT_DAYS_OF_REST_IN_YEAR.get(year, set())
    out = {
        date(year, m, d): name for (m, d), name in FIXED_DAYS_OF_REST.items() if (m, d) not in skip
    }
    easter = easter_sunday(year)
    out[easter - timedelta(days=2)] = "Veľký piatok"
    out[easter + timedelta(days=1)] = "Veľkonočný pondelok"
    return dict(sorted(out.items()))


# ---- calendars -----------------------------------------------------------------------------
@dataclass(frozen=True)
class Calendar:
    """Either around the clock or business hours on Slovak working days."""

    name: str = "24x7"  # "24x7" | "business"
    opens: time = time(8, 0)
    closes: time = time(16, 0)

    @property
    def always(self) -> bool:
        return self.name != "business"

    def is_workday(self, d: date) -> bool:
        return self.always or (d.weekday() < 5 and d not in days_of_rest(d.year))

    def _day_window(self, d: date) -> tuple[datetime, datetime]:
        return datetime.combine(d, self.opens), datetime.combine(d, self.closes)

    def add(self, start: datetime, minutes: float) -> datetime:
        """The moment `minutes` of counted time after `start`."""
        if self.always:
            return start + timedelta(minutes=minutes)
        left = timedelta(minutes=minutes)
        t = start
        for _ in range(3660):  # ten years of days is far more than any SLA target
            d = t.date()
            if self.is_workday(d):
                o, c = self._day_window(d)
                t = max(t, o)
                if t < c:
                    if t + left <= c:
                        return t + left
                    left -= c - t
            t = datetime.combine(d + timedelta(days=1), time(0, 0))
        raise ValueError("SLA target is too long for the business calendar")

    def minutes_between(self, a: datetime, b: datetime) -> float:
        """Counted minutes from a to b, negative when b is before a."""
        if b < a:
            return -self.minutes_between(b, a)
        if self.always:
            return (b - a).total_seconds() / 60
        total = 0.0
        d = a.date()
        while d <= b.date():
            if self.is_workday(d):
                o, c = self._day_window(d)
                lo, hi = max(a, o), min(b, c)
                if hi > lo:
                    total += (hi - lo).total_seconds() / 60
            d += timedelta(days=1)
        return total

    def is_open(self, t: datetime) -> bool:
        if self.always:
            return True
        o, c = self._day_window(t.date())
        return self.is_workday(t.date()) and o <= t < c


ALWAYS = Calendar("24x7")


def deadlines(
    created: datetime, target: Target, cal: Calendar = ALWAYS
) -> tuple[datetime, datetime]:
    return cal.add(created, target.first_response_min), cal.add(created, target.resolution_min)


def _clock(
    due: datetime, start: datetime, done_at: datetime | None, now: datetime, cal: Calendar
) -> dict[str, Any]:
    window = max(cal.minutes_between(start, due), 1.0)
    if done_at is not None:
        state = "met" if done_at <= due else "breached"
        return {"due": due.isoformat(), "state": state, "remaining_min": None}
    if now > due:
        state, remaining = "breached", -(now - due).total_seconds() / 60
    else:
        remaining = cal.minutes_between(now, due)
        state = "at_risk" if remaining < window * AT_RISK_SHARE else "ok"
    return {"due": due.isoformat(), "state": state, "remaining_min": round(remaining)}


def status(
    *,
    created: datetime,
    first_due: datetime,
    resolution_due: datetime,
    first_responded_at: datetime | None,
    resolved_at: datetime | None,
    paused_at: datetime | None,
    now: datetime,
    cal: Calendar = ALWAYS,
) -> dict[str, Any]:
    """Both timers plus one overall state used for filters and colours.

    `remaining_min` counts minutes on the ticket's calendar, so on a business-hours
    ticket it does not shrink overnight or over a weekend.
    """
    first = _clock(first_due, created, first_responded_at, now, cal)
    # A paused ticket is measured at the moment it was paused.
    res_now = paused_at or now
    resolution = _clock(resolution_due, created, resolved_at, res_now, cal)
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
    return {
        "first_response": first,
        "resolution": resolution,
        "overall": overall,
        "calendar": cal.name,
        "clock_running": cal.is_open(now),
    }


def on_status_change(
    old: str,
    new: str,
    *,
    paused_at: datetime | None,
    resolution_due: datetime,
    now: datetime,
    cal: Calendar = ALWAYS,
) -> tuple[datetime | None, datetime]:
    """Return the new (paused_at, resolution_due) after a status change."""
    if new in PAUSED_STATUSES and paused_at is None:
        return now, resolution_due
    if new not in PAUSED_STATUSES and paused_at is not None:
        waited = cal.minutes_between(paused_at, now)
        return None, cal.add(resolution_due, waited) if waited > 0 else resolution_due
    return paused_at, resolution_due
