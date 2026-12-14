// Contract: mirrors the /{path:path}/issues route in routers/frontend.py, registered ahead of the catch-all.
export const ISSUES_PATH_SUFFIX = "/issues";

export const issuesUrl = (jurisdictionPath: string) => `/${jurisdictionPath}${ISSUES_PATH_SUFFIX}`;
