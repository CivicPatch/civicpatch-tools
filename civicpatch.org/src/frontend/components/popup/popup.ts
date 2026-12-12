import { html, type TemplateResult } from "lit-html";
import { useMemo } from "haunted";
import { popupAnchors } from "./popup-model.js";
import "./popup.css";

let popupCount = 0;

export const usePopupId = (): string => useMemo(() => `popup-${++popupCount}`, []);

// A native popover, so no pane clips it and the browser handles Esc, outside clicks and
// returning focus to the trigger. The trigger carries `popovertarget=${id}` and the trigger anchor.
export const popup = (
  id: string,
  className: string,
  content: TemplateResult,
  onToggle: ((e: ToggleEvent) => void) | null,
): TemplateResult => html`
  <div id=${id} class="popup ${className}" style=${popupAnchors(id).popup} popover @toggle=${onToggle}>
    ${content}
  </div>
`;
