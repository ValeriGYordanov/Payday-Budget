"""v1.5 §4 Investing and Saving (SPEC-1.5 SV1-SV4, D3)."""

from typing import Any

import pytest

from tests.addon.conftest import Api


def _add(api: Api, expect: int = 201, **fields: Any) -> Any:
    body = {"kind": "saving", "name": "Emergency fund", "amount_minor": 500000, **fields}
    return api.request("POST", "/holdings", expect, json=body)


def test_SV1_an_entry_has_a_kind_a_name_and_an_amount(ready: Api) -> None:
    entry = _add(ready, note="  six months  ")
    assert (entry["kind"], entry["name"], entry["amount_minor"], entry["note"]) == (
        "saving",
        "Emergency fund",
        500000,
        "six months",
    )
    assert _add(ready, name="Cash", amount_minor=0)["amount_minor"] == 0  # 0 is fine
    for fields in ({"kind": "bonds"}, {"name": "  "}, {"amount_minor": -1}, {"amount_minor": None}):
        body = _add(ready, 422, **fields)
        assert body["code"] in ("SV1", "validation_error"), fields
    assert _add(ready, 422, kind="gold")["code"] == "validation_error"
    ready.error(
        "POST", "/holdings", "SV1", json={"kind": "saving", "name": "X", "amount_minor": -5}
    )
    ready.error("POST", "/holdings", "SV1", json={"kind": "saving", "name": " ", "amount_minor": 1})


@pytest.mark.parametrize("amount", [1.5, "100"])
def test_SV1_money_is_a_whole_number_of_minor_units_no_floats(ready: Api, amount: object) -> None:
    ready.error(
        "POST",
        "/holdings",
        "validation_error",
        json={"kind": "saving", "name": "X", "amount_minor": amount},
    )


def test_SV2_entries_are_added_edited_and_deleted_freely(ready: Api) -> None:
    entry = _add(ready)
    updated = ready.patch(f"/holdings/{entry['id']}", {"amount_minor": 650000})
    assert (updated["amount_minor"], updated["name"]) == (650000, "Emergency fund")  # overwritten
    renamed = ready.patch(
        f"/holdings/{entry['id']}", {"name": "Safety net", "kind": "investing", "note": None}
    )
    assert (renamed["name"], renamed["kind"], renamed["note"]) == ("Safety net", "investing", None)
    ready.error("PATCH", f"/holdings/{entry['id']}", "SV1", json={"amount_minor": -1})
    ready.delete(f"/holdings/{entry['id']}")
    ready.get(f"/holdings/{entry['id']}", expect=404)
    assert ready.get("/holdings")["items"] == []


def test_SV3_totals_are_summed_on_request(ready: Api) -> None:
    assert ready.get("/holdings")["totals"] == {
        "saving_minor": 0,
        "investing_minor": 0,
        "total_minor": 0,
    }
    _add(ready)
    _add(ready, name="Holiday", amount_minor=30000)
    etf = _add(ready, kind="investing", name="ETF", amount_minor=120000)
    listing = ready.get("/holdings")
    assert listing["totals"] == {
        "saving_minor": 530000,
        "investing_minor": 120000,
        "total_minor": 650000,
    }
    assert [i["name"] for i in listing["items"]] == [
        "Emergency fund",
        "Holiday",
        "ETF",
    ]  # saving first
    ready.patch(f"/holdings/{etf['id']}", {"amount_minor": 100000})
    assert ready.get("/holdings")["totals"]["total_minor"] == 630000


def test_SV4_entries_never_touch_budgets_balance_carry_or_forecast(ready: Api) -> None:
    ready.income(100000, "2026-10-25")
    before = (ready.summary(), ready.get("/forecast"), ready.get("/transactions")["total"])
    _add(ready)
    _add(ready, kind="investing", name="ETF", amount_minor=999999)
    after = (ready.summary(), ready.get("/forecast"), ready.get("/transactions")["total"])
    assert after == before
