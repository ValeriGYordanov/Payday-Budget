import { css, html, nothing } from "lit";
import { ApiError, api } from "../api";
import { confirmAction } from "../components/pb-dialog";
import "../components/pb-dialog";
import "../components/pb-icon";
import "../components/pb-loan-payments";
import { formatDate, todayIso } from "../dates";
import { t } from "../i18n";
import { UI_DELETE, UI_EDIT } from "../icons";
import { type CurrencyInfo, amountInputValue, formatMoney, parseAmount } from "../money";
import { PageElement, errorMessage } from "../page";
import { shared } from "../styles";
import type { BudgetList, Category, Loan, LoanDirection, LoanPayment, Repayment } from "../types";
import { define } from "../define";

interface Draft {
  id: number | null;
  direction: LoanDirection;
  name: string;
  amount: string;
  repaid: string;
  start: string;
  repayment: Repayment;
  payment: string;
  end: string;
  due: string;
  categoryId: string;
  budgetId: string;
  note: string;
  active: boolean;
}

/** Loans (v1.5 §3): money you took or gave, with due payments, extra payments and history. */
export class PageLoans extends PageElement {
  static override properties = {
    ...PageElement.properties,
    _loans: { state: true },
    _due: { state: true },
    _categories: { state: true },
    _budgets: { state: true },
    _history: { state: true },
    _draft: { state: true },
    _error: { state: true },
  };
  declare _loans: Loan[];
  declare _due: LoanPayment[];
  declare _categories: Category[];
  declare _budgets: BudgetList["items"];
  declare _history: Record<number, LoanPayment[]>;
  declare _draft: Draft | null;
  declare _error: string;

  constructor() {
    super();
    this._loans = [];
    this._due = [];
    this._categories = [];
    this._budgets = [];
    this._history = {};
    this._draft = null;
    this._error = "";
  }

  static override styles = [
    shared,
    css`
      .two {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 0 12px;
      }
      .totals {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 8px;
      }
      .total {
        display: flex;
        flex-direction: column;
        gap: 2px;
      }
      .total strong {
        font-size: 1.05rem;
      }
      .track {
        height: 8px;
        border-radius: 4px;
        background: var(--pb-track);
        overflow: hidden;
        margin: 6px 0 2px;
      }
      .fill {
        height: 100%;
        background: var(--pb-primary);
      }
      details summary {
        cursor: pointer;
        padding: 4px 0;
      }
    `,
  ];

  protected async load() {
    const [loans, due, categories, budgets] = await Promise.all([
      api.get<{ items: Loan[] }>("loans"),
      api.get<{ items: LoanPayment[] }>("loans/payments?status=open"),
      api.get<{ items: Category[] }>("categories?kind=expense"),
      api.get<BudgetList>("budgets"),
    ]);
    this._loans = loans.items;
    this._due = due.items;
    this._categories = categories.items;
    this._budgets = budgets.items;
    this._history = {};
  }

  private currency(): CurrencyInfo {
    return { code: this.settings.currency, minorUnit: this.settings.minor_unit };
  }

  private edit(loan: Loan | null, direction: LoanDirection = "taken") {
    this._error = "";
    const unit = this.settings.minor_unit;
    this._draft = loan
      ? {
          id: loan.id,
          direction: loan.direction,
          name: loan.name,
          amount: amountInputValue(loan.amount_minor, unit),
          repaid: amountInputValue(loan.repaid_minor, unit),
          start: loan.start_date,
          repayment: loan.repayment,
          payment: loan.payment_minor === null ? "" : amountInputValue(loan.payment_minor, unit),
          end: loan.end_date ?? "",
          due: loan.due_date ?? "",
          categoryId: loan.category_id === null ? "" : String(loan.category_id),
          budgetId: loan.budget_id === null ? "" : String(loan.budget_id),
          note: loan.note ?? "",
          active: loan.active,
        }
      : {
          id: null,
          direction,
          name: "",
          amount: "",
          repaid: "0",
          start: todayIso(),
          repayment: "monthly",
          payment: "",
          end: "",
          due: "",
          categoryId: "",
          budgetId: "",
          note: "",
          active: true,
        };
  }

