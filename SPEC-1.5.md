# Payday Budget — Specification v1.5: Loans, and Investing and Saving

> Status: **approved**, 2026-12-09. All decisions in §8 and §9 confirmed (P1–P9 accepted as proposed).
> Extends `SPEC.md` (v1) and `SPEC-1.1.md` to `SPEC-1.4.md`; everything there still applies
> unless changed here. Target version: **1.5.0** for the app and the integration.

## 1. Goal

| Feature | Why |
|---|---|
| Loans (§3) | Track money you owe and money you lent, with its schedule, and have loan payments show up in your spending. |
| Investing and Saving (§4) | A plain list of what you have saved or invested, to see it in one place. |

## 2. Scope

| In scope | Out of scope |
|---|---|
| Loans taken and given: dates, monthly payments or one payment on a due date | Interest, fees, amortisation tables, interest-rate maths |
| Due payments with Paid / Received / Skip, extra payments | Loan amounts as income or expense (see D1, D2) |
| Taken-loan payments as budget expenses, and in the forecast | Foreign currencies, joint loans, documents |
| Savings and investments as named amounts, edited by hand | Yield, recurring deposits, history over time, price feeds, net worth |
| Sensors in Home Assistant, backup | Actions or editing from Home Assistant (P6) |

## 3. Loans

### 3.1 Data

| Table | Fields |
|---|---|
| `loans` | `id`, `direction` (`taken`\|`given`), `name` (≤ 100; the bank or the person), `amount_minor` > 0, `repaid_minor` ≥ 0 and ≤ `amount_minor` (already repaid before using the app), `start_date`, `repayment` (`monthly`\|`one_time`), `payment_minor` NULL (monthly), `end_date` NULL (monthly: the last payment date), `due_date` NULL (one-time), `category_id` NULL, `budget_id` NULL (taken loans only), `note` NULL (≤ 500), `active`, `last_opened_date` NULL, `created_at` |
| `loan_payments` | `id`, `loan_id`, `due_date` NULL (NULL for an extra payment), `status` (`open`\|`paid`\|`received`\|`skipped`), `amount_minor` NULL until recorded, `paid_date` NULL, `transaction_id` NULL (taken loans), `notified_at` NULL, `created_at` — UNIQUE (`loan_id`, `due_date`) |

### 3.2 Rules

- **LN1** A loan needs `direction`, `name`, `amount`, `start_date` and `repayment`. Monthly: also
  `payment` > 0 and `end_date`. One-time: also `due_date`. A taken loan also needs a `category`
  (expense) and a `budget`, which its payments are recorded in (T2, B6); a given loan has neither.
- **LN2** Due dates. Monthly: the start day of each month, from one month after `start_date` to
  `end_date`, clamped to a month's last day (R1) (P1). One-time: `due_date`, which is also the
  loan's end (P2). `end_date` / `due_date` is after `start_date`.
- **LN3** The scheduler (R2: on start and daily at 00:05) opens a `loan_payments` row (`open`) for
  each due date up to today, from `last_opened_date + 1`; idempotent via the UNIQUE key. A new loan
  opens only its latest due date (as RM2, D11), because earlier months are covered by `repaid`
  (P4). Taken-loan due dates before the first period are skipped (P6 of v1, as D12). An open
  payment stays open until someone acts on it.
- **LN4** Paying a **taken** loan's payment records an **expense** (T1–T4) in the loan's budget
  and category: amount defaults to the loan's payment (one-time: what is left), date to the due
  date; both can be changed. The payment becomes `paid` with its `transaction_id`. The loan's
  amount is never a transaction.
- **LN5** Receiving a **given** loan's payment records the amount and date on the loan only: no
  transaction and no income (D2). The payment becomes `received`.
- **LN6** **Skip** closes a due payment without recording anything (`skipped`). Closed payments
  never reopen; deleting the transaction does not reopen them (as RM4).
- **LN7** An **extra payment** (no due date) can be added to any loan at any time, with the same
  recording as LN4 / LN5; its amount must be given.
- **LN8** **Remaining** = max(0, `amount` − `repaid` − recorded payments). A loan becomes
  inactive when nothing remains (P7); an inactive loan opens no more payments, and can be
  reopened by editing it.
- **LN9** Archived categories and budgets are not used for a new transaction (C2, B4): when
  recording a taken-loan payment they come up empty and must be chosen (as RM6).
- **LN10** Deleting a loan deletes its payments; transactions already recorded stay.
- **LN11** Forecast (F2): scheduled payments of **taken** loans before the expected payday, and
  open ones, count as known expense items in the loan's budget (listed in Upcoming with source
  `loan`). Given loans are not counted (D2).

### 3.3 App

- **API**: CRUD `/loans`; `GET /loans/payments?status=open`;
  `POST /loans/{id}/payments` (extra payment);
  `POST /loans/payments/{id}/record` (taken: a transaction body with the loan's defaults; given:
  `{amount, date}`); `POST /loans/payments/{id}/skip`; `POST /loans/payments/{id}/notified`.
  `/loans` items carry `remaining_minor`, `paid_minor` and `next_due` (date or null).
