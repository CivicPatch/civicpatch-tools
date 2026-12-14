import { defineConfig } from "vite";
import { iconSubset } from "./scripts/icons-vite-plugin.mjs";

export default defineConfig(({ command }) => ({
  base: command === "build" ? "/frontend/build/" : "/",
  plugins: [iconSubset()],
  build: {
    outDir: "build",
    emptyOutDir: true,
    manifest: true,
    rollupOptions: {
      input: {
        "global-styles": "./assets/global-styles.js",
        index: "./assets/index.js",
        review: "./assets/review.ts",
        "review-session": "./assets/review-session.ts",
        "bulk-review": "./assets/bulk-review.js",
        issues: "./assets/issues.js",
        jurisdiction: "./assets/jurisdiction.js",
        "jurisdiction-activity": "./assets/jurisdiction-activity.ts",
        "jurisdiction-issues": "./assets/jurisdiction-issues.ts",
        login: "./assets/login.ts",
        "login-username": "./assets/login-username.ts",
        admin: "./assets/admin.ts",
        activity: "./assets/activity.ts",
        roles: "./assets/roles.js",
        connect: "./assets/connect.ts",
        municipalities: "./assets/municipalities.ts",
        imports: "./assets/imports.ts",
        "roster-comparisons": "./assets/roster-comparisons.ts",
        "roster-comparisons-list": "./assets/roster-comparisons-list.ts",
        changesets: "./assets/changesets.ts",
        pipelines: "./assets/pipelines.ts",
        gallery: "./assets/gallery.ts",
        "user-profile": "./assets/user-profile.ts",
        "user-activity": "./assets/user-activity.ts",
        person: "./assets/person.ts",
      },
    },
  },
  server: {
    host: "0.0.0.0",
    port: 8004,
    origin: "http://localhost:8004",
  },
}));
