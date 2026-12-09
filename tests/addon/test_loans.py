"""v1.5 §3 Loans (SPEC-1.5 LN1-LN11, D1, D2, P1-P7)."""

import datetime as dt
from typing import Any

import pytest

from tests.addon.conftest import Api


def _loan(api: Api, expect: int = 201, **fields: Any) -> Any:
    """A taken monthly loan: 1200.00, 100.00 a month; the first payment is due 2026-10-25."""
    body: dict[str, Any] = {
        "direction": "taken",
        "name": "Bank",
        "amount_minor": 120000,
        "start_date": "2026-09-25",
        "repayment": "monthly",
        "payment_minor": 10000,
        "end_date": "2027-08-25",
        "category_id": api.category_id("Other"),
        "budget_id": api.budget_id("Needs"),
        **fields,
    }
    return api.request("POST", "/loans", expect, json=body)


def _given(api: Api, expect: int = 201, **fields: Any) -> Any:
    body: dict[str, Any] = {
        "direction": "given",
        "name": "Ivo",
        "amount_minor": 50000,
        "start_date": "2026-09-25",
        "repayment": "monthly",
        "payment_minor": 5000,
        "end_date": "2027-06-25",
        "category_id": None,
        "budget_id": None,
        **fields,
    }
    return _loan(api, expect, **body)


def _open(api: Api, loan_id: int | None = None) -> list[dict[str, Any]]:
    path = "/loans/payments?status=open"
    items: list[dict[str, Any]] = api.get(path)["items"]
    return [p for p in items if loan_id in (None, p["loan_id"])]


def _dates(api: Api, loan_id: int) -> list[str]:
    return [p["due_date"] for p in _open(api, loan_id)]


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"name": " "}, "LN1"),
        ({"amount_minor": 0}, "LN1"),
        ({"repaid_minor": 120001}, "LN1"),
        ({"repayment": "weekly"}, "LN1"),
        ({"payment_minor": None}, "LN1"),
        ({"end_date": None}, "LN1"),
        ({"end_date": "2026-09-25"}, "LN2"),
        ({"due_date": "2027-01-01"}, "LN1"),
        ({"budget_id": None}, "LN1"),
        ({"category_id": None}, "LN1"),
    ],
)
def test_LN1_a_taken_monthly_loan_needs_its_fields(
    ready: Api, fields: dict[str, Any], code: str
) -> None:
    assert _loan(ready, 422, **fields)["code"] == code


def test_LN1_one_time_and_given_loans(ready: Api) -> None:
    assert (
        _loan(ready, 422, repayment="one_time", payment_minor=None, end_date=None)["code"] == "LN1"
    )
    assert (
        _loan(ready, 422, repayment="one_time", due_date="2026-09-25", end_date=None)["code"]
        == "LN2"
    )
    assert (
        _loan(ready, 422, repayment="one_time", due_date="2027-01-01")["code"] == "LN1"
    )  # has a payment
    one = _loan(
        ready, repayment="one_time", payment_minor=None, end_date=None, due_date="2027-01-01"
    )
    assert (one["repayment"], one["due_date"], one["payment_minor"]) == (
        "one_time",
        "2027-01-01",
        None,
    )
    assert _given(ready, 422, budget_id=ready.budget_id("Needs"))["code"] == "LN1"


def test_LN1_the_direction_never_changes_and_the_repayment_can(ready: Api) -> None:
    loan = _loan(ready)
    ready.error("PATCH", f"/loans/{loan['id']}", "LN1", json={"direction": "given"})
    changed = ready.patch(
        f"/loans/{loan['id']}", {"repayment": "one_time", "due_date": "2027-02-01"}
    )
    assert (changed["repayment"], changed["payment_minor"], changed["end_date"]) == (
        "one_time",
        None,
        None,
    )


