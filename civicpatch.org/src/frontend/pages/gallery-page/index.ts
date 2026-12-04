// A catalog of the shared components, rendered live — not a second copy of their markup.
// Built because the wire demo is exactly that second copy, and today's bugs were mostly
// "fixed here, forgot to sync there." This renders the real custom elements, so nothing here
// can drift from what a page actually ships.

import { component, useState } from "haunted";
import { html } from "lit-html";
import "./gallery-page.css";
import "../../components/panel/panel.css";
import "../../components/status-badge.js";
import "../../components/confirm-modal/confirm-modal.ts";
import "../../components/status-toast/status-toast.js";
import "../../components/status-toast/status-toast.css";
import { Pagination } from "../../components/pagination/index.js";
import {
  PageLinks,
  SectionNav,
  adminSection,
  SectionNavGroup,
  CURRENT_ITEM,
  RailFilterGroup,
  RailFilterChoice,
} from "../../components/section-nav/index.js";
import { useAuth } from "../../hooks/useAuth.js";
import { useToast } from "../../hooks/use-toast.js";
import { renderPersonCardGrid } from "../../components/people/person-card-grid.js";
import {
  PersonStatus,
  type PersonCard,
  type PersonStatusKey,
} from "../../components/people/person-cards.js";
import type { RoleOption } from "../../components/posts-list/posts-model.js";
// Diff-chip classes are page-scoped to activity-page — imported here, not copied, so this
// section can never show something the real page does not.
import "../activity-page/activity-page.css";
import { renderSection } from "./gallery-section.js";
import { renderButtons, renderFormFields, renderSegmentedSection, renderStatusWords } from "./gallery-controls.js";
import { renderActivityRows, renderStatCards, renderStreakGraph } from "./gallery-lists.js";

function renderPanel() {
  return renderSection(
    "Panel",
    html`
      <div class="pane" style="max-width: 24rem">
        <div class="pane__title">
          <b>caption</b>
          <span class="pane__title-right">12</span>
        </div>
        <p>Body content sits below the caption, on a hairline.</p>
      </div>
    `,
  );
}

function renderSectionNav() {
  return renderSection(
    "SectionNav",
    html`
      ${PageLinks(
        "example",
        [
          { label: "first page", href: "#a" },
          { label: "second page", href: "#b" },
        ],
        "#a",
      )}
      <div class="sectioned gallery-page__sectioned-demo">
        <div class="sectioned__rail">${SectionNav(
          "example",
          SectionNavGroup(
            "on this page",
            [
              { label: "first section", href: "#a" },
              { label: "second section", href: "#b" },
            ],
            "",
            CURRENT_ITEM,
          ),
        )}</div>
        <div class="secbody">
          <p>The page's own tools sit in the rail; its sibling pages sit above both.</p>
        </div>
      </div>
    `,
  );
}

function renderPagination() {
  const [page, setPage] = useState(2);
  return renderSection(
    "Pagination",
    html`
      ${Pagination({
        page,
        totalPages: 5,
        onPrevious: () => setPage(Math.max(1, page - 1)),
        onNext: () => setPage(Math.min(5, page + 1)),
        perPage: 25,
        onPerPageChange: () => {},
      })}
    `,
  );
}

function renderStatusBadges() {
  return renderSection(
    "Status badges",
    html`
      <div class="gallery-page__row">
        <civ-status-badge label="3 to review" bg="var(--badge-warning-fill)" color="var(--badge-warning-ink)"></civ-status-badge>
        <civ-status-badge label="2 dismissed" bg="var(--badge-error-fill)" color="var(--badge-error-ink)"></civ-status-badge>
        <civ-status-badge label="5 published" bg="var(--badge-success-fill)" color="var(--badge-success-ink)"></civ-status-badge>
        <civ-status-badge label="1 roster edit" bg="var(--surface-2)" color="var(--text-muted)"></civ-status-badge>
      </div>
    `,
  );
}

function renderDiffChips() {
  return renderSection(
    "Diff chips (activity rows)",
    html`
      <div class="activity-row__diff">
        <span class="activity-row__chip activity-row__chip--removed">council-4@seattle.gov</span>
        <span class="activity-row__chip activity-row__chip--added">council-8@seattle.gov</span>
      </div>
      <div class="activity-row__diff" style="margin-top: 0.5rem">
        <span class="activity-row__before">Jane</span>
        <i class="fa-solid fa-arrow-right"></i>
        <span class="activity-row__after">Jane Doe</span>
      </div>
    `,
  );
}

