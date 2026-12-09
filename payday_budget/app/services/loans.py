"""Loans (v1.5 §3, LN1-LN11): money you took or gave, repaid monthly or in one go.

A taken loan's payment is recorded as an expense in the loan's budget (D1); a given loan's
repayment only reduces what is owed (D2). The loan amount itself is never a transaction.
"""

import datetime as dt
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app import recurrence
from app.errors import InvalidInput, NotFound, RuleViolation
from app.models import (
    EXPENSE,
    GIVEN,
    LOAN_DIRECTIONS,
    MONTHLY,
    NAME_MAX,
    ONE_TIME,
    OPEN,
    PAID,
    RECEIVED,
    SKIPPED,
    TAKEN,
    Budget,
    Category,
    Loan,
    LoanPayment,
    iso_utc,
    utcnow,
)
from app.services import periods, transactions
from app.users import Actor

_FIELDS = (
    "direction",
    "name",
    "amount_minor",
    "repaid_minor",
    "start_date",
    "repayment",
    "payment_minor",
    "end_date",
    "due_date",
    "category_id",
    "budget_id",
    "note",
    "active",
)
_RECORD_FIELDS = ("amount_minor", "date", "category_id", "budget_id", "description", "tags")
_GIVEN_RECORD_FIELDS = ("amount_minor", "date")
CLOSED = (PAID, RECEIVED)


def _fail(code: str, message: str, field: str | None = None) -> RuleViolation:
    return RuleViolation(code, message, field=field)


def get(session: Session, loan_id: int) -> Loan:
    loan = session.get(Loan, loan_id)
    if loan is None:
        raise NotFound("Loan")
    return loan


def get_payment(session: Session, payment_id: int) -> LoanPayment:
    payment = session.get(LoanPayment, payment_id)
    if payment is None:
        raise NotFound("Loan payment")
    return payment


def listing(session: Session) -> list[Loan]:
    return list(
        session.scalars(
            select(Loan).order_by(Loan.direction, Loan.active.desc(), Loan.name, Loan.id)
        )
    )


# --- schedule (LN2) -----------------------------------------------------------


def due_dates(loan: Loan, first: dt.date, last: dt.date) -> list[dt.date]:
    """LN2: the due dates within [first, last]. Monthly: the start day of each month from one
    month after the start (P1) to the end date, clamped to a month's last day (R1);
    one-time: the due date."""
    if loan.repayment == ONE_TIME:
        assert loan.due_date is not None
        return [loan.due_date] if first <= loan.due_date <= last else []
    assert loan.end_date is not None
    low = max(first, loan.start_date + dt.timedelta(days=1))
    high = min(last, loan.end_date)
    if low > high:
        return []
    return list(recurrence.occurrences(recurrence.MONTHLY, 1, loan.start_date, low, high))


def paid_total(session: Session, loan: Loan) -> int:
    """What has been repaid: the amount before using the app plus recorded payments."""
    recorded = session.scalar(
        select(func.coalesce(func.sum(LoanPayment.amount_minor), 0)).where(
            LoanPayment.loan_id == loan.id, LoanPayment.status.in_(CLOSED)
        )
    )
    return loan.repaid_minor + int(recorded or 0)


def remaining(session: Session, loan: Loan) -> int:
    """LN8"""
    return max(0, loan.amount_minor - paid_total(session, loan))


def default_amount(session: Session, loan: Loan) -> int:
    """A due payment's amount: the monthly payment, or what is left of a one-time loan."""
    if loan.repayment == MONTHLY and loan.payment_minor is not None:
        return loan.payment_minor
    return remaining(session, loan)


# --- create / update / delete (LN1) -------------------------------------------