def test_LN2_monthly_due_dates_follow_the_start_day_and_clamp(ready: Api) -> None:
    ready.clock.today = dt.date(2026, 1, 31)
    loan = _given(ready, start_date="2026-01-31", end_date="2026-06-30")
    assert _open(ready) == []
    ready.clock.today = dt.date(2026, 7, 1)
    ready.run_scheduler()
    assert _dates(ready, loan["id"]) == [
        "2026-02-28",
        "2026-03-31",
        "2026-04-30",
        "2026-05-31",
        "2026-06-30",  # the end date itself is a due date
    ]


def test_LN2_one_time_loan_is_due_on_its_date(ready: Api) -> None:
    ready.clock.today = dt.date(2026, 10, 1)
    loan = _given(
        ready, repayment="one_time", payment_minor=None, end_date=None, due_date="2026-11-15"
    )
    assert _open(ready) == []
    ready.clock.today = dt.date(2026, 11, 15)
    ready.run_scheduler()
    assert _dates(ready, loan["id"]) == ["2026-11-15"]
    assert loan["next_due"] == "2026-11-15"


def test_LN3_a_new_loan_opens_only_its_latest_due_date(ready: Api) -> None:
    ready.clock.today = dt.date(2026, 12, 1)
    loan = _loan(ready)  # due 10-25 and 11-25 have passed
    assert _dates(ready, loan["id"]) == ["2026-11-25"]


def test_LN3_the_scheduler_catches_up_idempotently_and_payments_stay_open(ready: Api) -> None:
    loan = _loan(ready)  # today 11-01: opens 10-25
    ready.clock.today = dt.date(2027, 1, 30)
    ready.run_scheduler()
    ready.run_scheduler()
    assert _dates(ready, loan["id"]) == ["2026-10-25", "2026-11-25", "2026-12-25", "2027-01-25"]


def test_LN3_taken_loan_dates_before_the_first_period_are_skipped(ready: Api) -> None:
    ready.clock.today = dt.date(2026, 8, 1)  # the first period starts 2026-10-25
    loan = _loan(ready, start_date="2026-05-25")
    assert _open(ready) == []
    ready.clock.today = dt.date(2026, 11, 30)
    ready.run_scheduler()
    assert _dates(ready, loan["id"]) == ["2026-10-25", "2026-11-25"]
    given = _given(ready, start_date="2026-05-25")  # nothing to record, so nothing is skipped
    ready.clock.today = dt.date(2026, 12, 1)
    assert _dates(ready, given["id"]) == ["2026-11-25"]


def test_LN4_paying_a_taken_loan_records_an_expense(ready: Api) -> None:
    loan = _loan(ready, repaid_minor=20000)
    payment = _open(ready)[0]
    assert payment["prefill"]["amount_minor"] == 10000
    assert (payment["prefill"]["budget_name"], payment["prefill"]["description"]) == (
        "Needs",
        "Bank",
    )
    done = ready.post(f"/loans/payments/{payment['id']}/record", {}, expect=200)
    assert (done["status"], done["amount_minor"], done["paid_date"]) == (
        "paid",
        10000,
        "2026-10-25",
    )
    transaction = ready.get(f"/transactions/{done['transaction_id']}")
    assert (transaction["kind"], transaction["amount_minor"], transaction["date"]) == (
        "expense",
        10000,
        "2026-10-25",
    )
    assert (transaction["budget_name"], transaction["category_name"]) == ("Needs", "Other")
    assert ready.get(f"/loans/{loan['id']}")["remaining_minor"] == 90000  # 1200 - 200 - 100
    assert ready.summary()["expenses_minor"] == 10000  # D1: it is spending
    assert ready.get("/summary")["income_minor"] == 0  # the loan amount is not income


def test_LN4_the_payment_can_be_changed_when_recording(ready: Api) -> None:
    _loan(ready)
    payment = _open(ready)[0]
    done = ready.post(
        f"/loans/payments/{payment['id']}/record",
        {"amount_minor": 12500, "date": "2026-10-30", "budget_id": ready.budget_id("Wants")},
        expect=200,
    )
    transaction = ready.get(f"/transactions/{done['transaction_id']}")
    assert (transaction["amount_minor"], transaction["date"], transaction["budget_name"]) == (
        12500,
        "2026-10-30",
        "Wants",
    )