function renderStatusToast() {
  const { toast, showSuccess, showError, dismissToast } = useToast();
  return renderSection(
    "Status toast",
    html`
      <button class="btn btn-sm" @click=${() => showSuccess("Rollback applied.")}>
        Show success
      </button>
      <button class="btn btn-sm" @click=${() => showError("Rollback failed: Nothing to roll back")}>
        Show error
      </button>
      ${toast
        ? html`<status-toast .toast=${toast} .onDismiss=${dismissToast}></status-toast>`
        : ""}
    `,
  );
}

function renderConfirmModal() {
  const [open, setOpen] = useState(false);
  return renderSection(
    "Confirm modal",
    html`
      <button class="btn btn-sm" @click=${() => setOpen(true)}>Open confirm modal</button>
      ${open
        ? html`<civ-confirm-modal
            .heading=${"Scrape WA?"}
            .message=${"Scrapes every jurisdiction in WA that is due. This is example copy, not a real action."}
            .confirmLabel=${"Start scraping"}
            .variant=${"danger"}
            @confirm=${() => setOpen(false)}
            @cancel=${() => setOpen(false)}
          ></civ-confirm-modal>`
        : ""}
    `,
  );
}

const SAMPLE_ROLES: RoleOption[] = [{ id: "member", label: "member" }];

function sampleCard(
  personId: string,
  name: string,
  status: PersonStatusKey,
  phone: string,
  newPhone: string = phone,
): PersonCard {
  const oldRecord = status === PersonStatus.ADDED ? null : { id: personId, name, phones: [phone] };
  return {
    personId,
    status,
    oldRecord,
    newRecord: { id: personId, name, phones: [newPhone] },
    surviving: [],
    issues: [],
  };
}

function renderPersonCards() {
  return renderSection(
    "person card: unchanged, changed, added",
    renderPersonCardGrid(
      [
        sampleCard("p1", "Ada Two-Body", PersonStatus.UNCHANGED, "(555) 555-0101"),
        sampleCard("p2", "Bo Council-Only", PersonStatus.CHANGED, "(555) 555-0102", "(555) 555-0199"),
        sampleCard("p3", "Cy New-Hire", PersonStatus.ADDED, "(555) 555-0103"),
      ],
      SAMPLE_ROLES,
    ),
  );
}

const FAMILIES = [
  { id: "panel", label: "panel" },
  { id: "navigation", label: "navigation" },
  { id: "controls", label: "buttons and fields" },
  { id: "badges", label: "tags and badges" },
  { id: "lists", label: "lists and stats" },
  { id: "modals", label: "modals and toast" },
  { id: "cards", label: "person card" },
] as const;

type FamilyId = (typeof FAMILIES)[number]["id"];

function GalleryPage() {
  const { permissions } = useAuth();
  const [family, setFamily] = useState<FamilyId>("panel");
  // Every section renders on every pass, because each one holds its own hooks; the family only
  // decides which of them reach the page.
  const sections: Record<FamilyId, unknown> = {
    panel: renderPanel(),
    navigation: [renderSectionNav(), renderPagination()],
    controls: [renderButtons(), renderFormFields(), renderSegmentedSection()],
    badges: [renderStatusBadges(), renderStatusWords(), renderDiffChips()],
    lists: [renderActivityRows(), renderStatCards(), renderStreakGraph()],
    modals: [renderStatusToast(), renderConfirmModal()],
    cards: renderPersonCards(),
  };
  return html`
    <main class="gallery-page page-content" data-layout="mux">
      ${PageLinks("admin", adminSection(permissions), "/gallery")}
      <div class="page-head">
        <h1 class="page-head__title">Components</h1>
      </div>
      <div class="sectioned">
        <div class="sectioned__rail">
          <div class="rail-filters">
            ${RailFilterGroup(
              "families",
              FAMILIES.map((item) =>
                RailFilterChoice("gallery-family", {
                  label: item.label,
                  checked: item.id === family,
                  onChange: () => setFamily(item.id),
                }),
              ),
            )}
          </div>
        </div>
        <div class="secbody">${sections[family]}</div>
      </div>
    </main>
  `;
}

customElements.define("gallery-page", component(GalleryPage as any, { useShadowDOM: false }));
