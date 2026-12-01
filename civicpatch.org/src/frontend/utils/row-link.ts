// A row that opens something opens it from a click anywhere on it; its own controls keep their clicks.
const CONTROL_TAGS = new Set(["A", "BUTTON", "INPUT", "SELECT", "TEXTAREA", "LABEL", "SUMMARY"]);

// Templates write the attribute literally: lit-html cannot bind an attribute name.
// It marks the row's link (opened) or its toggle button (clicked).
const ROW_LINK_ATTRIBUTE = "data-row-link";

export function clickLandsOnControl(tagsFromTargetToRow: string[]): boolean {
  return tagsFromTargetToRow.some((tag) => CONTROL_TAGS.has(tag.toUpperCase()));
}

function tagsUpTo(target: Element, row: Element): string[] {
  const tags: string[] = [];
  for (let node: Element | null = target; node && node !== row; node = node.parentElement) {
    tags.push(node.tagName);
  }
  return tags;
}

// Selecting text in a row must not navigate away from it.
export function openRowLink(event: MouseEvent): void {
  const row = event.currentTarget as Element;
  if (clickLandsOnControl(tagsUpTo(event.target as Element, row))) return;
  if (window.getSelection()?.toString()) return;
  const link = row.querySelector<HTMLElement>(`[${ROW_LINK_ATTRIBUTE}]`);
  if (!link) return;
  if (link instanceof HTMLAnchorElement && (event.ctrlKey || event.metaKey)) {
    window.open(link.href, "_blank", "noopener");
    return;
  }
  link.click();
}
