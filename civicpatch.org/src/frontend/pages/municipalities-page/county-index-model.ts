export interface County {
  jurisdiction_ocdid: string;
  name: string;
}

export interface Locality {
  jurisdiction_ocdid: string;
  name: string;
  status: string;
  counties: County[];
}

export interface CountyGroup {
  county: County | null;
  localities: Locality[];
}

const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name);

function groupKey(county: County | null): string {
  return county ? county.jurisdiction_ocdid : "";
}

// Every county a locality sits in gets it, so a place across a county line is listed twice.
// Localities with no county come last, under a null county.
export function groupByCounty(localities: Locality[]): CountyGroup[] {
  const groups = new Map<string, CountyGroup>();
  for (const locality of localities) {
    const counties = locality.counties.length ? locality.counties : [null];
    for (const county of counties) {
      const key = groupKey(county);
      const group = groups.get(key) ?? { county, localities: [] };
      groups.set(key, { ...group, localities: [...group.localities, locality] });
    }
  }
  const sorted = [...groups.values()].map((group) => ({
    ...group,
    localities: [...group.localities].sort(byName),
  }));
  const counties = sorted.filter((group) => group.county).sort((a, b) => byName(a.county!, b.county!));
  const noCounty = sorted.filter((group) => !group.county);
  return [...counties, ...noCounty];
}

// A county whose name matches keeps all its localities; otherwise only the matching ones stay.
export function filterGroups(groups: CountyGroup[], query: string): CountyGroup[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return groups;
  const matches = (name: string) => name.toLowerCase().includes(needle);
  return groups
    .map((group) =>
      group.county && matches(group.county.name)
        ? group
        : { ...group, localities: group.localities.filter((locality) => matches(locality.name)) },
    )
    .filter((group) => group.localities.length);
}
