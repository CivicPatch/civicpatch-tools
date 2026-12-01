import { html } from "lit-html";
import { component, useMemo, useState } from "haunted";
import { attachFocus, type FocusRef } from "../fields/field-utils.js";
import { hostDispatch } from "../../utils/host-dispatch.js";
import "./picker.css";

export const PICK_EVENT = "pick";

export type PickerOption = { value: string; label: string };
export type PickDetail = { value: string };

type PickerHost = HTMLElement & {
  name: string;
  noun: string;
  options: PickerOption[];
  value: string;
  placeholder: string;
  disabled?: boolean;
  focusRef?: FocusRef | null;
};

let pickerCount = 0;

const matches = (option: PickerOption, query: string) =>
  option.label.toLowerCase().includes(query.trim().toLowerCase());

// The demo's filterable picker. The list is a native popover, so no pane clips it and the
// browser handles Esc, outside clicks and returning focus to the button.
function Picker(host: PickerHost) {
  const id = useMemo(() => `picker-${++pickerCount}`, []);
  const [query, setQuery] = useState("");
  const options = host.options;
  const shown = options.filter((option) => matches(option, query));
  const current = options.find((option) => option.value === host.value);
  const display = current?.label ?? host.placeholder;
  const count = query ? `${shown.length} of ${options.length}` : `${options.length} ${host.noun}`;

  const handleToggle = (e: ToggleEvent) => {
    if (e.newState === "closed") setQuery("");
  };
  // Like a select's change event: picking the current choice again is not a pick.
  const handlePick = (value: string) => {
    if (value !== host.value) hostDispatch(host, PICK_EVENT, { value });
  };

  return html`
    <button
      ${attachFocus(host.focusRef ?? null)}
      type="button"
      class="picker__button"
      style=${`anchor-name: --${id}`}
      popovertarget=${id}
      aria-label=${`${host.name}: ${display}`}
      ?disabled=${host.disabled ?? false}
    >
      ${display}
    </button>
    <div id=${id} class="picker__popup" style=${`position-anchor: --${id}`} popover @toggle=${handleToggle}>
      <input
        class="picker__filter"
        autofocus
        aria-label=${`Filter ${host.noun}`}
        placeholder=${`Type to filter ${host.noun}`}
        .value=${query}
        @input=${(e: Event) => setQuery((e.target as HTMLInputElement).value)}
      />
      <div class="picker__list" role="listbox" aria-label=${host.name}>
        ${shown.map(
          (option) => html`<button
            type="button"
            class="picker__option"
            role="option"
            aria-selected=${option.value === host.value ? "true" : "false"}
            popovertarget=${id}
            popovertargetaction="hide"
            @click=${() => handlePick(option.value)}
          >
            ${option.label}
          </button>`,
        )}
      </div>
      <span class="picker__count" aria-live="polite">${count}</span>
    </div>
  `;
}

customElements.define("civ-picker", component(Picker, { useShadowDOM: false }));
