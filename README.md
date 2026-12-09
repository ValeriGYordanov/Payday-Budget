# Payday Budget

Budgeting for Home Assistant where the budgeting month (**period**) starts when
you get paid, not on the 1st of the month. Budgets are a percentage of the
income you actually received in that period.

It has two parts:

| Part | What it does |
|---|---|
| **App (add-on)** | Stores everything (SQLite), runs recurring transactions, and gives you the full UI in the Home Assistant sidebar. |
| **Integration (HACS)** | Sensors, binary sensors, a "start new period" button, actions for transactions and categories, and four dashboard cards. |

Requires Home Assistant OS or Supervised (for the app) and Home Assistant 2026.10 or newer.

## Install

### 1. The app

[![Add repository](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FValeriGYordanov%2FPayday-Budget)

Or: **Settings → Apps → App store → ⋮ → Repositories**, add
`https://github.com/ValeriGYordanov/Payday-Budget`, then install **Payday Budget**
and start it. Open **Budget** in the sidebar and follow the setup wizard.

### 2. The integration

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ValeriGYordanov&repository=Payday-Budget&category=integration)

Or: **HACS → ⋮ → Custom repositories**, add
`https://github.com/ValeriGYordanov/Payday-Budget` as an **Integration**, then
download **Payday Budget** and restart Home Assistant.

Home Assistant then discovers the app: **Settings → Devices & services →
Discovered → Payday Budget → Add**. If it is not discovered, add the integration
manually with the app's host name (on the app's info page), port `8099` and the
token from **Budget → Settings → Integration token**.

## How it works

- A **period** runs from its start date to the day before the next period's
  start. The newest period is open-ended. Transactions belong to the period
  their date falls in; periods are never stored on transactions.
- New periods start only when you say so (button, action or UI), never
  automatically. Income that arrives before you press the button belongs to
  the previous period.
- Each period keeps a **snapshot** of the budget percentages. Editing a budget
  changes the current period and future ones; past periods stay as they were.
