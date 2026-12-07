"""Balance carry-over (v1.4 CO1-CO4). Calculated from the transactions; nothing is stored.

A period's carry is the previous period's balance including its own carry, which is the same
as income - expenses of everything from the carry start date up to the period's start.
"""

import datetime as dt

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import INCOME, Transaction
from app.services import settings


def carried(session: Session, starts: list[dt.date]) -> dict[dt.date, int]:
    """The amount carried into each period, keyed by its start date (minor units)."""
    result = dict.fromkeys(starts, 0)
    current = settings.get(session)
    # CO3: only periods starting after the carry start date; CO8: none when off.
    wanted = [s for s in starts if current.carry_from is None or s > current.carry_from]
    if not current.carry_over or not wanted:
        return result
    signed = case(
        (Transaction.kind == INCOME, Transaction.amount_minor), else_=-Transaction.amount_minor
    )
    query = select(Transaction.date, func.sum(signed)).where(Transaction.date < max(wanted))
    if current.carry_from is not None:
        query = query.where(Transaction.date >= current.carry_from)
    per_day = session.execute(query.group_by(Transaction.date).order_by(Transaction.date)).all()
    for start in wanted:
        result[start] = sum(int(total) for day, total in per_day if day < start)
    return result
