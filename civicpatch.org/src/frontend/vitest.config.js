import { defineConfig } from "vitest/config";
import { iconSubset } from "./scripts/icons-vite-plugin.mjs";

export default defineConfig({
  plugins: [iconSubset()],
  test: {
    environment: "node",
    include: ["tests/**/*.test.{js,ts}"],
    setupFiles: ["tests/setup.ts"],
  },
});
