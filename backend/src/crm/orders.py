"""Placing an order, shared by the voice line (P11) and the customer portal (P12)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from crm import seeddata as D
from crm.api.core import audit
from crm.models import Order

CATALOG = {name: price for name, price in D.ORDER_ITEMS}
MAX_QTY = 50


def catalog() -> list[dict[str, Any]]:
    return [{"name": n, "price": p} for n, p in D.ORDER_ITEMS]


def place_order(
    s: Session, company_id: int, items: list[dict[str, Any]], now: datetime, source: str
) -> Order:
    """Prices always come from the price list, never from the caller or the model."""
    clean = [
        {"name": i["name"], "qty": int(i["qty"]), "price": CATALOG[i["name"]]}
        for i in items
        if i.get("name") in CATALOG and 0 < int(i.get("qty", 0)) <= MAX_QTY
    ]
    if not clean or len(clean) != len(items):
        raise ValueError("Položka nie je v cenníku alebo má zlý počet kusov.")
    last = s.scalar(select(func.max(Order.number))) or "OBJ-2600000"
    o = Order(
        company_id=company_id,
        number=f"OBJ-{int(last.split('-')[1]) + 1}",
        summary=", ".join(f"{i['qty']}× {i['name']}" for i in clean)[:160],
        total=round(sum(i["qty"] * i["price"] for i in clean), 2),
        status="new",
        created_at=now,
    )
    s.add(o)
    s.flush()
    audit(s, None, "order.created", "order", o.id, f"Objednávka {o.number} ({source})")
    return o
