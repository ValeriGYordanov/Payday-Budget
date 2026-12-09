import { LitElement, css, html, nothing } from "lit";
import { api } from "../api";
import { formatDate } from "../dates";
import { t } from "../i18n";
import { type CurrencyInfo, formatMoney } from "../money";
import { errorMessage } from "../page";
import { shared } from "../styles";
import type { LoanPayment, Settings } from "../types";
import { define } from "../define";

/**
 * Open loan payments (v1.5 §3.3) with Paid / Received and Skip, in the banner and on the Loans page.
 * Recording dispatches `pb-record-loan-payment`; the app shell opens the right form.
 */
export class PbLoanPayments extends LitElement {
  static override properties = {
    settings: { attribute: false },
    items: { attribute: false },
    max: { type: Number },
  };
  declare settings: Settings;
  declare items: LoanPayment[];
  declare max: number;

  constructor() {
    super();
    this.items = [];
    this.max = 0;
  }

  static override styles = [
    shared,
    css`
      :host {
        display: block;
      }
      li .actions {
        margin: 0;
        flex-wrap: nowrap;
      }
    `,
  ];

  private record(payment: LoanPayment) {
    this.dispatchEvent(
      new CustomEvent("pb-record-loan-payment", { detail: payment, bubbles: true, composed: true }),
    );
  }

  private async skip(payment: LoanPayment) {
    try {
      await api.post(`loans/payments/${payment.id}/skip`, {});
      this.dispatchEvent(new CustomEvent("pb-changed", { bubbles: true, composed: true }));
    } catch (err) {
      this.dispatchEvent(
        new CustomEvent("pb-error", { detail: errorMessage(err), bubbles: true, composed: true }),
      );
    }
  }

  override render() {
    const shown = this.max > 0 ? this.items.slice(0, this.max) : this.items;
    const more = this.items.length - shown.length;
    const currency: CurrencyInfo = { code: this.settings.currency, minorUnit: this.settings.minor_unit };
    return html`<ul class="list">
        ${shown.map(
          (p) => html`<li>
            <div class="grow">
              <strong class="ellipsis">${p.loan_name}</strong>
              <div class="muted">
                ${p.due_date ? t("reminders.due_on", { date: formatDate(p.due_date) }) : ""}${p.prefill
                  ? ` · ${formatMoney(p.prefill.amount_minor, currency)}`
                  : ""}
              </div>
            </div>
            <div class="actions">
              <button @click=${() => this.skip(p)}>${t("loans.skip")}</button>
              <button class="primary" @click=${() => this.record(p)}>
                ${p.direction === "taken" ? t("loans.paid") : t("loans.received")}
              </button>
            </div>
          </li>`,
        )}
      </ul>
      ${more > 0 ? html`<a href="#/loans">${t("reminders.more", { count: more })}</a>` : nothing}`;
  }
}
define("pb-loan-payments", PbLoanPayments);
