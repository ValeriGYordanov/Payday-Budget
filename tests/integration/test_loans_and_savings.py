"""v1.5 §3.4 and §4.3: loan and saving sensors, and notifications for due loan payments (P3)."""

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.payday_budget.const import CONF_NOTIFY_SERVICES
from tests.integration.conftest import FakeAddon, loan, loan_payment


def _calls(addon: FakeAddon, path: str) -> list[dict[str, Any]]:
    return [c for c in addon.calls if c["method"] == "POST" and c["path"] == path]


def _notifications(hass: HomeAssistant) -> dict[str, Any]:
    from homeassistant.components.persistent_notification import _async_get_or_create_notifications

    return dict(_async_get_or_create_notifications(hass))


async def _setup(
    hass: HomeAssistant, entry: MockConfigEntry, *, notify: list[str] | None = None
) -> None:
    if notify is not None:
        hass.config_entries.async_update_entry(entry, options={CONF_NOTIFY_SERVICES: notify})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _fill(addon: FakeAddon) -> None:
    addon.loans = [
        loan(1, "taken", "Car loan", 120000, paid=30000),
        loan(2, "taken", "Phone", 50000, paid=50000, next_due=None, active=False),
        loan(3, "given", "Ivo", 30000, paid=5000),
    ]
    addon.holdings = [
        {"id": 1, "kind": "saving", "name": "Emergency fund", "amount_minor": 550000, "note": None},
        {"id": 2, "kind": "saving", "name": "Holiday", "amount_minor": 30050, "note": "Greece"},
        {"id": 3, "kind": "investing", "name": "ETF", "amount_minor": 120000, "note": None},
    ]


async def test_loan_sensors(hass: HomeAssistant, entry: MockConfigEntry, addon: FakeAddon) -> None:
    _fill(addon)
    await _setup(hass, entry)
    taken = hass.states.get("sensor.payday_budget_loans_taken")
    assert (taken.state, taken.attributes["unit_of_measurement"]) == ("900.00", "EUR")
    assert [(x["name"], x["remaining"], x["next_due"]) for x in taken.attributes["loans"]] == [
        ("Car loan", "900.00", "2026-12-05"),
        ("Phone", "0.00", None),
    ]
    assert taken.attributes["loans"][0]["amount"] == "1200.00"
    assert taken.attributes["loans"][0]["paid"] == "300.00"
    given = hass.states.get("sensor.payday_budget_loans_given")
    assert given.state == "250.00"
    assert [x["name"] for x in given.attributes["loans"]] == ["Ivo"]
    for name, key in (("loans_taken", "loans"), ("loans_given", "loans")):
        entity = hass.data["sensor"].get_entity(f"sensor.payday_budget_{name}")
        assert key in entity._unrecorded_attributes  # list attributes stay out of the recorder


async def test_loan_payments_due_sensor(
    hass: HomeAssistant, entry: MockConfigEntry, addon: FakeAddon
) -> None:
    addon.loan_payments = [
        loan_payment(1, 1, "Car loan", "taken", "2026-11-05", 10000),
        loan_payment(2, 3, "Ivo", "given", "2026-11-06", None, notified=True),
    ]
    await _setup(hass, entry)
    state = hass.states.get("sensor.payday_budget_loan_payments_due")
    assert state.state == "2"
    assert state.attributes["payments"] == [
        {
            "id": 1,
            "loan_id": 1,
            "loan": "Car loan",
            "direction": "taken",
            "due_date": "2026-11-05",
            "amount": "100.00",
            "currency": "EUR",
        },
        {
            "id": 2,
            "loan_id": 3,
            "loan": "Ivo",
            "direction": "given",
            "due_date": "2026-11-06",
            "amount": None,
            "currency": "EUR",
        },
    ]
    entity = hass.data["sensor"].get_entity("sensor.payday_budget_loan_payments_due")
    assert "payments" in entity._unrecorded_attributes


