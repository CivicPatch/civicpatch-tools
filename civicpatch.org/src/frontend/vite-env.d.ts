/// <reference types="vite/client" />

// TypeScript's DOM lib lacks showPopover's options, which browsers support; drop this once it has them.
interface HTMLElement {
  showPopover(options?: { source?: HTMLElement }): void;
}
