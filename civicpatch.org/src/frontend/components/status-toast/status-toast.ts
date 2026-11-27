import { html } from "lit-html";
import { component } from "haunted";

export type ToastTone = "success" | "error";

export type Toast = {
  message: string;
  tone: ToastTone;
};

type StatusToastHost = HTMLElement & {
  toast: Toast;
  onDismiss: () => void;
};

function StatusToast(host: StatusToastHost) {
  const handleDismiss = () => host.onDismiss?.();
  const { message, tone } = host.toast;

  return html`
    <div
      class="status-toast status-toast--${tone}"
      role=${tone === "error" ? "alert" : "status"}
    >
      <span class="status-toast__message">${message}</span>
      <button
        type="button"
        class="status-toast__close"
        @click=${handleDismiss}
        aria-label="Dismiss"
      >
        ×
      </button>
    </div>
  `;
}

customElements.define(
  "status-toast",
  component(StatusToast as unknown as () => unknown, { useShadowDOM: false }),
);
