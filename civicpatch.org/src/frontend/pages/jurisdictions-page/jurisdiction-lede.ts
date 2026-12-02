export const countOf = (count: number, one: string, many: string): string =>
  `${count} ${count === 1 ? one : many}`;

export function rosterLede(name: string, peopleCount: number, organizationNames: string[]): string {
  if (!peopleCount) return `Nobody has published a roster for ${name} yet.`;
  return `${name}'s published roster lists ${countOf(peopleCount, "person", "people")} in ${countOf(
    organizationNames.length,
    "organization",
    "organizations",
  )}: ${organizationNames.join(", ")}.`;
}
