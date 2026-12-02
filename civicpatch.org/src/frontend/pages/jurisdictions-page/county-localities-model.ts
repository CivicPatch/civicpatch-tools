import type { Locality } from "../municipalities-page/county-index-model.js";

// A county's own record: ocd-jurisdiction/country:us/state:xx/county:name/government, nothing below the county.
export function isCountyOcdid(ocdid: string): boolean {
  const parts = ocdid.split("/");
  return parts.length === 5 && parts[3].startsWith("county:");
}

export function localitiesInCounty(localities: Locality[], countyOcdid: string): Locality[] {
  return localities
    .filter((locality) => locality.counties.some((county) => county.jurisdiction_ocdid === countyOcdid))
    .sort((a, b) => a.name.localeCompare(b.name));
}
