// The jurisdiction record's own sections: the scrape's flag and the details panel.

import { html, nothing } from "lit-html";

// Issues nobody acts on from this page. A missing wikipedia link and a GEOID
// suffix-fallback match are both upstream matching noise, not something a
// maintainer fixes here, so surfacing them as a warning is pure cost. The
// GEOID case still explains itself — see the "Notes" row in the details panel.
const SUPPRESSED_ISSUES = new Set(["no_wiki_match", "geoid_mismatch"]);

// data.issues names a problem the scrape already detected; generated_comments
// explains it. Neither has ever been rendered, so both surface here.
export function renderDataFlag(data: any) {
  const issues: string[] = (data?.issues ?? []).filter(
    (issue: string) => !SUPPRESSED_ISSUES.has(issue),
  );
  if (!issues.length) return nothing;
  const title = issues.map((issue) => issue.replace(/_/g, " ")).join(", ");

  return html`
    <div class="data-flag">
      <i
        class="fa-solid fa-triangle-exclamation data-flag__icon"
        aria-hidden="true"
      ></i>
      <div>
        <p class="data-flag__title">${title}</p>
        ${data?.generated_comments
          ? html`<p class="data-flag__body">${data.generated_comments}</p>`
          : nothing}
      </div>
    </div>
  `;
}

// A section, not a disclosure: this is what the record *is*, so it is always on
// screen. Only scrape history — an archive — stays collapsible.
export function renderDetailsSection(
  jurisdictionData: any,
  canEditPermission: boolean,
  onSave: (form: any) => Promise<any>,
  onGovernmentFormChange: (value: string) => Promise<void>,
  blockedReason: string | null,
) {
  return html`
    <section class="pane">
      <civ-jurisdiction-details
        .data=${jurisdictionData?.data}
        .governmentForm=${jurisdictionData?.government_form}
        .governmentFormOptions=${jurisdictionData?.government_form_options ?? []}
        .openPullRequestUrl=${jurisdictionData?.open_pull_request_url ?? null}
        .canEditPermission=${canEditPermission}
        .onSave=${onSave}
        .onGovernmentFormChange=${onGovernmentFormChange}
        .blockedReason=${blockedReason}
      ></civ-jurisdiction-details>
    </section>
  `;
}
