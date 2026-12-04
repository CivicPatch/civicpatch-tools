import { component, useState, useEffect, useRef } from "haunted";
import { html } from "lit-html";
import { ref } from "lit-html/directives/ref.js";

// `modalProps.size`. Unset: narrow, for a confirm or a short form. Wide: for columns or a list.
export const MODAL_SIZE_WIDE = "wide";

// `modalProps.busy`: a request is in flight, so close, Escape and the backdrop do nothing.

// Opened via showModal(), not the `open` attribute: the attribute form is not
// modal — no ::backdrop, no focus trap, no Escape, and nothing "outside" to click.
function Modal({ heading = "", content = null, footer = null, modalProps = {} }) {
  const [open, setOpen] = useState(Boolean(modalProps.open));
  useEffect(() => {
    setOpen(Boolean(modalProps.open));
  }, [modalProps.open]);

  // A ref, not a local: a plain `let` is re-created every render, so an effect can
  // close over a different binding than the one the ref callback wrote to. When the
  // caller opens the modal as part of a re-render (adding a person, say), the effect
  // then sees null, bails, and never fires again because `open` did not change.
  const dialogRef = useRef(null);
  const setDialogRef = (el) => {
    dialogRef.current = el;
    if (!modalProps.modalRef) return;
    if (typeof modalProps.modalRef === "function") modalProps.modalRef(el);
    else if (typeof modalProps.modalRef === "object") modalProps.modalRef.value = el;
  };

  // The parent owns `open`; closing tells the parent and the effect does the DOM.
  function handleClose(e) {
    modalProps.onClose && modalProps.onClose(e);
    const dialogEl = dialogRef.current;
    if (dialogEl) {
      dialogEl.dispatchEvent(new CustomEvent("close", { bubbles: true, composed: true }));
    }
  }

  useEffect(() => {
    const dialogEl = dialogRef.current;
    if (!dialogEl) return;
    // showModal() throws if already open.
    if (open && !dialogEl.open) dialogEl.showModal();
    else if (!open && dialogEl.open) dialogEl.close();
  }, [open]);

  // A Tab stop only while the body scrolls: arrow keys scroll only a focused element, and a body
  // that fits would be a stop that does nothing. Every render, since the content may have changed.
  const sectionRef = useRef(null);
  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;
    const update = () => {
      if (section.scrollHeight > section.clientHeight) section.setAttribute("tabindex", "0");
      else section.removeAttribute("tabindex");
    };
    const observer = new ResizeObserver(update);
    observer.observe(section);
    for (const child of section.children) observer.observe(child);
    return () => observer.disconnect();
  });

  // Escape arrives as `cancel`; prevent the default close so the parent stays the
  // single source of truth for `open`.
  // Escape only: the browser's cancel targets the dialog, while a form inside that emits its
  // own `cancel` event bubbles here too and must not close the modal.
  const onCancel = (e) => {
    if (e.target !== e.currentTarget) return;
    e.preventDefault();
    if (modalProps.busy) return;
    handleClose(e);
  };

  const backdropClick = (e) => {
    if (modalProps.busy) return;
    if (!modalProps.closeOnBackdropClick && modalProps.closeOnBackdropClick !== undefined) return;
    if (e.target && e.target.tagName && e.target.tagName.toLowerCase() === "dialog") {
      handleClose(e);
    }
  };

  return html`
    <!-- autofocus: opening focuses the dialog, not the body, which drew a keyboard focus ring
         on every mouse-opened modal. Tab still reaches the body and its ring. -->
    <dialog
      autofocus
      class=${modalProps.size === MODAL_SIZE_WIDE ? "modal--wide" : ""}
      aria-label=${modalProps.ariaLabel || heading || "Modal"}
      @click=${backdropClick}
      @cancel=${onCancel}
      ${ref(setDialogRef)}
    >
      <article @click=${(e) => e.stopPropagation()}>
        ${heading
          ? html`
              <header>
                <h2>${heading}</h2>
                <button
                  type="button"
                  class="modal__cancel"
                  ?disabled=${modalProps.busy}
                  @click=${handleClose}
                >
                  close
                </button>
              </header>
            `
          : null}

        <section ${ref((el) => (sectionRef.current = el))}>${content}</section>

        ${footer ? html`<footer>${footer}</footer>` : null}
      </article>
    </dialog>
  `;
}

customElements.define("civ-modal", component(Modal, { useShadowDOM: false }));
