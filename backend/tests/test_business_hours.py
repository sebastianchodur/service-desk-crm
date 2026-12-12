"""Business-hours SLA calendar and Slovak days of rest (zákon 241/1993 Z. z.)."""

from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import text

from crm import sla
from crm.db import Database

BIZ = sla.Calendar("business", time(8, 0), time(16, 0))


def test_easter_dates() -> None:
    assert sla.easter_sunday(2026) == date(2026, 4, 5)
    assert sla.easter_sunday(2027) == date(2027, 3, 28)


def test_days_of_rest_2026_follow_paragraph_4b() -> None:
    days = sla.days_of_rest(2026)
    assert date(2026, 4, 3) in days  # Good Friday
    assert date(2026, 4, 6) in days  # Easter Monday
    assert date(2026, 5, 8) not in days  # § 4b, 2026 only
    assert date(2026, 9, 15) not in days  # § 4b, 2026 only
    assert date(2026, 9, 1) not in days  # § 2 ods. 3, never a day of rest
    assert date(2026, 11, 17) not in days
    assert date(2026, 12, 24) in days


def test_days_of_rest_2027_have_may_8_and_sept_15_again() -> None:
    days = sla.days_of_rest(2027)
    assert date(2027, 5, 8) in days
    assert date(2027, 9, 15) in days
    assert date(2027, 3, 26) in days and date(2027, 3, 29) in days


def test_add_within_one_day() -> None:
    assert BIZ.add(datetime(2026, 12, 14, 9, 0), 60) == datetime(2026, 12, 14, 10, 0)


def test_add_starting_at_night_counts_from_opening() -> None:
    assert BIZ.add(datetime(2026, 12, 14, 22, 0), 30) == datetime(2026, 12, 15, 8, 30)


def test_add_over_weekend() -> None:
    # Friday 15:00 plus 2 hours: 1 hour on Friday, 1 hour on Monday.
    assert BIZ.add(datetime(2026, 12, 11, 15, 0), 120) == datetime(2026, 12, 14, 9, 0)


def test_add_skips_christmas() -> None:
    # Wednesday 23 Dec 15:00 plus 2 hours: 24 to 27 Dec are closed (holidays and weekend).
    assert BIZ.add(datetime(2026, 12, 23, 15, 0), 120) == datetime(2026, 12, 28, 9, 0)


def test_minutes_between_and_round_trip() -> None:
    start = datetime(2026, 12, 11, 15, 0)
    end = BIZ.add(start, 600)
    assert BIZ.minutes_between(start, end) == 600
    assert BIZ.minutes_between(end, start) == -600


def test_24x7_calendar_is_plain_time() -> None:
    assert sla.ALWAYS.add(datetime(2026, 12, 11, 23, 0), 120) == datetime(2026, 12, 12, 1, 0)


def test_remaining_time_does_not_shrink_overnight() -> None:
    created = datetime(2026, 12, 14, 14, 0)
    first_due, res_due = sla.deadlines(created, sla.Target(240, 960), BIZ)
    evening = sla.status(
        created=created,
        first_due=first_due,
        resolution_due=res_due,
        first_responded_at=None,
        resolved_at=None,
        paused_at=None,
        now=datetime(2026, 12, 14, 17, 0),
        cal=BIZ,
    )
    night = sla.status(
        created=created,
        first_due=first_due,
        resolution_due=res_due,
        first_responded_at=None,
        resolved_at=None,
        paused_at=None,
        now=datetime(2026, 12, 15, 3, 0),
        cal=BIZ,
    )
    assert (
        evening["first_response"]["remaining_min"]
        == night["first_response"]["remaining_min"]
        == 120
    )
    assert night["clock_running"] is False


def test_pause_over_night_moves_deadline_by_business_time_only() -> None:
    due = datetime(2026, 12, 16, 12, 0)
    paused_at, new_due = sla.on_status_change(
        "pending",
        "open",
        paused_at=datetime(2026, 12, 14, 15, 0),
        resolution_due=due,
        now=datetime(2026, 12, 15, 9, 0),
        cal=BIZ,
    )
    # Waited 1 h on Monday and 1 h on Tuesday morning: 2 business hours.
    assert paused_at is None
    assert new_due == datetime(2026, 12, 16, 14, 0)


def test_old_database_is_detected(tmp_path) -> None:  # type: ignore[no-untyped-def]
    db = Database(f"sqlite:///{tmp_path / 'old.sqlite'}")
    assert db.schema_outdated() is False  # empty file
    db.create_all()
    assert db.schema_outdated() is False
    with db.engine.begin() as conn:
        conn.execute(text("ALTER TABLE tickets DROP COLUMN sla_calendar"))
    assert db.schema_outdated() is True
