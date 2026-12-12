"""Business hours used by SLA calendars. Stored in the settings table, cached here.

The app runs as one process, so a module-level cache is enough: it is loaded at start,
after a data reset, and whenever a manager saves new hours.
"""

from __future__ import annotations

from datetime import time

from sqlalchemy.orm import Session

from crm.models import Setting
from crm.sla import ALWAYS, Calendar

KEY = "business_hours"
DEFAULT = {"opens": "08:00", "closes": "16:00"}

_current = Calendar("business", time(8, 0), time(16, 0))


def _parse(value: dict[str, str]) -> Calendar:
    return Calendar(
        "business", time.fromisoformat(value["opens"]), time.fromisoformat(value["closes"])
    )


def reset_default() -> None:
    global _current
    _current = _parse(DEFAULT)


def load(s: Session) -> None:
    global _current
    row = s.get(Setting, KEY)
    _current = _parse(row.value if row else DEFAULT)


def save(s: Session, opens: str, closes: str) -> Calendar:
    global _current
    cal = _parse({"opens": opens, "closes": closes})
    if cal.closes <= cal.opens:
        raise ValueError("Zatváracia hodina musí byť po otváracej")
    row = s.get(Setting, KEY)
    value = {"opens": cal.opens.strftime("%H:%M"), "closes": cal.closes.strftime("%H:%M")}
    if row:
        row.value = value
    else:
        s.add(Setting(key=KEY, value=value))
    _current = cal
    return cal


def business() -> Calendar:
    return _current


def calendar(name: str) -> Calendar:
    return _current if name == "business" else ALWAYS


def as_dict() -> dict[str, str]:
    return {"opens": _current.opens.strftime("%H:%M"), "closes": _current.closes.strftime("%H:%M")}
