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
// The other pages under the same header menu, as a row at the top of the page body.
export function PageLinks(label: string, items: SectionNavItem[], currentPath: string): TemplateResult {
  return html`
    <nav class="page-links" aria-label="${label}">
      ${items.map(
        (item) => html`<a
          class="page-links__item ${item.href === currentPath ? "page-links__item--on" : ""}"
          href=${item.href}
          aria-current=${item.href === currentPath ? CURRENT_PAGE : "false"}
          >${item.label}${item.count != null
            ? html` <span class="page-links__count">${item.count}</span>`
            : ""}</a
        >`,
      )}
    </nav>
  `;
}

// The sidebar: only the page's own groups, built with SectionNavGroup.
export function SectionNav(label: string, ...groups: TemplateResult[]): TemplateResult {
  return html`<nav class="secnav" aria-label="${label}">${groups}</nav>`;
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
  label: string | TemplateResult;
  count?: number;
  checked: boolean;
  onChange: () => void;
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

function renderRailFilter(type: "radio" | "checkbox", name: string, filter: RailFilter): TemplateResult {
  return html`<label class="rail-filters__item rail-filters__item--${type}">
    <input
      type=${type}
      class="rail-filters__input"
      name=${name}
      .checked=${filter.checked}
      @change=${filter.onChange}
    />
    <span class="rail-filters__text">${filter.label}</span>${filter.count !== undefined
      ? html`<span class="rail-filters__count">${filter.count}</span>`
      : ""}
  </label>`;
}

// One of a set: radios sharing `name`, so the browser keeps one picked and arrow keys move the pick.
export function RailFilterChoice(name: string, filter: RailFilter): TemplateResult {
  return renderRailFilter("radio", name, filter);
}

// Any of a set: a checkbox each.
export function RailFilterCheck(name: string, filter: RailFilter): TemplateResult {
  return renderRailFilter("checkbox", name, filter);
}

// Mirror ACTIVITIES_PATH and CALENDAR_PATH in routers/frontend.py.
export const ACTIVITIES_PATH = "/activities";
// Mirror ACTIVITY_FEED_PATH in routers/frontend.py.
export const ACTIVITY_FEED_PATH = "/activities.xml";
export const CALENDAR_PATH = "/calendar";
// Mirror PIPELINE_ISSUES_PATH and REPORTED_ISSUES_PATH in routers/frontend.py.
export const PIPELINE_ISSUES_PATH = "/issues/pipeline";
export const REPORTED_ISSUES_PATH = "/issues/reported";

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

// `activityCount` null until the user's changesets have loaded.
export function userSection(username: string, activityCount: number | null): SectionNavItem[] {
  return [
    { label: "profile", href: `/~${username}` },
    { label: "activity", href: `/~${username}/activity`, count: activityCount ?? undefined },
  ];
}

export function jurisdictionSection(
  jurisdictionPath: string,
  activityHref: string,
  issuesHref: string,
  permissions: object,
): SectionNavItem[] {
  const items: SectionNavItem[] = [
    { label: "details", href: `/${jurisdictionPath}` },
    { label: "activity", href: activityHref },
  ];
  if (perm(permissions, "can_view_jurisdiction_issues")) items.push({ label: "issues", href: issuesHref });
  return items;
}

export function adminSection(permissions: object): SectionNavItem[] {
  const items: SectionNavItem[] = [{ label: "users", href: "/admin/users" }];
  if (perm(permissions, "can_batch_scrape")) items.push({ label: "pipelines", href: "/pipelines" });
  if (perm(permissions, "can_view_issues_page")) {
    items.push({ label: "pipeline issues", href: PIPELINE_ISSUES_PATH });
    items.push({ label: "reported issues", href: REPORTED_ISSUES_PATH });
  }
  if (perm(permissions, "can_view_gallery_page")) items.push({ label: "components", href: "/gallery" });
  return items;
}