def test_LN4_a_one_time_loans_payment_is_what_is_left(ready: Api) -> None:
    loan = _loan(
        ready,
        repayment="one_time",
        payment_minor=None,
        end_date=None,
        due_date="2026-10-30",
        repaid_minor=20000,
        start_date="2026-09-25",
    )
    ready.clock.today = dt.date(2026, 11, 1)
    ready.run_scheduler()
    payment = _open(ready, loan["id"])[0]
    assert payment["prefill"]["amount_minor"] == 100000
    ready.post(f"/loans/payments/{payment['id']}/record", {}, expect=200)
    assert ready.get(f"/loans/{loan['id']}")["remaining_minor"] == 0


def test_LN5_receiving_a_given_loans_payment_records_no_transaction(ready: Api) -> None:
    loan = _given(ready)
    count = ready.get("/transactions")["total"]
    payment = _open(ready, loan["id"])[0]
    assert payment["prefill"] == {"amount_minor": 5000, "date": "2026-10-25"}
    done = ready.post(f"/loans/payments/{payment['id']}/record", {"amount_minor": 4000}, expect=200)
    assert (done["status"], done["amount_minor"], done["transaction_id"]) == (
        "received",
        4000,
        None,
    )
    assert ready.get("/transactions")["total"] == count  # D2: no income either
    assert ready.get(f"/loans/{loan['id']}")["remaining_minor"] == 46000
    ready.error(
        "POST",
        f"/loans/{loan['id']}/payments",
        "LN5",
        json={"amount_minor": 100, "budget_id": ready.budget_id("Needs")},
    )


def test_LN6_skipped_and_recorded_payments_never_reopen(ready: Api) -> None:
    loan = _loan(ready)
    ready.clock.today = dt.date(2026, 12, 30)
    ready.run_scheduler()
    first, second = _open(ready, loan["id"])[:2]
    assert ready.post(f"/loans/payments/{first['id']}/skip", {}, expect=200)["status"] == "skipped"
    done = ready.post(f"/loans/payments/{second['id']}/record", {}, expect=200)
    ready.error("POST", f"/loans/payments/{first['id']}/record", "LN6", json={})
    ready.error("POST", f"/loans/payments/{second['id']}/skip", "LN6", json={})
    ready.delete(f"/transactions/{done['transaction_id']}")
    ready.run_scheduler()
    assert second["id"] not in {p["id"] for p in _open(ready, loan["id"])}
    assert ready.get(f"/loans/{loan['id']}")["remaining_minor"] == 120000 - 10000  # the deleted
    # transaction's payment still counts as repaid: only recording or editing changes it


def test_LN7_extra_payments_on_any_loan(ready: Api) -> None:
    taken, given = _loan(ready), _given(ready)
    extra = ready.post(f"/loans/{taken['id']}/payments", {"amount_minor": 30000})
    assert (extra["status"], extra["due_date"], extra["amount_minor"]) == ("paid", None, 30000)
    assert ready.get(f"/transactions/{extra['transaction_id']}")["budget_name"] == "Needs"
    back = ready.post(
        f"/loans/{given['id']}/payments", {"amount_minor": 1000, "date": "2026-10-30"}
    )
    assert (back["status"], back["paid_date"], back["transaction_id"]) == (
        "received",
        "2026-10-30",
        None,
    )
    ready.error("POST", f"/loans/{taken['id']}/payments", "LN7", json={})
    assert ready.get(f"/loans/{taken['id']}")["remaining_minor"] == 90000
    assert len(ready.get(f"/loans/{taken['id']}/payments")["items"]) == 2  # the due one + the extra


