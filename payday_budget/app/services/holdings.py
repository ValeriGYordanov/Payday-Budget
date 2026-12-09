"""Investing and Saving (v1.5 §4, SV1-SV4): a name and an amount, edited by hand.

An entry is never a transaction and never touches budgets, balance, carry-over or the
forecast (D3). Totals are summed on request.
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import InvalidInput, NotFound, RuleViolation
from app.models import INVESTING, NAME_MAX, SAVING, Holding, iso_utc

KINDS = (SAVING, INVESTING)
_FIELDS = ("kind", "name", "amount_minor", "note")


def get(session: Session, holding_id: int) -> Holding:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise NotFound("Entry")
    return holding


def listing(session: Session) -> list[Holding]:
    return list(
        session.scalars(select(Holding).order_by(Holding.kind.desc(), Holding.name, Holding.id))
    )


def _apply(holding: Holding, values: dict[str, Any]) -> None:
    """SV1: a kind, a name and a whole, non-negative amount in minor units."""
    kind = values.get("kind")
    if kind not in KINDS:
        raise RuleViolation("SV1", "kind must be saving or investing", field="kind")
    name = (values.get("name") or "").strip()
    if not name:
        raise RuleViolation("SV1", "name is required", field="name")
    if len(name) > NAME_MAX:
        raise InvalidInput(f"name must be at most {NAME_MAX} characters", field="name")
    amount = values.get("amount_minor")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
        raise RuleViolation("SV1", "amount must be a whole number, 0 or more", field="amount_minor")
    note = values.get("note")
    holding.kind = kind
    holding.name = name
    holding.amount_minor = amount
    holding.note = note.strip() or None if note is not None else None


def create(session: Session, *, values: dict[str, Any]) -> Holding:
    holding = Holding()
    _apply(holding, {k: values.get(k) for k in _FIELDS})
    session.add(holding)
    session.flush()
    return holding


def update(session: Session, holding: Holding, *, fields: dict[str, Any]) -> Holding:
    """SV2: changing an amount only overwrites it."""
    values = {k: getattr(holding, k) for k in _FIELDS}
    values.update({k: v for k, v in fields.items() if k in _FIELDS})
    _apply(holding, values)
    session.flush()
    return holding


def remove(session: Session, holding: Holding) -> None:
    session.delete(holding)
    session.flush()


def totals(session: Session) -> dict[str, int]:
    """SV3: saving, investing and overall."""
    sums = dict(
        session.execute(
            select(Holding.kind, func.sum(Holding.amount_minor)).group_by(Holding.kind)
        ).all()
    )
    saving, investing = int(sums.get(SAVING, 0)), int(sums.get(INVESTING, 0))
    return {"saving_minor": saving, "investing_minor": investing, "total_minor": saving + investing}


def serialize(holding: Holding) -> dict[str, Any]:
    return {
        "id": holding.id,
        "kind": holding.kind,
        "name": holding.name,
        "amount_minor": holding.amount_minor,
        "note": holding.note,
        "updated_at": iso_utc(holding.updated_at),
    }
