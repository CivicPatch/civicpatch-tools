// Vite builds the icon subset before dev, build and tests, and again when icons.js is saved.
import { ICON_LIST, buildIcons } from "./build-icons.mjs";

export function iconSubset() {
  return {
    name: "icon-subset",
    async buildStart() {
      await buildIcons();
    },
    async handleHotUpdate({ file, server }) {
      if (file !== ICON_LIST) return;
      // A bad name mid-edit is reported in the overlay; thrown here it would stop the server.
      try {
        await buildIcons();
      } catch (error) {
        server.config.logger.error(error.message);
        server.ws.send({ type: "error", err: { message: error.message, stack: error.stack } });
        return;
      }
      server.ws.send({ type: "full-reload" });
    },
  };
}
