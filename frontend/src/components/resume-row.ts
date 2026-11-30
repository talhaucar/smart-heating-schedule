import { mdiCalendarSync, mdiHandBackRightOutline } from "@mdi/js";
import { css, html, LitElement } from "lit";
import { property, state } from "lit/decorators.js";

import { resumeRoom } from "../api";
import { safeCustomElement, showToast } from "../ha";
import type { Localize } from "../localize";
import { sharedStyles } from "../styles";
import type { HomeAssistant } from "../types";

/**
 * Shown when a thermostat was changed by hand: an orange banner that says
 * what changed and sets the thermostat back to the schedule.
 */
@safeCustomElement("shs-resume-row")
export class ResumeRow extends LitElement {
  @property({ attribute: false }) hass!: HomeAssistant;
  @property() entityId = "";
  @property({ attribute: false }) localize!: Localize;
  /** What changed and when the schedule takes over again. */
  @property() detail = "";

  @state() private _busy = false;

  private async _resume() {
    this._busy = true;
    try {
      await resumeRoom(this.hass, this.entityId);
    } catch (err: any) {
      showToast(this, this.localize("error.resume", { error: err?.message ?? String(err) }));
    } finally {
      this._busy = false;
    }
  }

  protected render() {
    return html`
      <div class="text" role="status">
        <strong
          ><ha-svg-icon .path=${mdiHandBackRightOutline}></ha-svg-icon>${this.localize(
            "room.overridden",
          )}</strong
        >
        ${this.detail ? html`<span class="detail">${this.detail}</span>` : ""}
      </div>
      <button class="text-button" ?disabled=${this._busy} @click=${this._resume}>
        <ha-svg-icon .path=${mdiCalendarSync}></ha-svg-icon>${this.localize("room.resume")}
      </button>
    `;
  }

  static styles = [
    sharedStyles,
    css`
      :host {
        --shs-manual: var(--warning-color, #ff9800);
        align-items: center;
        background: color-mix(in srgb, var(--shs-manual) 14%, transparent);
        border-inline-start: 4px solid var(--shs-manual);
        border-radius: 8px;
        display: flex;
        flex-wrap: wrap;
        gap: 4px 8px;
        justify-content: space-between;
        padding: 8px 12px;
      }
      .text {
        display: flex;
        flex: 1 1 200px;
        flex-direction: column;
        gap: 2px;
      }
      strong {
        align-items: center;
        color: color-mix(in srgb, var(--shs-manual) 70%, var(--primary-text-color));
        display: inline-flex;
        font-size: 14px;
        gap: 6px;
      }
      .detail {
        font-size: 13px;
        line-height: 1.35;
      }
      .text-button {
        align-items: center;
        display: inline-flex;
        gap: 6px;
        margin-inline-end: -10px;
      }
      ha-svg-icon {
        --mdc-icon-size: 18px;
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "shs-resume-row": ResumeRow;
  }
}