  private patch(changes: Partial<Draft>) {
    if (this._draft) this._draft = { ...this._draft, ...changes };
  }

  private money(text: string): number | null {
    return text.trim() ? parseAmount(text, this.settings.minor_unit) : null;
  }

  private async save(e: Event) {
    e.preventDefault();
    const d = this._draft;
    if (!d) return;
    const amount = this.money(d.amount);
    const repaid = this.money(d.repaid) ?? 0;
    const payment = this.money(d.payment);
    if (amount === null || amount <= 0 || (d.repayment === "monthly" && (payment === null || payment <= 0))) {
      this._error = t("tx.amount_invalid", { digits: this.settings.minor_unit });
      return;
    }
    const monthly = d.repayment === "monthly";
    const taken = d.direction === "taken";
    const body = {
      direction: d.direction,
      name: d.name.trim(),
      amount_minor: amount,
      repaid_minor: repaid,
      start_date: d.start || null,
      repayment: d.repayment,
      payment_minor: monthly ? payment : null,
      end_date: monthly ? d.end || null : null,
      due_date: monthly ? null : d.due || null,
      category_id: taken && d.categoryId ? Number(d.categoryId) : null,
      budget_id: taken && d.budgetId ? Number(d.budgetId) : null,
      note: d.note.trim() || null,
      active: d.active,
    };
    try {
      if (d.id === null) await api.post("loans", body);
      else await api.patch(`loans/${d.id}`, body);
      this._draft = null;
      this.changed();
    } catch (err) {
      this._error = err instanceof ApiError ? err.message : errorMessage(err);
    }
  }

  private async deleteItem(loan: Loan) {
    if (await confirmAction(t("common.confirm_delete", { name: loan.name }), t("common.delete"))) {
      if (await this.write(() => api.delete(`loans/${loan.id}`))) this._draft = null;
    }
  }

  private addPayment(loan: Loan) {
    this.dispatchEvent(new CustomEvent("pb-add-loan-payment", { detail: loan, bubbles: true, composed: true }));
  }

  private async toggleHistory(loan: Loan, open: boolean) {
    if (!open || this._history[loan.id]) return;
    try {
      const items = (await api.get<{ items: LoanPayment[] }>(`loans/${loan.id}/payments`)).items;
      this._history = { ...this._history, [loan.id]: items };
    } catch (err) {
      this.fail(err);
    }
  }

