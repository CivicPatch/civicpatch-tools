// Shared route helpers for the localities page, mirroring review-routes.ts's pattern, so
// the URL is built in one place. State here is a path segment (/{state}),
// not a query param, so the navbar's default "patch ?state= on the current
// pathname" behavior would produce a broken URL (/wa?state=co) if a user switches
// state while already on this page.

const MUNICIPALITIES_PATH_RE = /^\/[a-z]{2}\/?$/i;

export const municipalitiesUrl = (stateCode: string) => `/${stateCode}`;

export const isMunicipalitiesPath = (path: string) => MUNICIPALITIES_PATH_RE.test(path);
