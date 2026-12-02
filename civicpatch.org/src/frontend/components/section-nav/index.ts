import { html, type TemplateResult } from "lit-html";

export type SectionNavItem = {
  label: string;
  href: string;
  count?: number | string;
};

// The rail's own pages are the current page; a filter group's pick is only the current item,
// so a screen reader hears one current page when a filter link shares the page's URL.
export const CURRENT_PAGE = "page";
export const CURRENT_ITEM = "true";
type AriaCurrent = typeof CURRENT_PAGE | typeof CURRENT_ITEM;

// Real links, not client-side tabs: the views are separate URLs and stay bookmarkable.
// `groups` are more link groups under the pages, built with SectionNavGroup.
export function SectionNav(
  label: string,
  items: SectionNavItem[],
  currentPath: string,
  ...groups: TemplateResult[]
): TemplateResult {
  const current = items.find((item) => item.href === currentPath);
  return html`
    <nav class="secnav" aria-label="${label}">
      <div class="secnav__bar">${current?.label ?? label}</div>
      ${SectionNavGroup("pages", items, currentPath, CURRENT_PAGE)}${groups}
    </nav>
  `;
}

export function SectionNavGroup(
  label: string,
  items: SectionNavItem[],
  currentPath: string,
  current: AriaCurrent,
): TemplateResult {
  return html`
    <div class="secnav__group">${label}</div>
      ${items.map(
        (item) => html`<a
          class="secnav__item ${item.href === currentPath ? "secnav__item--on" : ""}"
          href=${item.href}
          aria-current=${item.href === currentPath ? current : "false"}
          ><span class="secnav__label">${item.label}</span>${item.count != null
            ? html`<span class="secnav__count">${item.count}</span>`
            : ""}</a
        >`,
      )}
  `;
}

export type RailFilter = {
  label: string;
  count?: number;
  pressed: boolean;
  onToggle: () => void;
};

// Filters under the rail's links: buttons, not links, because they change this page's view in place.
// No role="group": the base group rule (controls.css) lays it out as a row and drops the focus ring.
export function RailFilterGroup(label: string, body: TemplateResult | TemplateResult[]): TemplateResult {
  return html`
    <div class="rail-filters__group">
      <div class="rail-filters__label">${label}</div>
      ${body}
    </div>
  `;
}

export function RailFilterButton(filter: RailFilter): TemplateResult {
  return html`<button
    type="button"
    class="rail-filters__item"
    aria-pressed=${filter.pressed ? "true" : "false"}
    @click=${filter.onToggle}
  >
    <span>${filter.label}</span>${filter.count
      ? html`<span class="rail-filters__count">${filter.count}</span>`
      : ""}
  </button>`;
}

export const CALENDAR_PATH = "/activity/calendar";

export const ACTIVITY_SECTION: SectionNavItem[] = [
  { label: "all activity", href: "/activity/all-activity" },
  { label: "calendar", href: CALENDAR_PATH },
];

// useAuth() is plain JS with no return type, so TS infers its `permissions` as the
// literal type of DENY_ALL ({}) — real, populated permission objects still flow
// through at runtime, so the cast here is just working around the missing types
// upstream, not widening what this function actually expects.
function perm(permissions: object, key: string): boolean {
  return Boolean((permissions as Record<string, boolean>)?.[key]);
}

// Same items, and the same permission gates, the navbar's "Manage"/"Admin" dropdowns
// used to show — the dropdown is gone, replaced by landing on the group's first page
// and moving between siblings via this sidebar instead. Takes `permissions` straight
// from useAuth(), same as every page that calls this already destructures it.
export function manageSection(permissions: object, openPrCount?: number): SectionNavItem[] {
  const items: SectionNavItem[] = [
    { label: "bulk review", href: "/bulk-review", ...(openPrCount != null ? { count: openPrCount } : {}) },
  ];
  if (perm(permissions, "can_write_config")) {
    items.push({ label: "roles", href: "/roles" });
    items.push({ label: "sheet import", href: "/imports" });
  }
  if (perm(permissions, "can_view_roster_comparisons")) {
    items.push({ label: "roster comparisons", href: "/roster-comparisons" });
  }
  return items;
}

export function settingsSection(permissions: object): SectionNavItem[] {
  const items: SectionNavItem[] = [{ label: "Settings", href: "/settings" }];
  if (perm(permissions, "can_write_config")) {
    items.push({ label: "API keys", href: "/settings/api-keys" });
  }
  return items;
}

// `activityCount` null until the user's changesets have loaded.
export function userSection(username: string, activityCount: number | null): SectionNavItem[] {
  return [
    { label: "Profile", href: `/~${username}` },
    { label: "Activity", href: `/~${username}/activity`, count: activityCount ?? undefined },
  ];
}

export function jurisdictionSection(jurisdictionPath: string, activityHref: string): SectionNavItem[] {
  return [
    { label: "Details", href: `/${jurisdictionPath}` },
    { label: "Activity", href: activityHref },
  ];
}

// API keys is deliberately not here: it lives under Settings (settingsSection), not in the navbar.
export function overviewSection(): SectionNavItem[] {
  return [
    { label: "review", href: "/review" },
    { label: "settings", href: "/settings" },
  ];
}

export function adminSection(permissions: object): SectionNavItem[] {
  const items: SectionNavItem[] = [{ label: "users", href: "/admin/users" }];
  if (perm(permissions, "can_batch_scrape")) items.push({ label: "pipelines", href: "/pipelines" });
  if (perm(permissions, "can_view_issues_page")) items.push({ label: "issues", href: "/issues" });
  if (perm(permissions, "can_view_gallery_page")) items.push({ label: "components", href: "/gallery" });
  return items;
}