- **Carry-over** (on by default, switch in the app's Settings): what is left
  over, or overspent, at the end of a period moves into the next one.
- **Target** = (period income + carried over) × budget %, never below 0.
  **Remaining** = target − spent (can be negative). **Balance** = income +
  carried over − expenses. Unallocated = what is not assigned to any budget.
- A budget is **negative** (spend at most its share; going over is bad, e.g.
  Needs) or **positive** (reach at least its share; going over is good, e.g.
  Savings). Bars show over (red), below target (amber) and met (green).
- **Reminders** repeat like recurring transactions but don't create anything:
  on the due date they ask you to record the transaction (e.g. an electricity
  bill whose amount changes) or to ignore it. They show as a banner in the app,
  a Home Assistant notification and, optionally, a push to your phone.
- **Loans**: money you owe (taken) and money you lent (given), each repaid
  monthly (with an end date) or in one payment on a due date. Payments become
  due on the loan's start day each month and show as a banner, a Home Assistant
  notification and, optionally, a push. Paying a taken loan's payment records an
  expense in the budget you chose; the loan amount itself is never income or an
  expense. A given loan is tracked on its own: what you receive back only
  reduces what is owed. Payments of taken loans count in the forecast.
- **Investing and Saving**: a plain list of what you have saved or invested, a
  name and an amount that you change by hand. It never affects your budgets,
  balance or forecast.
- **Backup**: Settings → Backup exports everything to a zip, and restores it
  (also from the setup wizard on a new install). Restoring replaces all data.
- **Forecast** for the current period: the next payday is expected on the same
  day next month (or that month's last day), and the spending pace line runs to
  that day. Until then it adds what is known
  (recurring transactions, reminders) and the flexible spending of your last 3
  periods, and shows the projected balance, how much is safe to spend per day
  (after what savings still need), each budget's outlook and what is coming up.
- Money is stored as integer minor units (cents); there are no floats anywhere.

## Entities

All on one device, **Payday Budget**.

| Entity | State |
|---|---|
| `sensor.payday_budget_period` | Period name; attributes `start_date`, `days_elapsed`, `period_id` |
| `sensor.payday_budget_period_start` | Start date |
| `sensor.payday_budget_income` / `_expenses` / `_balance` | Amounts in your currency; income is money received, balance includes what was carried over |
| `sensor.payday_budget_carried_over` | Brought in from earlier periods (negative if overspent) |
| `sensor.payday_budget_unallocated` | Amount; attribute `percent` |
| `sensor.payday_budget_<budget>_target` / `_spent` / `_remaining` | Amounts per budget |
| `sensor.payday_budget_<budget>_used` | % of the target used (unavailable when the target is 0) |
| `binary_sensor.payday_budget_<budget>_over_target` | On when spent > target |
| `binary_sensor.payday_budget_<budget>_on_track` | On when a negative budget is within its target or a positive one has reached it; attributes `direction`, `status` |
| `sensor.payday_budget_history` | Number of periods; attribute `history` with the last 12 |
| `sensor.payday_budget_recent_transactions` | Transactions in the current period; attribute `transactions` with the newest 10 |
| `sensor.payday_budget_categories` | Active categories; attribute `categories` with all of them, archived ones included |
| `sensor.payday_budget_budgets` | Active budgets; attribute `budgets` with all of them (incl. `direction`), archived ones included |
| `sensor.payday_budget_reminders` | Due reminders; attribute `reminders` (`id`, `name`, `due_date`, `amount` or null…) |
| `sensor.payday_budget_loans_taken` / `_loans_given` | What you still owe / what is still owed to you; attribute `loans` |
| `sensor.payday_budget_loan_payments_due` | Due loan payments, both directions; attribute `payments` (`id`, `loan`, `direction`, `due_date`, `amount` or null…) |
| `sensor.payday_budget_savings_total` / `_investing_total` | Totals of your saving and investing entries; attribute `entries` |
| `sensor.payday_budget_projected_balance` | Projected balance at the next payday; attributes `projected_income`, `projected_expenses`, `overdue` |
| `sensor.payday_budget_safe_per_day` | Safe to spend per day until the next payday |
| `sensor.payday_budget_expected_payday` | Expected next payday (date); attributes `days_left`, `overdue` |
| `sensor.payday_budget_upcoming` | Recurring transactions and reminders before the next payday; attribute `items` |
| `sensor.payday_budget_<budget>_projected` | Projected spent by the next payday; attributes `projected_status`, `target` |
| `button.payday_budget_start_new_period` | Starts a period dated today |

Amount sensors have no `state_class`: Home Assistant's long-term statistics are
calendar-based and don't fit periods. The list attributes are not recorded.

A transaction in `transactions` (and in `list_transactions`):

```yaml
id: 42
date: "2026-11-02"
kind: expense
amount: "25.50"        # exact decimal string
currency: EUR
category: Food
category_id: 4
budget: Needs          # null for incomes
budget_id: 1
description: Lidl
tags: [groceries]
created_by: Valeri     # null for automations and recurring transactions
recurring: false
```

## Actions

```yaml
action: payday_budget.add_transaction
data:
  kind: expense          # or income
  amount: 12.50          # in your currency, e.g. euros
  category: Food         # name or id
  budget: Needs          # name or id; expenses only
  date: "2026-11-02"     # optional, defaults to today
  description: Lidl      # optional
  tags: [groceries]      # optional
```

| Action | Fields | Returns |
|---|---|---|
| `payday_budget.add_transaction` | as above | `{id}` |
| `payday_budget.update_transaction` | `id` + any field above | `{id}` |
| `payday_budget.delete_transaction` | `id` | — |
| `payday_budget.start_period` | `date`, `name` (both optional) | `{id, name}` |
| `payday_budget.get_summary` | `period`: `current` (default), `previous` or an id | income, expenses, budgets… |
| `payday_budget.list_transactions` | `period`, `date_from`, `date_to`, `kind`, `category`, `budget`, `tag`, `user`, `search`, `limit` (1–500, default 100), `offset` — all optional | `{total, limit, offset, items}` |
| `payday_budget.add_category` | `name`, `kind`, `icon` (default `mdi:tag`) | `{id}` |
| `payday_budget.update_category` | `category`, then any of `kind`, `name`, `icon`, `archived` | `{id}` |
| `payday_budget.delete_category` | `category`, `kind` (when the name exists in both kinds) | — |
| `payday_budget.record_reminder` | `occurrence` (an `id` from the reminders sensor), then any of `amount`, `category`, `budget`, `date`, `description`, `tags`; the rest comes from the reminder | `{transaction_id}` |
| `payday_budget.dismiss_reminder` | `occurrence` | — |
| `payday_budget.get_forecast` | — | projected balance, safe per day, expected payday, budgets, upcoming… |

```yaml
action: payday_budget.list_transactions
data:
  period: current
  kind: expense
  category: Food
  search: lidl
response_variable: result   # result.items, result.total
```

Names match case-insensitively. A name that matches more than one category,
budget or tag is an error; give `kind` (categories) or use the id. In
`update_category`, `kind` picks the category when its name exists in both kinds;
otherwise it changes the category's kind (only while it has no transactions).
A category with transactions cannot be deleted; archive it instead.

Rule violations raise an error that starts with the rule ID, e.g.
`P6: Transactions before the first period are not allowed`.

### Reminder notifications

Each due reminder shows a Home Assistant notification until it is recorded or
ignored. To also get a push on your phone: **Settings → Devices & services →
Payday Budget → Configure**, and pick your `mobile_app_…` notify service. Each
reminder is pushed once, when it becomes due (just after midnight for
scheduled ones), with a link to the app.

## Dashboard cards

The integration serves the cards itself; no extra resource to add.

```yaml
type: custom:payday-budget-progress-card   # target vs spent per budget
period: current                            # current | previous | id
budget: Needs                              # optional: one budget only
---
type: custom:payday-budget-periods-card    # income vs expenses per period
limit: 12
stacked: true                              # stack expenses by budget
---
type: custom:payday-budget-category-card   # spending by category
period: previous
budget: Wants                              # optional
---
type: custom:payday-budget-pace-card       # cumulative spend vs target pace
period: current
---
type: custom:payday-budget-forecast-card   # projected balance, safe per day, payday + chart
---
type: custom:payday-budget-upcoming-card   # what is due before the next payday
limit: 5                                   # optional
```

Every card also accepts `title`. The progress card also takes `forecast: true`:
a marker on each bar shows the budget's projected spent by the next payday.

## Development

| Part | Location | Stack |
|---|---|---|
| App backend | `payday_budget/app` | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Integration | `custom_components/payday_budget` | Home Assistant 2026.10 (Python 3.14) |
| UI and cards | `frontend/` | TypeScript, Lit, Vite, Chart.js |

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
python3.14 -m venv .venv-ha && .venv-ha/bin/pip install -r requirements-ha.txt
npm --prefix frontend ci
```

Checks (the same as CI):

```bash
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/mypy payday_budget/app payday_budget/migrations tests/addon
.venv/bin/pytest
.venv-ha/bin/mypy --config-file tests/integration/mypy.ini
.venv-ha/bin/pytest -c tests/integration/pytest.ini tests/integration
npm --prefix frontend run build && npm --prefix frontend run lint && npm --prefix frontend test
```

`npm run build` writes the app UI to `payday_budget/app/static` and the cards to
`custom_components/payday_budget/www`. Both are committed; CI fails if they are
out of date.

For local runs, `.claude/launch.json` starts the backend (`backend`), the UI dev
server (`frontend`) and a local Home Assistant (`ha`).

## License

[MIT](LICENSE)
