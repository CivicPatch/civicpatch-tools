// A role the roster could not match reads as the source wrote it ("District Attorney"), not "Other".
export function visitorRoleLabel(roleId: string | null, roleLabel: string, labels: (string | null)[]): string {
  if (roleId !== null) return roleLabel;
  return labels.find((label) => label) ?? roleLabel;
}
