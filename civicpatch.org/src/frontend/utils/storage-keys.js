// Every localStorage key the app uses is declared here, so what we store — and
// whether it cleans up — is answerable from one file.
//
// The seeds in e2e/ hold these strings literally and cannot import them; renaming a
// key here means updating those by hand.
export const STORAGE_KEYS = {
    DEFAULT_STATE: "app:default-state", // forever; removed on logout
    ISSUES_OPEN_SECTIONS: "issues-page:open-sections", // forever
    SWEPT_AT: "app:storage-swept-at", // forever; the sweep's own bookkeeping
    THEME_MODE: "app:theme-mode", // forever; a bare "light" or "dark", read by base.html before first paint
};

// A prefix, not a key: one entry per pull request opened, so unlike the
// singletons above this family grows.
export const ISSUE_CHECKS_PREFIX = "review:issue-checks:";
