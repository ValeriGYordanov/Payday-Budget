"""Reminder and loan payment notifications (v1.2 §4.4, RM7; v1.5 P3).

Every open occurrence has a persistent notification while it is open (HA does not keep
them across restarts, so they are shown again then). Each occurrence is pushed once, through
the notify services chosen in the options, and then marked notified in the add-on.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .api import PaydayBudgetError
from .const import CONF_NOTIFY_SERVICES, CONF_SLUG, NAME
from .coordinator import PaydayBudgetConfigEntry
from .money import to_str

_LOGGER = logging.getLogger(__name__)

NOTIFY_DOMAIN = "notify"


def notification_id(occurrence_id: int) -> str:
    return f"payday_budget_reminder_{occurrence_id}"


def loan_notification_id(payment_id: int) -> str:
    return f"payday_budget_loan_payment_{payment_id}"


class ReminderNotifier:
    """Reminders (RM7) and due loan payments (v1.5 P3) share one notifier."""

    def __init__(self, hass: HomeAssistant, entry: PaydayBudgetConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._shown: set[str] = set()  # persistent notification ids on screen
        self._pushed: set[str] = set()  # pushed this run, in case marking notified failed
        self._lock = asyncio.Lock()

    @callback
    def schedule(self) -> None:
        """Coordinator listener: process the latest open occurrences."""
        self.entry.async_create_background_task(
            self.hass, self.async_process(), "payday_budget_reminder_notifications"
        )

    def _link(self) -> str | None:
        slug = self.entry.data.get(CONF_SLUG)
        return f"/app/{slug}" if slug else None

    def _money(self, amount: int | None) -> str | None:
        data = self.entry.runtime_data.coordinator.data
        return None if amount is None else f"{to_str(amount, data.minor_unit)} {data.currency}"

    def _text(self, occurrence: dict[str, Any]) -> tuple[str, str]:
        detail = self._money(occurrence["prefill"]["amount_minor"]) or "Enter the amount"
        return f"{NAME}: {occurrence['name']}", f"Due {occurrence['due_date']}. {detail}."

    def _loan_text(self, payment: dict[str, Any]) -> tuple[str, str]:
        amount = self._money((payment["prefill"] or {}).get("amount_minor"))
        detail = amount or "Enter the amount"
        if payment["direction"] == "given":
            detail = f"Expecting {amount}" if amount else "Enter the amount"
        return f"{NAME}: {payment['loan_name']}", f"Due {payment['due_date']}. {detail}."

    async def async_process(self) -> None:
        async with self._lock:
            runtime = self.entry.runtime_data
            data = runtime.coordinator.data
            # (notification id, title, message, notified_at, "notified" path)
            wanted: dict[str, tuple[str, str, str | None, str]] = {}
            for occurrence in data.reminders:
                title, message = self._text(occurrence)
                wanted[notification_id(occurrence["id"])] = (
                    title,
                    message,
                    occurrence["notified_at"],
                    f"reminders/occurrences/{occurrence['id']}/notified",
                )
            for payment in data.loan_payments:
                title, message = self._loan_text(payment)
                wanted[loan_notification_id(payment["id"])] = (
                    title,
                    message,
                    payment["notified_at"],
                    f"loans/payments/{payment['id']}/notified",
                )
            for closed in self._shown - wanted.keys():
                persistent_notification.async_dismiss(self.hass, closed)
            self._shown &= wanted.keys()
            link = self._link()
            for key, (title, message, notified_at, path) in wanted.items():
                if key not in self._shown:
                    body = f"{message}\n\n[Open {NAME}]({link})" if link else message
                    persistent_notification.async_create(
                        self.hass, body, title=title, notification_id=key
                    )
                    self._shown.add(key)
                if notified_at is None and key not in self._pushed:
                    await self._push(title, message, link)
                    self._pushed.add(key)
                    try:
                        await runtime.client.request("POST", path, json={})
                    except PaydayBudgetError as err:
                        _LOGGER.warning("Could not mark %s notified: %s", path, err)

    async def _push(self, title: str, message: str, link: str | None) -> None:
        data: dict[str, Any] = {"title": title, "message": message}
        if link:
            data["data"] = {"url": link, "clickAction": link}  # iOS / Android companion app
        for service in self.entry.options.get(CONF_NOTIFY_SERVICES, []):
            if not self.hass.services.has_service(NOTIFY_DOMAIN, service):
                _LOGGER.warning("Notify service notify.%s not found; skipped", service)
                continue
            try:
                await self.hass.services.async_call(NOTIFY_DOMAIN, service, data, blocking=True)
            except HomeAssistantError as err:
                _LOGGER.warning("Reminder push via notify.%s failed: %s", service, err)

    @callback
    def dismiss_all(self) -> None:
        for key in self._shown:
            persistent_notification.async_dismiss(self.hass, key)
        self._shown.clear()
