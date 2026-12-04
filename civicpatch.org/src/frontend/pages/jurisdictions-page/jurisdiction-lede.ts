export const countOf = (count: number, one: string, many: string): string =>
  `${count} ${count === 1 ? one : many}`;

export function rosterLede(name: string, peopleCount: number, organizationNames: string[]): string | null {
  if (!peopleCount) return `Nobody has published a roster for ${name} yet.`;
  return null
}
