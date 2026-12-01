import { html, nothing } from "lit-html";
import { component, useState } from "haunted";
import "./person-editor.css";
import { type FieldAssertionSummary, type FieldLock } from "./field-provenance.js";

interface ClaimsPopoverProps {
  lock: FieldLock;
  summary: FieldAssertionSummary | null;
}

const CLAIM_LOOK = {
  accept: { mark: "✓", word: "accepted" },
  reject: { mark: "✕", word: "rejected" },
};

function renderChip(kind: keyof typeof CLAIM_LOOK, value: string | null) {
  if (!value) return nothing;
  const look = CLAIM_LOOK[kind];
  return html`<div>
    <span class="person-editor__claims-chip person-editor__claims-chip--${kind}" aria-hidden="true"
      >${look.mark}</span
    >
    ${look.word} ${value}
  </div>`;
}

// The lock is the trigger for the full accept/reject breakdown; it stays open until toggled again.
function ClaimsPopover({ lock, summary }: ClaimsPopoverProps) {
  const [open, setOpen] = useState(false);

  const toggle = () => setOpen((wasOpen) => !wasOpen);

  const title = [
    summary?.accept ? `Accepted: ${summary.accept}` : null,
    summary?.reject ? `Rejected: ${summary.reject}` : null,
    lock.label,
  ]
    .filter(Boolean)
    .join(". ");

  return html`
    <div class="person-editor__claims">
      <button
        type="button"
        class="person-editor__claims-toggle"
        title=${title}
        aria-label="Claims"
        aria-expanded=${open ? "true" : "false"}
        @click=${toggle}
      >
        <i
          class="fa-solid fa-lock person-editor__lock person-editor__lock--${lock.state}"
          aria-hidden="true"
        ></i>
      </button>
      ${open
        ? html`
            <div class="person-editor__claims-list">
              ${renderChip("accept", summary?.accept ?? null)}
              ${renderChip("reject", summary?.reject ?? null)}
              <div class="person-editor__claims-who">${lock.label}</div>
            </div>
          `
        : nothing}
    </div>
  `;
}

customElements.define(
  "civ-claims-popover",
  component(ClaimsPopover as unknown as () => unknown, { useShadowDOM: false }),
);