  private renderForm(d: Draft) {
    const original = this._loans.find((l) => l.id === d.id);
    const categories = this._categories.filter((c) => !c.archived || c.id === original?.category_id);
    const budgets = this._budgets.filter((b) => !b.archived || b.id === original?.budget_id);
    const value = (e: Event) => (e.target as HTMLInputElement).value;
    const monthly = d.repayment === "monthly";
    return html`<form @submit=${this.save}>
      ${d.id === null
        ? html`<div class="field">
            <div class="segmented" role="group" aria-label=${t("loans.direction")}>
              ${(["taken", "given"] as LoanDirection[]).map(
                (direction) => html`<button type="button" aria-pressed=${d.direction === direction} @click=${() => this.patch({ direction })}>
                  ${t(`loans.direction_${direction}`)}
                </button>`,
              )}
            </div>
          </div>
          <br />`
        : nothing}
      <label class="field">${t("common.name")} (${t("loans.name_hint")})<input required maxlength="100" .value=${d.name} @input=${(e: Event) => this.patch({ name: value(e) })} /></label>
      <div class="two">
        <label class="field">${t("loans.amount")}<input required inputmode="decimal" .value=${d.amount} @input=${(e: Event) => this.patch({ amount: value(e) })} /></label>
        <label class="field">${t("loans.repaid")}<input inputmode="decimal" .value=${d.repaid} @input=${(e: Event) => this.patch({ repaid: value(e) })} /></label>
      </div>
      <div class="two">
        <label class="field">${t("loans.start")}<input type="date" required .value=${d.start} @input=${(e: Event) => this.patch({ start: value(e) })} /></label>
        <label class="field">
          ${t("loans.repayment")}
          <select @change=${(e: Event) => this.patch({ repayment: value(e) as Repayment })}>
            ${(["monthly", "one_time"] as Repayment[]).map(
              (r) => html`<option value=${r} ?selected=${d.repayment === r}>${t(`loans.${r}`)}</option>`,
            )}
          </select>
        </label>
      </div>
      ${monthly
        ? html`<div class="two">
            <label class="field">${t("loans.payment")}<input required inputmode="decimal" .value=${d.payment} @input=${(e: Event) => this.patch({ payment: value(e) })} /></label>
            <label class="field">${t("loans.end")}<input type="date" required .value=${d.end} @input=${(e: Event) => this.patch({ end: value(e) })} /></label>
          </div>`
        : html`<label class="field">${t("loans.due_on")}<input type="date" required .value=${d.due} @input=${(e: Event) => this.patch({ due: value(e) })} /></label>`}
      ${d.direction === "taken"
        ? html`<div class="two">
            <label class="field">
              ${t("loans.category")}
              <select required @change=${(e: Event) => this.patch({ categoryId: value(e) })}>
                <option value="" ?selected=${!d.categoryId}>${t("tx.choose")}</option>
                ${categories.map((c) => html`<option value=${c.id} ?selected=${String(c.id) === d.categoryId}>${c.name}</option>`)}
              </select>
            </label>
            <label class="field">
              ${t("loans.budget")}
              <select required @change=${(e: Event) => this.patch({ budgetId: value(e) })}>
                <option value="" ?selected=${!d.budgetId}>${t("tx.choose")}</option>
                ${budgets.map((b) => html`<option value=${b.id} ?selected=${String(b.id) === d.budgetId}>${b.name}</option>`)}
              </select>
            </label>
          </div>`
        : nothing}
      <label class="field">${t("loans.note")} (${t("common.optional")})<input maxlength="500" .value=${d.note} @input=${(e: Event) => this.patch({ note: value(e) })} /></label>
      ${d.id !== null
        ? html`<label class="row"><input type="checkbox" .checked=${d.active} @change=${(e: Event) => this.patch({ active: (e.target as HTMLInputElement).checked })} />${t("loans.active")}</label>`
        : nothing}
      ${this._error ? html`<p class="error">${this._error}</p>` : nothing}
      <div class="actions">
        ${d.id !== null
          ? html`<button type="button" class="danger" aria-label=${t("common.delete")} @click=${() => this.deleteItem(original as Loan)}>
                <pb-icon .path=${UI_DELETE}></pb-icon>
              </button>
              <span class="spacer"></span>`
          : nothing}
        <button type="button" @click=${() => (this._draft = null)}>${t("common.cancel")}</button>
        <button class="primary" type="submit">${t("common.save")}</button>
      </div>
    </form>`;
  }

  private renderHistory(loan: Loan) {
    const items = this._history[loan.id];
    const currency = this.currency();
    return html`<details @toggle=${(e: Event) => this.toggleHistory(loan, (e.target as HTMLDetailsElement).open)}>
      <summary class="muted">${t("loans.payments")}</summary>
      ${items === undefined
        ? html`<p class="muted">${t("common.loading")}</p>`
        : items.length === 0
          ? html`<p class="muted">${t("loans.no_payments")}</p>`
          : html`<ul class="list">
              ${items.map(
                (p) => html`<li>
                  <div class="grow">
                    ${p.due_date ? formatDate(p.due_date) : t("loans.extra")}
                    <span class="muted"> · ${t(`loans.status_${p.status}`)}${p.paid_date ? ` ${formatDate(p.paid_date)}` : ""}</span>
                  </div>
                  <span class="amount">${p.amount_minor === null ? "" : formatMoney(p.amount_minor, currency)}</span>
                </li>`,
              )}
            </ul>`}
    </details>`;
  }

