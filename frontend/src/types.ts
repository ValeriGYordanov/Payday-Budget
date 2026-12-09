/** Shapes returned by the add-on REST API (/api/v1). Money is integer minor units. */

export type Kind = "income" | "expense";
export type Frequency = "weekly" | "monthly" | "yearly";

export interface Settings {
  currency: string;
  minor_unit: number;
  setup_completed: boolean;
  /** v1.4 CO1: the balance carries into the next period. */
  carry_over: boolean;
}

export interface Currency {
  code: string;
  minor_unit: number;
}

export interface Period {
  id: number;
  name: string;
  start_date: string;
  end_date: string | null;
  is_current: boolean;
  days_elapsed: number;
  created_by_id: string | null;
  created_by_name: string | null;
  created_at: string;
}

export interface PeriodDetail extends Period {
  budgets: { budget_id: number; name: string; archived: boolean; percent: string; direction: Direction }[];
}

/** v1.2 BD1: negative = spend at most the target; positive = reach at least it. */
export type Direction = "negative" | "positive";

/** BD3 */
export type BudgetStatus = "ok" | "over" | "below" | "met";

export interface Budget {
  id: number;
  name: string;
  percent: string;
  direction: Direction;
  sort_order: number;
  archived: boolean;
  created_at: string;
}

export interface BudgetList {
  items: Budget[];
  allocated_percent: string;
  unallocated_percent: string;
}

export interface Category {
  id: number;
  name: string;
  kind: Kind;
  icon: string;
  archived: boolean;
  transaction_count: number;
}

export interface Tag {
  id: number;
  name: string;
}

export interface User {
  id: string;
  name: string | null;
}

export interface Transaction {
  id: number;
  kind: Kind;
  amount_minor: number;
  date: string;
  period_id: number | null;
  category_id: number;
  category_name: string;
  budget_id: number | null;
  budget_name: string | null;
  description: string | null;
  tags: string[];
  recurring_rule_id: number | null;
  occurrence_date: string | null;
  created_by_id: string | null;
  created_by_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

/** v1.2 §4: a reminder repeats like a recurring rule but never creates a transaction. */
export interface Reminder {
  id: number;
  name: string;
  kind: Kind;
  amount_minor: number | null;
  category_id: number | null;
  category_name: string | null;
  budget_id: number | null;
  budget_name: string | null;
  description: string | null;
  tags: string[];
  frequency: Frequency;
  interval: number;
  anchor_date: string;
  end_date: string | null;
  active: boolean;
  last_opened_date: string | null;
}

/** Transaction fields from the reminder as it is now (archived category/budget left out). */
export interface ReminderPrefill {
  kind: Kind;
  amount_minor: number | null;
  category_id: number | null;
  category_name: string | null;
  budget_id: number | null;
  budget_name: string | null;
  date: string;
  description: string | null;
  tags: string[];
}

/** v1.2 §6 (SG1, SG2): from history, for a new transaction in a category. */
export interface Suggestions {
  budget_id: number | null;
  budget_name: string | null;
  descriptions: string[];
}

/** v1.5 §4: a saving or an investment: a name and an amount edited by hand. */
export type HoldingKind = "saving" | "investing";

export interface Holding {
  id: number;
  kind: HoldingKind;
  name: string;
  amount_minor: number;
  note: string | null;
  updated_at: string;
}

export interface HoldingList {
  items: Holding[];
  totals: { saving_minor: number; investing_minor: number; total_minor: number };
}

/** v1.5 §3: money you took (you owe) or gave (owed to you). */
export type LoanDirection = "taken" | "given";
export type Repayment = "monthly" | "one_time";

export interface Loan {
  id: number;
  direction: LoanDirection;
  name: string;
  amount_minor: number;
  repaid_minor: number;
  start_date: string;
  repayment: Repayment;
  payment_minor: number | null;
  end_date: string | null;
  due_date: string | null;
  category_id: number | null;
  category_name: string | null;
  budget_id: number | null;
  budget_name: string | null;
  note: string | null;
  active: boolean;
  paid_minor: number;
  remaining_minor: number;
  next_due: string | null;
}

export interface LoanPayment {
  id: number;
  loan_id: number;
  loan_name: string;
  direction: LoanDirection;
  due_date: string | null;
  status: "open" | "paid" | "received" | "skipped";
  amount_minor: number | null;
  paid_date: string | null;
  transaction_id: number | null;
  notified_at: string | null;
  /** For an open payment: taken = the expense to record, given = {amount_minor, date}. */
  prefill: ({ amount_minor: number; date: string } & Partial<ReminderPrefill>) | null;
}

/** v1.3 forecast for the current period (F1-F9). */
export interface ForecastBudget {
  budget_id: number;
  name: string;
  direction: Direction;
  target_minor: number;
  spent_minor: number;
  known_minor: number;
  flexible_minor: number;
  projected_spent_minor: number;
  projected_status: BudgetStatus;
}

export interface UpcomingItem {
  date: string;
  name: string;
  kind: Kind;
  amount_minor: number | null;
  budget_id: number | null;
  budget_name: string | null;
  source: "recurring" | "reminder" | "loan";
  due: boolean;
  estimated: boolean;
}

export interface Forecast extends Settings {
  period: Period;
  expected_payday: string;
  overdue: boolean;
  days_left: number;
  basis: { periods: number; days: number };
  income: { so_far_minor: number; known_minor: number; projected_minor: number; carried_minor: number };
  expenses: { so_far_minor: number; known_minor: number; flexible_minor: number; projected_minor: number };
  balance_projected_minor: number;
  safe_per_day_minor: number;
  budgets: ForecastBudget[];
  series: { date: string; balance_minor: number; projected: boolean; items: number }[];
  upcoming: UpcomingItem[];
}

export interface ReminderOccurrence {
  id: number;
  reminder_id: number;
  name: string;
  due_date: string;
  status: "open" | "recorded" | "dismissed";
  transaction_id: number | null;
  notified_at: string | null;
  closed_at: string | null;
  prefill: ReminderPrefill;
}

export interface RecurringRule {
  id: number;
  kind: Kind;
  amount_minor: number;
  category_id: number;
  category_name: string | null;
  budget_id: number | null;
  budget_name: string | null;
  description: string | null;
  tags: string[];
  frequency: Frequency;
  interval: number;
  anchor_date: string;
  end_date: string | null;
  active: boolean;
  last_generated_date: string | null;
}

export interface BudgetRow {
  budget_id: number;
  name: string;
  archived: boolean;
  percent: string;
  target_minor: number;
  spent_minor: number;
  remaining_minor: number;
  percent_used: string | null;
  over_target: boolean;
  direction: Direction;
  status: BudgetStatus;
  on_track: boolean;
}

export interface Summary extends Settings {
  period: Period;
  income_minor: number;
  expenses_minor: number;
  /** v1.4: brought in from earlier periods; part of the balance and the targets. */
  carried_over_minor: number;
  balance_minor: number;
  unallocated: { percent: string; amount_minor: number };
  budgets: BudgetRow[];
}

export interface HistoryItem {
  period: Period;
  income_minor: number;
  expenses_minor: number;
  carried_over_minor: number;
  budgets: {
    budget_id: number;
    name: string;
    target_minor: number;
    spent_minor: number;
    direction: Direction;
    status: BudgetStatus;
  }[];
}

export interface Breakdown {
  period: Period;
  budget_id: number | null;
  total_minor: number;
  categories: { category_id: number; name: string; icon: string; amount_minor: number }[];
}

export interface Daily {
  period: Period;
  pace_length_days: number;
  days: { date: string; spent_minor: number; cumulative_minor: number }[];
}
