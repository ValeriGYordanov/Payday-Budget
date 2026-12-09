import { LitElement, html, nothing } from "lit";
import { api } from "../api";
import { t } from "../i18n";
import { amountInputValue, parseAmount } from "../money";
import { errorMessage } from "../page";
import { shared } from "../styles";
import type { Settings } from "../types";
import "./pb-dialog";
import { define } from "../define";

/**
 * v1.5 LN5: a payment received on a loan you gave: an amount and a date. Nothing is recorded
 * as income; it only reduces what is owed.
 */
export class PbLoanReceivedDialog extends LitElement {
  static override properties = {
    settings: { attribute: false },
    _open: { state: true },
    _title: { state: true },
    _amount: { state: true },
    _date: { state: true },
    _error: { state: true },
    _busy: { state: true },
  };
  declare settings: Settings;
  declare _open: boolean;
  declare _title: string;
  declare _amount: string;
  declare _date: string;
  declare _error: string;
  declare _busy: boolean;
  private recordUrl = "";
  private skipUrl: string | null = null;

  constructor() {
    super();
    this._open = false;
    this._title = "";
    this._amount = "";
    this._date = "";
    this._error = "";
    this._busy = false;
  }

  static override styles = [shared];

  /** `amountMinor` null: the amount is yours to enter (an extra payment). */
  show(title: string, recordUrl: string, skipUrl: string | null, amountMinor: number | null, date: string) {
    this._title = title;
    this.recordUrl = recordUrl;
    this.skipUrl = skipUrl;
    this._amount = amountMinor === null ? "" : amountInputValue(amountMinor, this.settings.minor_unit);
    this._date = date;
    this._error = "";
    this._open = true;
  }

  private done() {
    this._open = false;
    this.dispatchEvent(new CustomEvent("pb-changed", { bubbles: true, composed: true }));
  }

  private async save(e: Event) {
    e.preventDefault();
    const amount = parseAmount(this._amount, this.settings.minor_unit);
    if (amount === null || amount <= 0) {
      this._error = t("tx.amount_invalid", { digits: this.settings.minor_unit });
      return;
    }
    this._busy = true;
    try {
      await api.post(this.recordUrl, { amount_minor: amount, date: this._date });
      this.done();
    } catch (err) {
      this._error = errorMessage(err);
    } finally {
      this._busy = false;
    }
  }

  private async skip() {
    if (!this.skipUrl) return;
    try {
      await api.post(this.skipUrl, {});
      this.done();
    } catch (err) {
      this._error = errorMessage(err);
    }
  }

  override render() {
    return html`<pb-dialog .heading=${this._title} .open=${this._open} @closed=${() => (this._open = false)}>
      <form @submit=${this.save}>
        <p class="muted">${t("loans.receive_title")}</p>
        <label class="field">
          ${t("tx.amount")}
          <input required inputmode="decimal" autocomplete="off" .value=${this._amount} @input=${(e: Event) => (this._amount = (e.target as HTMLInputElement).value)} />
        </label>
        <label class="field">
          ${t("tx.date")}
          <input type="date" required .value=${this._date} @input=${(e: Event) => (this._date = (e.target as HTMLInputElement).value)} />
        </label>
        ${this._error ? html`<p class="error">${this._error}</p>` : nothing}
        <div class="actions">
          ${this.skipUrl
            ? html`<button type="button" @click=${this.skip}>${t("loans.skip")}</button><span class="spacer"></span>`
            : nothing}
          <button type="button" @click=${() => (this._open = false)}>${t("common.cancel")}</button>
          <button type="submit" class="primary" ?disabled=${this._busy}>${t("common.save")}</button>
        </div>
      </form>
    </pb-dialog>`;
  }
}
define("pb-loan-received-dialog", PbLoanReceivedDialog);
