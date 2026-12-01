import { html, type TemplateResult } from "lit-html";
import "./segmented.css";

export interface SegmentedOption<T extends string | number> {
  value: T;
  label: string | TemplateResult;
  disabled?: boolean;
}

// One choice from a short fixed set: a group of buttons, the chosen one aria-pressed.
export function renderSegmented<T extends string | number>(
  groupLabel: string,
  options: SegmentedOption<T>[],
  current: T | undefined,
  onPick: (value: T) => void,
) {
  return html`
    <div class="segmented" role="group" aria-label=${groupLabel}>
      ${options.map(
        (option) => html`<button
          type="button"
          class="segmented__option"
          aria-pressed=${option.value === current}
          ?disabled=${option.disabled ?? false}
          @click=${() => onPick(option.value)}
        >
          ${option.label}
        </button>`,
      )}
    </div>
  `;
}