  private renderLoan(loan: Loan) {
    const currency = this.currency();
    const percent = loan.amount_minor > 0 ? Math.min(100, (loan.paid_minor / loan.amount_minor) * 100) : 0; // bar only
    const schedule =
      loan.repayment === "monthly"
        ? t("loans.monthly_summary", { amount: formatMoney(loan.payment_minor ?? 0, currency), date: formatDate(loan.end_date ?? loan.start_date) })
        : t("loans.one_time_summary", { date: formatDate(loan.due_date ?? loan.start_date) });
    return html`<li>
      <div class="grow">
        <div class="row">
          <strong class="ellipsis">${loan.name}</strong>
          ${loan.active ? nothing : html`<span class="badge">${t("loans.finished")}</span>`}
        </div>
        <div class="muted">${schedule}</div>
        <div class="track" role="progressbar" aria-valuenow=${Math.round(percent)}><div class="fill" style="width:${percent}%"></div></div>
        <div class="muted">
          ${t("loans.remaining", { amount: formatMoney(loan.remaining_minor, currency), total: formatMoney(loan.amount_minor, currency) })}${loan.next_due
            ? ` · ${t("loans.next_due", { date: formatDate(loan.next_due) })}`
            : ""}
        </div>
        ${this.renderHistory(loan)}
      </div>
      <button @click=${() => this.addPayment(loan)}>${t("loans.add_payment")}</button>
      <button class="icon" aria-label=${t("common.edit")} @click=${() => this.edit(loan)}><pb-icon .path=${UI_EDIT}></pb-icon></button>
    </li>`;
  }

  private renderGroup(direction: LoanDirection) {
    const items = this._loans.filter((l) => l.direction === direction);
    return html`<div class="card">
      <h2>${t(`loans.${direction}`)}</h2>
      ${items.length === 0 ? html`<p class="muted">${t("common.empty")}</p>` : html`<ul class="list">${items.map((l) => this.renderLoan(l))}</ul>`}
      <div class="actions"><button class="primary" @click=${() => this.edit(null, direction)}>${t("loans.new")}</button></div>
    </div>`;
  }

  override render() {
    const currency = this.currency();
    const sum = (direction: LoanDirection) =>
      this._loans.filter((l) => l.direction === direction).reduce((total, l) => total + l.remaining_minor, 0);
    return html`
      <div class="card">
        <div class="totals">
          <div class="total">
            <span class="muted">${t("loans.owe")}</span>
            <strong class="amount negative">${formatMoney(sum("taken"), currency)}</strong>
          </div>
          <div class="total">
            <span class="muted">${t("loans.owed")}</span>
            <strong class="amount positive">${formatMoney(sum("given"), currency)}</strong>
          </div>
        </div>
      </div>
      <div class="card">
        <h2>${t("loans.due")}</h2>
        ${this._due.length
          ? html`<pb-loan-payments .settings=${this.settings} .items=${this._due}></pb-loan-payments>`
          : html`<p class="muted">${t("loans.none_due")}</p>`}
      </div>
      ${this.renderGroup("taken")} ${this.renderGroup("given")}
      <pb-dialog
        .heading=${this._draft?.id ? t("loans.edit") : t("loans.new")}
        .open=${this._draft !== null}
        @closed=${() => (this._draft = null)}
      >
        ${this._draft ? this.renderForm(this._draft) : nothing}
      </pb-dialog>
    `;
  }
}
define("page-loans", PageLoans);
