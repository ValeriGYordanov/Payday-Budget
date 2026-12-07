"""Read endpoints: summary, history, breakdown, daily (§6.4, §8)."""

import datetime as dt

import pytest

from tests.addon.conftest import Api


def test_summary_shape(ready: Api) -> None:
    ready.income(200000, "2026-10-25")
    ready.expense(5000, "2026-10-26")
    summary = ready.summary()
    assert summary["period"]["name"] == "October 2026"
    assert summary["period"]["days_elapsed"] == 8  # 2026-10-25 .. 2026-11-01
    assert (summary["currency"], summary["minor_unit"]) == ("EUR", 2)
    assert [b["name"] for b in summary["budgets"]] == ["Needs", "Savings", "Wants"]
    assert set(summary["budgets"][0]) == {
        "budget_id",
        "name",
        "archived",
        "percent",
        "target_minor",
        "spent_minor",
        "remaining_minor",
        "percent_used",
        "over_target",
        "direction",
        "status",
        "on_track",
    }


def test_summary_unknown_period(ready: Api) -> None:
    ready.error("GET", "/summary?period=999", "not_found", status=404)
    ready.error("GET", "/summary?period=previous", "validation_error")


def test_summary_without_periods(api: Api) -> None:
    api.error("GET", "/summary", "not_found", status=404)


def test_history_lists_last_n_periods_oldest_first(ready: Api) -> None:
    ready.clock.today = dt.date(2027, 1, 31)
    ready.new_period("2026-11-25")
    ready.new_period("2026-12-25")
    ready.income(1000, "2026-10-25")
    ready.expense(100, "2026-11-01", budget="Needs")
    ready.income(2000, "2026-11-25")
    ready.expense(300, "2026-12-01", budget="Wants")
    ready.expense(50, "2026-12-30", budget="Savings")
    items = ready.get("/periods/history?limit=2")["items"]
    assert [i["period"]["start_date"] for i in items] == ["2026-11-25", "2026-12-25"]
    nov = items[0]
    assert (nov["income_minor"], nov["expenses_minor"]) == (2000, 300)
    wants = next(b for b in nov["budgets"] if b["name"] == "Wants")
    assert nov["carried_over_minor"] == 900  # v1.4: 1000 received - 100 spent in October
    assert (wants["target_minor"], wants["spent_minor"]) == (870, 300)  # 30% of 2000 + 900
    all_items = ready.get("/periods/history")["items"]
    assert len(all_items) == 3
    assert all_items[0]["expenses_minor"] == 100


def test_breakdown_by_category_with_budget_filter(ready: Api) -> None:
    ready.expense(500, "2026-10-26", budget="Needs", category="Food")
    ready.expense(300, "2026-10-27", budget="Wants", category="Food")
    ready.expense(900, "2026-10-27", budget="Needs", category="Housing")
    ready.income(9999, "2026-10-27")
    result = ready.get("/breakdown")
    assert result["total_minor"] == 1700
    assert [(c["name"], c["amount_minor"]) for c in result["categories"]] == [
        ("Housing", 900),
        ("Food", 800),
    ]
    needs = ready.get(f"/breakdown?budget={ready.budget_id('Needs')}")
    assert [(c["name"], c["amount_minor"]) for c in needs["categories"]] == [
        ("Housing", 900),
        ("Food", 500),
    ]


def test_daily_cumulative_spend_and_pace_length(ready: Api) -> None:
    ready.expense(100, "2026-10-25")
    ready.expense(50, "2026-10-27")
    ready.expense(25, "2026-10-27")
    ready.income(9999, "2026-10-26")
    daily = ready.get("/daily")
    assert daily["pace_length_days"] == 32  # 10-25 .. 11-25 (October: 31 + 1)
    days = daily["days"]
    assert [d["date"] for d in days][0::7] == ["2026-10-25", "2026-11-01"]
    assert len(days) == 8
    assert [d["cumulative_minor"] for d in days[:4]] == [100, 100, 175, 175]
    assert days[2]["spent_minor"] == 75


@pytest.mark.parametrize(
    ("start", "payday", "length"),
    [
        ("2027-01-08", "2027-02-08", 32),  # D1: January, 31 + 1
        ("2028-02-08", "2028-03-08", 30),  # leap February, 29 + 1
        ("2027-02-08", "2027-03-08", 29),
        ("2027-04-08", "2027-05-08", 31),
        ("2027-12-08", "2028-01-08", 32),  # across the year
        ("2027-01-31", "2027-02-28", 29),  # P1: day missing next month -> its last day
        ("2028-01-30", "2028-02-29", 31),
    ],
)
def test_PL1_PL2_pace_length_follows_the_start_month(
    api: Api, start: str, payday: str, length: int
) -> None:
    api.clock.today = dt.date.fromisoformat(start)
    api.setup(start=start)
    assert api.get("/daily")["pace_length_days"] == length
    assert api.get("/forecast")["expected_payday"] == payday


def test_PL2_length_ignores_how_long_other_periods_were(ready: Api) -> None:
    ready.clock.today = dt.date(2026, 11, 20)
    ready.new_period("2026-11-04")  # the first period lasted 10 days
    assert ready.get("/daily")["pace_length_days"] == 31  # 11-04 .. 12-04
    first = ready.period_id("2026-10-25")
    closed = ready.get(f"/daily?period={first}")
    assert closed["pace_length_days"] == 32  # its own start month, even though it closed early
    assert len(closed["days"]) == 10
