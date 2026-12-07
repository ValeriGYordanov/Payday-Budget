# Payday Budget — Specification v1.4: Pace length and carry-over

> Status: **complete**, 2026-12-08. 1.4.0 released; M28 dashboards verified on the Green.
> Approved 2026-12-07; all decisions in §9 confirmed (P1–P5 accepted as proposed).
> Extends `SPEC.md` (v1) and `SPEC-1.1.md` to `SPEC-1.3.md`; everything there still applies
> unless changed here. Target version: **1.4.0** for the app and the integration.

## 1. Goal

| Change | Why |
|---|---|
| Pace length follows the calendar month (§3) | The average of the last 3 periods gives a wrong line after a short or long period. |
| Balance carry-over (§4) | Money left over, or overspent, belongs to the next period. |

## 2. Scope

| In scope | Out of scope |
|---|---|
| Pace line and expected payday from the period's start month | Choosing an end date per period; a custom length setting |
| Carrying the period balance forward, with an on/off setting in the app | Per-budget rollover (envelopes) |
| Showing the carried amount in the app, integration and dashboards | Changing the setting from Home Assistant |

## 3. Pace length

Replaces `SPEC.md` §8's pace length and `SPEC-1.3.md` D1 / F1 ("average of the last 3 periods").

- **PL1** A period's **expected payday** is the same day of the month after its start date; if
  that day doesn't exist, the month's last day (as R1 does for recurring rules) (P1).
- **PL2** The **pace length** is the number of days from the start date to the expected payday,
  counting both: 8 January → 8 February = 32 days (31 + 1); 8 February in a leap year →
  8 March = 30 days.
- **PL3** The pace line rises from the period start to the total budget target on the expected
  payday, then stays flat. A next period that starts earlier changes nothing.
- **PL4** The forecast uses the same expected payday (F1): days left are the days after today
  and before it; if it is today or past, the period is overdue and the payday is tomorrow.
- Unchanged: flexible spending is still projected from the last 3 closed periods (F4).

## 4. Carry-over

### 4.1 Rules

- **CO1** A setting **Carry balance to the next period**, on by default.
- **CO2** A period's **carried over** amount is the previous period's balance, which includes
  what was carried into it. Equivalently: income − expenses of all transactions from the
  carry start date up to the day before this period starts.
- **CO3** The **carry start date** is the start of the period that is current when the update is
  installed (on a new install: the first period). Periods starting after it receive a carry;
  that period and older ones receive none.
- **CO4** Nothing is stored per period and no transaction is created: the amount is calculated,
  so editing an old transaction changes the carry of every later period.
- **CO5** Targets use **income + carried over**: a positive carry grows every target, a negative
  one shrinks them (B2 becomes `target = max(0, income + carried) × percent`) (P2).
- **CO6** **Balance** = income + carried over − expenses. **Unallocated** uses the same base
  as the targets.
- **CO7** **Income** keeps meaning money received in the period; the carry is its own figure
  (`carried_over`), so totals across periods don't count money twice (P3).
- **CO8** With the setting off, no period has a carry. Turning it on again sets the carry start
  date to the current period (as CO3) (P4).
- **CO9** The forecast includes the carry: projected income (F5) for targets and balance =
  income + carried over + known income; safe per day (F8) follows.

Savings are logged as expenses (B7), so money already saved is not carried over.

### 4.2 Data

- `settings.carry_over` (boolean, default true) and `settings.carry_from` (date, null = from the
  first period). One migration (`0003`), which sets `carry_from` to the current period's start.

## 5. App

- **API**: `/settings` returns and updates `carry_over`. `/summary` and each `/periods/history`
  item gain `carried_over_minor`; `/forecast` gains `income.carried_minor`.
- **UI**: Settings gets the switch with one line of explanation. The dashboard totals show
  **Carried over** when it isn't zero.
- **Backup**: format **2** (`settings.csv` gains both columns). A format-1 backup still
  imports: the setting is on and the carry starts at the current period (EX5).

## 6. Integration

| Entity / API | Change |
|---|---|
| `sensor.payday_budget_carried_over` | new, monetary |
| `sensor.payday_budget_balance`, `_unallocated`, `_<budget>_target` / `_remaining` / `_used` | follow CO5, CO6 |
| `sensor.payday_budget_income` | unchanged (CO7) |
| `sensor.payday_budget_history` items, `get_summary` | gain `carried_over` |
| `get_forecast` | gains `income.carried` |

## 7. Non-functional

- Performance targets of `SPEC.md` §9 hold; the carry is one SQL aggregate.
- Every rule ID (PL1–PL4, CO1–CO9) has ≥ 1 automated test with the ID in its name.
- No new dependencies; CI as before.

## 8. Milestones

1. **M24 Pace length** — §3 in the app, tests.
2. **M25 Carry-over (app)** — §4–§5: migration, rules, API, UI, backup format 2.
3. **M26 Integration** — §6, tests including an end-to-end run.
4. **M27 Release** — README, changelog, version 1.4.0, CI green, release, image.
5. **M28 HA dashboards** — "Пренесени" on `finance`, `finance-budget` and `finance-stats` (P5).

## 9. Decisions

### Confirmed (2026-12-07)

| ID | Decision |
|---|---|
| D1 | Pace length = days in the start month + 1 (January: 32 days). |
| D2 | The expected payday is the same day next month; the forecast uses it too. |
| D3 | The period balance is carried over, not each budget's remainder. |
| D4 | A positive carry counts as income for the targets; a negative one reduces it. |
| D5 | On/off switch in the app's Settings, on by default. |
| D6 | Carrying starts from the period current at the update; history stays as it was. |

### Proposals (accepted 2026-12-07)

| ID | Question | Decision |
|---|---|---|
| P1 | Start days that don't exist next month (29–31) | Use the month's last day: 31 January → 28 February (29 days), instead of spilling into March |
| P2 | Negative carry larger than the income so far | Targets stop at 0; the balance stays negative |
| P3 | Does the "Income" figure include the carry? | No: income stays money received; "Carried over" is shown next to it. Targets and balance include it |
| P4 | Switching the setting off, then on | Off removes carry everywhere; on again starts from the current period |
| P5 | M28 dashboard scope | A "Пренесени" tile on the three views; exact placement agreed at M28 |
