import { css, html, nothing } from "lit";
import { ApiError, api } from "../api";
import { confirmAction } from "../components/pb-dialog";
import "../components/pb-dialog";
import "../components/pb-icon";
import { formatDate } from "../dates";
import { t } from "../i18n";
import { UI_DELETE, UI_EDIT } from "../icons";
import { type CurrencyInfo, amountInputValue, formatMoney, parseAmount } from "../money";
import { PageElement, errorMessage } from "../page";
import { shared } from "../styles";
import type { Holding, HoldingKind, HoldingList } from "../types";
import { define } from "../define";

interface Draft {
  id: number | null;
  kind: HoldingKind;
  name: string;
  amount: string;
  note: string;
}

/** Investing and Saving (v1.5 §4): a plain list of what you have saved or invested. */
export class PageSavings extends PageElement {
  static override properties = {
    ...PageElement.properties,
    _list: { state: true },
    _draft: { state: true },
    _error: { state: true },
  };
  declare _list: HoldingList | null;
  declare _draft: Draft | null;
  declare _error: string;

  constructor() {
    super();
    this._list = null;
    this._draft = null;
    this._error = "";
  }

  static override styles = [
    shared,
    css`
      .totals {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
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
    `,
  ];

  protected async load() {
    this._list = await api.get<HoldingList>("holdings");
  }

  private currency(): CurrencyInfo {
    return { code: this.settings.currency, minorUnit: this.settings.minor_unit };
  }

  private edit(entry: Holding | null, kind: HoldingKind = "saving") {
    this._error = "";
    this._draft = entry
      ? {
          id: entry.id,
          kind: entry.kind,
          name: entry.name,
          amount: amountInputValue(entry.amount_minor, this.settings.minor_unit),
          note: entry.note ?? "",
        }
      : { id: null, kind, name: "", amount: "", note: "" };
  }

  private patch(changes: Partial<Draft>) {
    if (this._draft) this._draft = { ...this._draft, ...changes };
  }

  private async save(e: Event) {
    e.preventDefault();
    const d = this._draft;
    if (!d) return;
    const amount = parseAmount(d.amount, this.settings.minor_unit);
    if (amount === null) {
      this._error = t("tx.amount_invalid", { digits: this.settings.minor_unit });
      return;
    }
    const body = { kind: d.kind, name: d.name.trim(), amount_minor: amount, note: d.note.trim() || null };
    try {
      if (d.id === null) await api.post("holdings", body);
      else await api.patch(`holdings/${d.id}`, body);
      this._draft = null;
      this.changed();
    } catch (err) {
      this._error = err instanceof ApiError ? err.message : errorMessage(err);
    }
  }

  private async deleteItem(entry: Holding) {
    if (await confirmAction(t("common.confirm_delete", { name: entry.name }), t("common.delete"))) {
      if (await this.write(() => api.delete(`holdings/${entry.id}`))) this._draft = null;
    }
  }

  private renderGroup(kind: HoldingKind, title: string) {
    const currency = this.currency();
    const items = (this._list?.items ?? []).filter((h) => h.kind === kind);
    return html`<div class="card">
      <h2>${title}</h2>
      ${items.length === 0
        ? html`<p class="muted">${t("common.empty")}</p>`
        : html`<ul class="list">
            ${items.map(
              (h) => html`<li>
                <div class="grow">
                  <strong class="ellipsis">${h.name}</strong>
                  <div class="muted">${h.note ? `${h.note} · ` : ""}${t("savings.updated", { date: formatDate(h.updated_at.slice(0, 10)) })}</div>
                </div>
                <span class="amount">${formatMoney(h.amount_minor, currency)}</span>
                <button class="icon" aria-label=${t("common.edit")} @click=${() => this.edit(h)}><pb-icon .path=${UI_EDIT}></pb-icon></button>
              </li>`,
            )}
          </ul>`}
      <div class="actions"><button class="primary" @click=${() => this.edit(null, kind)}>${t("savings.new")}</button></div>
    </div>`;
  }

  private renderForm(d: Draft) {
    const value = (e: Event) => (e.target as HTMLInputElement).value;
    return html`<form @submit=${this.save}>
      <div class="field">
        <div class="segmented" role="group" aria-label=${t("savings.type")}>
          ${(["saving", "investing"] as HoldingKind[]).map(
            (kind) => html`<button type="button" aria-pressed=${d.kind === kind} @click=${() => this.patch({ kind })}>${t(`savings.${kind}`)}</button>`,
          )}
        </div>
      </div>
      <br />
      <label class="field">${t("common.name")} (${t("savings.name_hint")})<input required maxlength="100" .value=${d.name} @input=${(e: Event) => this.patch({ name: value(e) })} /></label>
      <label class="field">${t("savings.amount")}<input required inputmode="decimal" autocomplete="off" .value=${d.amount} @input=${(e: Event) => this.patch({ amount: value(e) })} /></label>
      <label class="field">${t("savings.note")} (${t("common.optional")})<input maxlength="500" .value=${d.note} @input=${(e: Event) => this.patch({ note: value(e) })} /></label>
      ${this._error ? html`<p class="error">${this._error}</p>` : nothing}
      <div class="actions">
        ${d.id !== null
          ? html`<button type="button" class="danger" aria-label=${t("common.delete")} @click=${() => this.deleteItem(this._list?.items.find((h) => h.id === d.id) as Holding)}>
                <pb-icon .path=${UI_DELETE}></pb-icon>
              </button>
              <span class="spacer"></span>`
          : nothing}
        <button type="button" @click=${() => (this._draft = null)}>${t("common.cancel")}</button>
        <button class="primary" type="submit">${t("common.save")}</button>
      </div>
    </form>`;
  }

  override render() {
    const list = this._list;
    if (!list) return html`<p class="muted">${t("common.loading")}</p>`;
    const currency = this.currency();
    return html`
      <div class="card">
        <div class="totals">
          <div class="total">
            <span class="muted">${t("savings.total")}</span>
            <strong class="amount">${formatMoney(list.totals.total_minor, currency)}</strong>
          </div>
          <div class="total">
            <span class="muted">${t("savings.saving")}</span>
            <strong class="amount">${formatMoney(list.totals.saving_minor, currency)}</strong>
          </div>
          <div class="total">
            <span class="muted">${t("savings.investing")}</span>
            <strong class="amount">${formatMoney(list.totals.investing_minor, currency)}</strong>
          </div>
        </div>
        <p class="muted">${t("savings.hint")}</p>
      </div>
      ${this.renderGroup("saving", t("savings.savings"))} ${this.renderGroup("investing", t("savings.investments"))}
      <pb-dialog
        .heading=${this._draft?.id ? t("savings.edit") : t("savings.new")}
        .open=${this._draft !== null}
        @closed=${() => (this._draft = null)}
      >
        ${this._draft ? this.renderForm(this._draft) : nothing}
      </pb-dialog>
    `;
  }
}
define("page-savings", PageSavings);