async def test_savings_and_investing_sensors(
    hass: HomeAssistant, entry: MockConfigEntry, addon: FakeAddon
) -> None:
    _fill(addon)
    await _setup(hass, entry)
    savings = hass.states.get("sensor.payday_budget_savings_total")
    assert (savings.state, savings.attributes["unit_of_measurement"]) == ("5800.50", "EUR")
    assert savings.attributes["entries"] == [
        {
            "id": 1,
            "kind": "saving",
            "name": "Emergency fund",
            "amount": "5500.00",
            "currency": "EUR",
            "note": None,
        },
        {
            "id": 2,
            "kind": "saving",
            "name": "Holiday",
            "amount": "300.50",
            "currency": "EUR",
            "note": "Greece",
        },
    ]
    investing = hass.states.get("sensor.payday_budget_investing_total")
    assert investing.state == "1200.00"
    assert [e["name"] for e in investing.attributes["entries"]] == ["ETF"]
    for name in ("savings_total", "investing_total"):
        entity = hass.data["sensor"].get_entity(f"sensor.payday_budget_{name}")
        assert "entries" in entity._unrecorded_attributes


async def test_no_loans_or_savings_gives_zero(
    hass: HomeAssistant, entry: MockConfigEntry, addon: FakeAddon
) -> None:
    await _setup(hass, entry)
    states = {
        name: hass.states.get(f"sensor.payday_budget_{name}").state
        for name in (
            "loans_taken",
            "loans_given",
            "loan_payments_due",
            "savings_total",
            "investing_total",
        )
    }
    assert states == {
        "loans_taken": "0.00",
        "loans_given": "0.00",
        "loan_payments_due": "0",
        "savings_total": "0.00",
        "investing_total": "0.00",
    }


async def test_due_loan_payment_is_notified_once_for_both_directions(
    hass: HomeAssistant, entry: MockConfigEntry, addon: FakeAddon
) -> None:
    pushes = async_mock_service(hass, "notify", "mobile_app_fold")
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "slug": "44f738b7_payday_budget"}
    )
    addon.loan_payments = [
        loan_payment(1, 1, "Car loan", "taken", "2026-11-05", 10000),
        loan_payment(2, 3, "Ivo", "given", "2026-11-06", 25000),
        loan_payment(3, 1, "Car loan", "taken", "2026-10-05", 10000, notified=True),
    ]
    await _setup(hass, entry, notify=["mobile_app_fold"])

    notes = _notifications(hass)
    taken = notes["payday_budget_loan_payment_1"]
    assert taken["title"] == "Payday Budget: Car loan"
    assert "Due 2026-11-05. 100.00 EUR." in taken["message"]
    assert "(/app/44f738b7_payday_budget)" in taken["message"]
    assert "Expecting 250.00 EUR" in notes["payday_budget_loan_payment_2"]["message"]
    assert "payday_budget_loan_payment_3" in notes  # shown, but already pushed earlier

    assert [c.data["title"] for c in pushes] == ["Payday Budget: Car loan", "Payday Budget: Ivo"]
    push: ServiceCall = pushes[0]
    assert push.data["data"]["url"] == "/app/44f738b7_payday_budget"
    assert len(_calls(addon, "loans/payments/1/notified")) == 1
    assert len(_calls(addon, "loans/payments/2/notified")) == 1
    assert _calls(addon, "loans/payments/3/notified") == []  # P3: pushed once only

    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert len(pushes) == 2


async def test_closed_loan_payment_dismisses_its_notification(
    hass: HomeAssistant, entry: MockConfigEntry, addon: FakeAddon
) -> None:
    addon.loan_payments = [loan_payment(1, 1, "Car loan", "taken", "2026-11-05", 10000)]
    await _setup(hass, entry)
    assert "payday_budget_loan_payment_1" in _notifications(hass)
    addon.loan_payments = []
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert "payday_budget_loan_payment_1" not in _notifications(hass)
    assert hass.states.get("sensor.payday_budget_loan_payments_due").state == "0"
