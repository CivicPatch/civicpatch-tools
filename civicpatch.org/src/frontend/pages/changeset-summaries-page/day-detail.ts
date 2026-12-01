// One calendar day opened under its week: the changesets the day's cell counts, a page at a time.

import { component, useEffect, useState } from "haunted";
import { html } from "lit-html";
import { fetchStateDay } from "../../api.js";
import { Pagination } from "../../components/pagination/index.js";
import { renderInlineDetail } from "../../components/inline-detail/inline-detail.js";
import { jurisdictionOcdidToPath } from "../../components/ocdid-utils.js";
import { hostDispatch } from "../../utils/host-dispatch.js";
import {
  CHANGESET_OUTCOME_LABELS,
  type ChangesetOutcome,
} from "../../schemas/changeset-outcome.js";
import { changesetKindLabel } from "../user-profile-page/shared.js";
import { longDate } from "./month-model.js";

const CLOSE_EVENT = "close";
const PAGE_SIZE = 25;

interface DayChangeset {
  changeset_id: string;
  created_at: string;
  jurisdiction_ocdid: string;
  name: string | null;
  kind: string;
  outcome: ChangesetOutcome;
  dismissed_reason: string | null;
}

interface DayPage {
  total: number;
  rows: DayChangeset[];
}

interface DayDetailProps extends HTMLElement {
  day: string;
  state: string | null;
}

const timeOf = (iso: string) =>
  new Date(iso).toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });

function renderRow(row: DayChangeset) {
  return html`<tr>
    <td class="cs-detail__time">${timeOf(row.created_at)}</td>
    <td>
      <a href="/${jurisdictionOcdidToPath(row.jurisdiction_ocdid)}">${row.name ?? row.jurisdiction_ocdid}</a>
    </td>
    <td>${changesetKindLabel(row.kind)}</td>
    <td class="cs-outcome cs-outcome--${row.outcome}">${CHANGESET_OUTCOME_LABELS[row.outcome]}</td>
    <td>${row.dismissed_reason ?? ""}</td>
  </tr>`;
}

function renderTable(page: DayPage) {
  if (!page.total) return html`<p class="cs-note">Nothing ran this day.</p>`;
  return html`<table class="cs-detail__table" aria-label="changesets that day">
    <thead>
      <tr><th>at (UTC)</th><th>jurisdiction</th><th>kind</th><th>outcome</th><th>reason</th></tr>
    </thead>
    <tbody>${page.rows.map(renderRow)}</tbody>
  </table>`;
}

function CivCalendarDay(host: DayDetailProps) {
  const { day, state } = host;
  const [pageNumber, setPageNumber] = useState(1);
  const [page, setPage] = useState<DayPage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(null);
    setError(null);
    fetchStateDay(day, state, PAGE_SIZE, (pageNumber - 1) * PAGE_SIZE)
      .then(setPage)
      .catch((err: Error) => setError(err.message));
  }, [day, state, pageNumber]);

  const handleClose = () => hostDispatch(host, CLOSE_EVENT);
  const totalPages = page ? Math.max(1, Math.ceil(page.total / PAGE_SIZE)) : 1;
  const count = page ? `, ${page.total} changeset${page.total === 1 ? "" : "s"}` : "";
  const body = error
    ? html`<p class="cs-note">${error}</p>`
    : page
      ? html`${renderTable(page)}
        ${totalPages > 1
          ? Pagination({
              page: pageNumber,
              totalPages,
              onPrevious: () => setPageNumber(pageNumber - 1),
              onNext: () => setPageNumber(pageNumber + 1),
            })
          : ""}`
      : html`<p class="cs-note">Loading…</p>`;
  return renderInlineDetail(`${longDate(day)}${count}`, "close", handleClose, body);
}

customElements.define(
  "civ-calendar-day",
  component(CivCalendarDay as any, { useShadowDOM: false }),
);