def _positive(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise _fail("LN1", f"{field} must be a positive whole number", field)
    return value


def _apply(session: Session, loan: Loan, values: dict[str, Any], *, is_new: bool) -> None:
    """Validate the merged state (LN1, LN2) and write it."""
    direction = values.get("direction")
    if direction not in LOAN_DIRECTIONS:
        raise _fail("LN1", "direction must be taken or given", "direction")
    name = (values.get("name") or "").strip()
    if not name:
        raise _fail("LN1", "name is required", "name")
    if len(name) > NAME_MAX:
        raise InvalidInput(f"name must be at most {NAME_MAX} characters", field="name")
    amount = _positive(values.get("amount_minor"), "amount_minor")
    repaid = values.get("repaid_minor")
    repaid = 0 if repaid is None else repaid
    if isinstance(repaid, bool) or not isinstance(repaid, int) or not 0 <= repaid <= amount:
        raise _fail("LN1", "repaid must be between 0 and the amount", "repaid_minor")
    start: dt.date | None = values.get("start_date")
    if start is None:
        raise _fail("LN1", "start_date is required", "start_date")
    repayment = values.get("repayment")
    payment, end, due = values.get("payment_minor"), values.get("end_date"), values.get("due_date")
    if repayment == MONTHLY:
        payment = _positive(payment, "payment_minor")
        if end is None:
            raise _fail("LN1", "end_date is required for monthly payments", "end_date")
        if end <= start:
            raise _fail("LN2", "end_date must be after start_date", "end_date")
        if due is not None:
            raise _fail("LN1", "due_date is only for one-time loans", "due_date")
    elif repayment == ONE_TIME:
        if due is None:
            raise _fail("LN1", "due_date is required for a one-time payment", "due_date")
        if due <= start:
            raise _fail("LN2", "due_date must be after start_date", "due_date")
        if payment is not None or end is not None:
            raise _fail("LN1", "payment and end_date are only for monthly loans", "repayment")
    else:
        raise _fail("LN1", "repayment must be monthly or one_time", "repayment")

    category_id, budget_id = values.get("category_id"), values.get("budget_id")
    if direction == TAKEN:  # P5: the budget and category its payments are recorded in
        if category_id is None or budget_id is None:
            raise _fail("LN1", "a taken loan needs a category and a budget", "budget_id")
        transactions.check_category(
            session, category_id, EXPENSE, changed=is_new or category_id != loan.category_id
        )
        transactions.check_budget(
            session, budget_id, EXPENSE, changed=is_new or budget_id != loan.budget_id
        )
    elif category_id is not None or budget_id is not None:
        raise _fail("LN1", "a given loan has no category or budget", "budget_id")

    note = values.get("note")
    if note is not None:
        note = note.strip() or None
    loan.direction = direction
    loan.name = name
    loan.amount_minor = amount
    loan.repaid_minor = repaid
    loan.start_date = start
    loan.repayment = repayment
    loan.payment_minor = payment
    loan.end_date = end
    loan.due_date = due
    loan.category_id = category_id
    loan.budget_id = budget_id
    loan.note = note
    active = values.get("active")
    loan.active = True if active is None else bool(active)


def create(session: Session, *, values: dict[str, Any], today: dt.date) -> Loan:
    loan = Loan()
    _apply(session, loan, {k: values.get(k) for k in _FIELDS}, is_new=True)
    session.add(loan)
    session.flush()
    open_due(session, loan, today, latest_only=True)  # LN3
    return loan


def update(session: Session, loan: Loan, *, fields: dict[str, Any], today: dt.date) -> Loan:
    if fields.get("direction") not in (None, loan.direction):
        raise _fail("LN1", "the direction of a loan cannot change", "direction")
    was_active = loan.active
    values: dict[str, Any] = {k: getattr(loan, k) for k in _FIELDS}
    values.update({k: v for k, v in fields.items() if k in _FIELDS})
    if fields.get("repayment") not in (None, loan.repayment):
        # Switching how it is repaid: drop what only the old way used, unless given again.
        for name in ("payment_minor", "end_date", "due_date"):
            values[name] = fields.get(name)
    _apply(session, loan, values, is_new=False)
    if loan.active and not was_active:
        # Reopening does not open the days it was inactive (as for reminders).
        yesterday = today - dt.timedelta(days=1)
        if loan.last_opened_date is None or loan.last_opened_date < yesterday:
            loan.last_opened_date = yesterday
    session.flush()
    open_due(session, loan, today)
    return loan


def remove(session: Session, loan: Loan) -> None:
    """LN10: its payments go too; transactions already recorded stay."""
    session.execute(delete(LoanPayment).where(LoanPayment.loan_id == loan.id))
    session.delete(loan)
    session.flush()
    session.expire_all()


# --- due payments (LN3) -------------------------------------------------------


def open_due(session: Session, loan: Loan, today: dt.date, *, latest_only: bool = False) -> int:
    """LN3: open a payment for each due date from `last_opened_date + 1` up to today.

    Idempotent via UNIQUE (loan_id, due_date). `latest_only` (a new loan): only the latest of
    those dates, since earlier months are covered by `repaid` (P4). Taken-loan dates before the
    first period are skipped: they could only be skipped by hand (P6 of v1, as D12)."""
    if not loan.active:
        return 0
    start = (
        loan.last_opened_date + dt.timedelta(days=1)
        if loan.last_opened_date is not None
        else loan.start_date + dt.timedelta(days=1)
    )
    opened = 0
    if start <= today:
        days = due_dates(loan, start, today)
        if loan.direction == TAKEN:
            earliest = periods.earliest_start(session)
            days = [d for d in days if earliest is not None and d >= earliest]
        for day in days[-1:] if latest_only else days:
            statement = (
                sqlite_insert(LoanPayment)
                .values(loan_id=loan.id, due_date=day, status=OPEN)
                .on_conflict_do_nothing(index_elements=["loan_id", "due_date"])
                .returning(LoanPayment.id)
            )
            if session.scalar(statement) is not None:
                opened += 1
    if loan.last_opened_date is None or loan.last_opened_date < today:
        loan.last_opened_date = today
    session.flush()
    return opened


def open_all(session: Session, today: dt.date) -> int:
    opened = 0
    for loan in session.scalars(select(Loan).where(Loan.active.is_(True))):
        opened += open_due(session, loan, today)
    return opened


def next_due(session: Session, loan: Loan, today: dt.date) -> dt.date | None:
    """The oldest open payment's due date, else the next scheduled one."""
    if not loan.active:
        return None
    oldest = session.scalar(
        select(func.min(LoanPayment.due_date)).where(
            LoanPayment.loan_id == loan.id, LoanPayment.status == OPEN
        )
    )
    if oldest is not None:
        return oldest
    horizon = (loan.end_date or loan.due_date or today) + dt.timedelta(days=1)
    upcoming = due_dates(loan, today + dt.timedelta(days=1), horizon)
    return upcoming[0] if upcoming else None


# --- recording (LN4-LN7) ------------------------------------------------------


def payments(session: Session, status: str | None, loan_id: int | None = None) -> list[LoanPayment]:
    query = select(LoanPayment).order_by(
        LoanPayment.due_date.is_(None), LoanPayment.due_date, LoanPayment.id
    )
    if status is not None:
        query = query.where(LoanPayment.status == status)
    if loan_id is not None:
        query = query.where(LoanPayment.loan_id == loan_id)
    return list(session.scalars(query))


def prefill(
    session: Session, loan: Loan, payment: LoanPayment | None, today: dt.date
) -> dict[str, Any]:
    """The transaction (taken) or repayment (given) to record, from the loan as it is now.
    LN9: an archived category or budget is left out; it has to be chosen."""
    day = payment.due_date if payment is not None and payment.due_date else today
    base: dict[str, Any] = {
        "amount_minor": default_amount(session, loan),
        "date": day.isoformat(),
    }
    if loan.direction == GIVEN:
        return base
    category = session.get(Category, loan.category_id) if loan.category_id is not None else None
    budget = session.get(Budget, loan.budget_id) if loan.budget_id is not None else None
    if category is not None and category.archived:
        category = None
    if budget is not None and budget.archived:
        budget = None
    return {
        **base,
        "kind": EXPENSE,
        "category_id": category.id if category else None,
        "category_name": category.name if category else None,
        "budget_id": budget.id if budget else None,
        "budget_name": budget.name if budget else None,
        "description": loan.name,
        "tags": [],
    }


def _check_open(payment: LoanPayment) -> None:
    if payment.status != OPEN:
        raise _fail("LN6", f"This payment was already {payment.status}")


def _record(
    session: Session,
    loan: Loan,
    payment: LoanPayment,
    *,
    fields: dict[str, Any],
    actor: Actor,
    today: dt.date,
) -> LoanPayment:
    """LN4 (taken: an expense, T1-T4 apply) or LN5 (given: the repayment only)."""
    base = prefill(session, loan, payment, today)
    if loan.direction == GIVEN:
        extra = sorted(set(fields) - set(_GIVEN_RECORD_FIELDS))
        if extra:
            raise _fail("LN5", f"a given loan's repayment has no {', '.join(extra)}", extra[0])
        amount = fields.get("amount_minor", base["amount_minor"])
        day = fields.get("date") or dt.date.fromisoformat(base["date"])
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise _fail("LN5", "amount must be a positive whole number", "amount_minor")
        payment.amount_minor, payment.paid_date, payment.status = amount, day, RECEIVED
    else:
        values = {
            "kind": EXPENSE,
            "amount_minor": base["amount_minor"],
            "category_id": base["category_id"],
            "budget_id": base["budget_id"],
            "date": dt.date.fromisoformat(base["date"]),
            "description": base["description"],
            "tags": base["tags"],
        }
        values.update({k: v for k, v in fields.items() if k in _RECORD_FIELDS})
        transaction = transactions.create(session, values=values, actor=actor, today=today)
        payment.amount_minor = transaction.amount_minor
        payment.paid_date = transaction.date
        payment.transaction_id = transaction.id
        payment.status = PAID
    session.flush()
    if remaining(session, loan) == 0:  # P7
        loan.active = False
    session.flush()
    return payment


def record(
    session: Session,
    payment: LoanPayment,
    *,
    fields: dict[str, Any],
    actor: Actor,
    today: dt.date,
) -> LoanPayment:
    """Record a due payment."""
    _check_open(payment)
    return _record(
        session, get(session, payment.loan_id), payment, fields=fields, actor=actor, today=today
    )


def add_extra(
    session: Session, loan: Loan, *, fields: dict[str, Any], actor: Actor, today: dt.date
) -> LoanPayment:
    """LN7: an extra payment, any time; its amount must be given."""
    if fields.get("amount_minor") is None:
        raise _fail("LN7", "amount is required for an extra payment", "amount_minor")
    payment = LoanPayment(loan_id=loan.id, due_date=None, status=OPEN)
    session.add(payment)
    session.flush()
    return _record(session, loan, payment, fields=fields, actor=actor, today=today)


def skip(session: Session, payment: LoanPayment) -> LoanPayment:
    """LN6: closed without recording anything; never reopens."""
    _check_open(payment)
    payment.status = SKIPPED
    session.flush()
    return payment


def mark_notified(session: Session, payment: LoanPayment) -> LoanPayment:
    if payment.notified_at is None:
        payment.notified_at = utcnow()
        session.flush()
    return payment


# --- serialization ------------------------------------------------------------


def serialize(session: Session, loan: Loan, today: dt.date) -> dict[str, Any]:
    category = session.get(Category, loan.category_id) if loan.category_id is not None else None
    budget = session.get(Budget, loan.budget_id) if loan.budget_id is not None else None
    paid = paid_total(session, loan)
    return {
        "id": loan.id,
        "direction": loan.direction,
        "name": loan.name,
        "amount_minor": loan.amount_minor,
        "repaid_minor": loan.repaid_minor,
        "start_date": loan.start_date.isoformat(),
        "repayment": loan.repayment,
        "payment_minor": loan.payment_minor,
        "end_date": loan.end_date.isoformat() if loan.end_date else None,
        "due_date": loan.due_date.isoformat() if loan.due_date else None,
        "category_id": loan.category_id,
        "category_name": category.name if category else None,
        "budget_id": loan.budget_id,
        "budget_name": budget.name if budget else None,
        "note": loan.note,
        "active": loan.active,
        "paid_minor": paid,
        "remaining_minor": max(0, loan.amount_minor - paid),
        "next_due": nd.isoformat() if (nd := next_due(session, loan, today)) else None,
    }


def serialize_payment(session: Session, payment: LoanPayment, today: dt.date) -> dict[str, Any]:
    loan = get(session, payment.loan_id)
    return {
        "id": payment.id,
        "loan_id": loan.id,
        "loan_name": loan.name,
        "direction": loan.direction,
        "due_date": payment.due_date.isoformat() if payment.due_date else None,
        "status": payment.status,
        "amount_minor": payment.amount_minor,
        "paid_date": payment.paid_date.isoformat() if payment.paid_date else None,
        "transaction_id": payment.transaction_id,
        "notified_at": iso_utc(payment.notified_at) if payment.notified_at else None,
        "prefill": prefill(session, loan, payment, today) if payment.status == OPEN else None,
    }
