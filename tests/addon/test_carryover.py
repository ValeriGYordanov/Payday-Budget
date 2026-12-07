"""v1.4 Balance carry-over (SPEC-1.4 CO1-CO9, P2-P4)."""

import csv
import datetime as dt
import io
import json
import zipfile
from typing import Any

from tests.addon.conftest import Api


def _two_periods(api: Api) -> None:
    """Period 1 (10-25..11-24) ends at +600.00; period 2 starts 11-25; today is 11-30."""
    api.clock.today = dt.date(2026, 11, 30)
    api.income(100000, "2026-10-25")
    api.expense(40000, "2026-10-26", budget="Needs")
    api.new_period("2026-11-25")


def _carry(api: Api, period: str | int = "current") -> int:
    return int(api.summary(period)["carried_over_minor"])


def _row(summary: Any, name: str) -> Any:
    return next(b for b in summary["budgets"] if b["name"] == name)


def test_CO1_setting_is_on_by_default_and_can_be_switched(ready: Api) -> None:
    assert ready.get("/settings")["carry_over"] is True
    assert ready.patch("/settings", {"carry_over": False})["carry_over"] is False
    assert ready.get("/settings")["carry_over"] is False


def test_CO2_carry_is_the_previous_balance_including_its_carry(ready: Api) -> None:
    _two_periods(ready)
    assert _carry(ready) == 60000
    ready.income(100000, "2026-11-25")
    ready.expense(190000, "2026-11-26", budget="Wants")
    assert ready.summary()["balance_minor"] == -30000  # 1000 + 600 - 1900
    ready.clock.today = dt.date(2027, 1, 10)
    ready.new_period("2026-12-25")
    assert _carry(ready) == -30000
    history = ready.get("/periods/history")["items"]
    assert [h["carried_over_minor"] for h in history] == [0, 60000, -30000]


def test_CO3_periods_up_to_the_carry_start_receive_nothing(ready: Api) -> None:
    _two_periods(ready)
    ready.patch("/settings", {"carry_over": False})
    ready.patch("/settings", {"carry_over": True})  # carry start = 11-25 (the current period)
    ready.income(5000, "2026-11-25")
    assert _carry(ready) == 0
    ready.clock.today = dt.date(2027, 1, 10)
    ready.new_period("2026-12-25")
    assert _carry(ready) == 5000  # from 11-25 only; the first period's 600 is not included


def test_CO4_carry_is_calculated_not_stored(ready: Api) -> None:
    _two_periods(ready)
    count = ready.get("/transactions")["total"]
    old = ready.get("/transactions?date_to=2026-10-26&kind=expense")["items"][0]
    ready.patch(f"/transactions/{old['id']}", {"amount_minor": 10000})
    assert _carry(ready) == 90000
    assert ready.get("/transactions")["total"] == count  # no carry transaction


def test_CO5_positive_carry_grows_the_targets(ready: Api) -> None:
    _two_periods(ready)
    ready.income(100000, "2026-11-25")
    summary = ready.summary()  # targets on 1000 + 600
    assert [_row(summary, n)["target_minor"] for n in ("Needs", "Wants", "Savings")] == [
        80000,
        48000,
        32000,
    ]


def test_CO5_P2_negative_carry_shrinks_targets_never_below_zero(ready: Api) -> None:
    ready.clock.today = dt.date(2026, 11, 30)
    ready.expense(20000, "2026-10-26", budget="Needs")
    ready.new_period("2026-11-25")
    summary = ready.summary()
    assert summary["carried_over_minor"] == -20000
    assert _row(summary, "Needs")["target_minor"] == 0
    assert summary["balance_minor"] == -20000
    ready.income(100000, "2026-11-26")
    assert _row(ready.summary(), "Needs")["target_minor"] == 40000  # 50% of 1000 - 200


def test_CO6_CO7_balance_and_unallocated_include_the_carry_income_does_not(ready: Api) -> None:
    _two_periods(ready)
    ready.patch(f"/budgets/{ready.budget_id('Wants')}", {"percent": "10"})  # 20% unallocated
    ready.income(100000, "2026-11-25")
    ready.expense(10000, "2026-11-26", budget="Needs")
    summary = ready.summary()
    assert summary["income_minor"] == 100000  # money received only
    assert summary["balance_minor"] == 150000
    assert summary["unallocated"] == {"percent": "20.00", "amount_minor": 32000}


def test_CO8_P4_off_removes_the_carry_everywhere_on_starts_again(ready: Api) -> None:
    _two_periods(ready)
    ready.income(100000, "2026-11-25")
    ready.patch("/settings", {"carry_over": False})
    assert _carry(ready) == 0
    assert _row(ready.summary(), "Needs")["target_minor"] == 50000
    assert [h["carried_over_minor"] for h in ready.get("/periods/history")["items"]] == [0, 0]
    ready.patch("/settings", {"carry_over": True})
    assert _carry(ready) == 0  # the current period is the new start


def test_CO9_forecast_includes_the_carry(ready: Api) -> None:
    _two_periods(ready)
    ready.income(100000, "2026-11-25")
    result = ready.get("/forecast")
    assert result["income"] == {
        "so_far_minor": 100000,
        "known_minor": 0,
        "projected_minor": 100000,
        "carried_minor": 60000,
    }
    assert result["balance_projected_minor"] == 160000 - result["expenses"]["projected_minor"]
    assert _row(result, "Needs")["target_minor"] == 80000
    assert result["series"][0]["balance_minor"] == 160000  # carry + the income on day one
    assert result["series"][-1]["balance_minor"] == result["balance_projected_minor"]
    savings_off = result["safe_per_day_minor"]
    ready.patch("/settings", {"carry_over": False})
    assert ready.get("/forecast")["safe_per_day_minor"] < savings_off


def test_CO3_old_backup_imports_with_the_carry_starting_now(ready: Api) -> None:
    """Backup format 1 has no carry columns: the setting is on, from the current period."""
    _two_periods(ready)
    data = ready.client.get("/api/v1/export").content
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "manifest.json":
                content = json.dumps({**json.loads(content), "format": 1}).encode()
            if name == "settings.csv":
                rows = list(csv.DictReader(io.StringIO(content.decode())))
                text = io.StringIO()
                writer = csv.DictWriter(
                    text,
                    fieldnames=["id", "currency", "setup_completed"],
                    extrasaction="ignore",
                )
                writer.writeheader()
                writer.writerows(rows)
                content = text.getvalue().encode()
            target.writestr(name, content)
    ready.request(
        "POST",
        "/import?confirm=true",
        200,
        content=out.getvalue(),
        headers={"Content-Type": "application/zip"},
    )
    assert ready.get("/settings")["carry_over"] is True
    assert _carry(ready) == 0  # 11-25 is current at import: nothing carried into it