- **UI**: a **Loans** page: totals (*You owe*, *Owed to you*), then loans grouped by direction with
  remaining, next due date and a progress bar; add / edit dialog (fields of LN1 with only the
  relevant ones shown); a loan's payments with *Paid* / *Received* / *Skip* and *Add payment*.
  Due payments also appear in the banner of reminders (P3).
- **Backup**: format 3 (§5).

### 3.4 Integration

| Entity | State |
|---|---|
| `sensor.payday_budget_loans_taken` | remaining total you owe (monetary); attribute `loans` (unrecorded) |
| `sensor.payday_budget_loans_given` | remaining total owed to you (monetary); attribute `loans` (unrecorded) |
| `sensor.payday_budget_loan_payments_due` | number of open due payments; attribute `payments` (unrecorded) |

Money in attributes as exact decimal strings. Due loan payments get the same HA notification and
push as reminders (RM7, P3). No actions in this version (P6).

## 4. Investing and Saving

### 4.1 Data

`holdings`: `id`, `kind` (`saving`\|`investing`), `name` (≤ 100), `amount_minor` ≥ 0, `note` NULL
(≤ 500), `updated_at`. Nothing else: no yield, recurring deposit, history or link to the budget.

### 4.2 Rules

- **SV1** An entry has a `kind`, a `name` and an `amount` (integer minor units, ≥ 0, in the
  install currency; K2 relabels it with the rest).
- **SV2** Entries are added, edited and deleted freely. Changing an amount only overwrites it.
- **SV3** Totals: saving, investing and overall; nothing is stored, they are summed on request.
- **SV4** Entries are never transactions and never affect budgets, balance, carry-over or the
  forecast (D3).

### 4.3 App and integration

- **API**: CRUD `/holdings`; `GET /holdings` also returns the totals.
- **UI**: an **Investing and Saving** page: totals on top, then two lists (*Saving*, *Investing*)
  with name, amount and note; add / edit dialog with name, type, amount and note.
- **Entities**: `sensor.payday_budget_savings_total` and `sensor.payday_budget_investing_total`
  (monetary), each with an unrecorded attribute `entries`.

## 5. Backup

Format **3**: `loans.csv`, `loan_payments.csv` and `holdings.csv` are added. Backups of format 1
and 2 import with these tables empty (EX5). Percent and money columns as before (§5.1 of v1.2).

## 6. Non-functional

- Performance targets of `SPEC.md` §9 hold. One migration (`0004`); no new dependencies.
- Every rule ID (LN1–LN11, SV1–SV4) has ≥ 1 automated test with the ID in its name.
- Strings in `strings.json` / `translations/en.json` for the new entities; CI as before.

## 7. Milestones

1. **M29 Loans (app)** — §3.1–§3.3: migration, rules, scheduler, API, UI, forecast (LN11).
2. **M30 Investing and Saving (app)** — §4 and the backup format 3 (§5).
3. **M31 Integration** — §3.4 and §4.3: sensors, notifications for due loan payments, tests
   including an end-to-end run.
4. **M32 Release** — README, changelog, version 1.5.0, CI green, release published, image built.
5. **M33 HA dashboards** — loans and savings on the user's views (P9).

## 8. Decisions

### Confirmed (2026-12-09)

| ID | Decision |
|---|---|
| D1 | A taken loan's payment becomes an expense in a budget when marked paid. The loan amount itself is not income. |
| D2 | A given loan is tracked separately: repayments reduce what is owed, with no income and no transaction. |
| D3 | An Investing and Saving entry is a name and an amount (plus its type and a note), edited by hand. |
| D4 | Loans and Investing and Saving ship together in 1.5.0. |
| D5 | Version 1: no interest, yield or recurring deposits. |
| D6 | Both loan directions support a monthly payment or one payment on a due date, with start and end dates. |

## 9. Proposals (accepted 2026-12-09)

| ID | Question | Decision |
|---|---|---|
| P1 | First monthly payment | One month after `start_date`; then monthly to `end_date` |
| P2 | One-time loans | The due date is the end of the loan; one payment of what is left |
| P3 | Due loan payments in the banner and HA notifications | Yes, both directions, like reminders |
| P4 | A loan that started before you used the app | An "Already repaid" amount (default 0); a new loan opens only its latest due date |
| P5 | Taken loans need a budget and category on the loan | Yes, chosen when adding the loan |
| P6 | Home Assistant in this version | Sensors only; recording and editing happen in the app |
| P7 | When a loan is finished | It turns inactive automatically when nothing remains, and can be reopened |
| P8 | Names of the two pages | "Loans" and "Investing and Saving" |
| P9 | M33 dashboard scope | Totals and due payments on `finance`; agreed after M31 |