def test_LN8_remaining_and_a_finished_loan_turns_inactive(ready: Api) -> None:
    loan = _given(ready, amount_minor=9000, repaid_minor=1000, payment_minor=4000)
    assert (loan["paid_minor"], loan["remaining_minor"], loan["active"]) == (1000, 8000, True)
    payment = _open(ready, loan["id"])[0]
    ready.post(f"/loans/payments/{payment['id']}/record", {}, expect=200)
    assert ready.get(f"/loans/{loan['id']}")["remaining_minor"] == 4000
    ready.post(f"/loans/{loan['id']}/payments", {"amount_minor": 5000})  # more than is left
    finished = ready.get(f"/loans/{loan['id']}")
    assert (finished["remaining_minor"], finished["active"], finished["next_due"]) == (
        0,
        False,
        None,
    )
    ready.clock.today = dt.date(2026, 12, 30)
    ready.run_scheduler()
    assert _open(ready, loan["id"]) == []  # inactive: nothing more opens
    reopened = ready.patch(f"/loans/{loan['id']}", {"amount_minor": 20000, "active": True})
    assert (reopened["remaining_minor"], reopened["active"]) == (10000, True)  # 20000 - 1000 - 9000


def test_LN9_archived_category_and_budget_are_not_prefilled(ready: Api) -> None:
    _loan(ready)
    ready.patch(f"/categories/{ready.category_id('Other')}", {"archived": True})
    ready.patch(f"/budgets/{ready.budget_id('Needs')}", {"archived": True})
    payment = _open(ready)[0]
    assert (payment["prefill"]["category_id"], payment["prefill"]["budget_id"]) == (None, None)
    ready.error("POST", f"/loans/payments/{payment['id']}/record", "T2", json={})
    done = ready.post(
        f"/loans/payments/{payment['id']}/record",
        {"category_id": ready.category_id("Food"), "budget_id": ready.budget_id("Wants")},
        expect=200,
    )
    assert ready.get(f"/transactions/{done['transaction_id']}")["budget_name"] == "Wants"
    _loan(ready, 422, name="Another")  # an archived budget can't be chosen for a new loan (B4)


def test_LN10_deleting_a_loan_keeps_its_recorded_transactions(ready: Api) -> None:
    loan = _loan(ready)
    payment = _open(ready)[0]
    done = ready.post(f"/loans/payments/{payment['id']}/record", {}, expect=200)
    ready.delete(f"/loans/{loan['id']}")
    ready.get(f"/loans/{loan['id']}", expect=404)
    assert _open(ready) == [] and ready.get("/loans")["items"] == []
    assert ready.get(f"/transactions/{done['transaction_id']}")["amount_minor"] == 10000


def test_LN11_the_forecast_counts_taken_loans_only(ready: Api) -> None:
    """Today 11-01, payday 11-25: known items are the dates 11-02 .. 11-24 and open payments."""
    due = _loan(ready)  # its 10-25 payment is open; the next one (11-25) is the payday itself
    scheduled = _loan(ready, name="Car", start_date="2026-10-02", payment_minor=5000)
    _given(ready, start_date="2026-10-02", payment_minor=7000)  # 11-02: owed to you, not counted
    result = ready.get("/forecast")
    items = [i for i in result["upcoming"] if i["source"] == "loan"]
    assert [(i["name"], i["date"], i["amount_minor"], i["due"]) for i in items] == [
        ("Bank", "2026-10-25", 10000, True),
        ("Car", "2026-11-02", 5000, False),
    ]
    assert all(i["budget_name"] == "Needs" and i["kind"] == "expense" for i in items)
    assert result["expenses"]["known_minor"] == 15000
    assert next(b for b in result["budgets"] if b["name"] == "Needs")["known_minor"] == 15000
    assert due["id"] != scheduled["id"]


def test_loans_listing_and_totals_fields(ready: Api) -> None:
    taken, given = _loan(ready), _given(ready)
    items = {loan["id"]: loan for loan in ready.get("/loans")["items"]}
    assert items[taken["id"]]["next_due"] == "2026-10-25"  # the oldest open payment
    assert items[given["id"]]["remaining_minor"] == 50000
    ready.post(f"/loans/payments/{_open(ready, taken['id'])[0]['id']}/skip", {}, expect=200)
    assert ready.get(f"/loans/{taken['id']}")["next_due"] == "2026-11-25"  # then the next scheduled
