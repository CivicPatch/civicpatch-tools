// One calendar day opened under its week: the pipeline runs the day's cell counts, a page at a time.

import { component, useEffect, useState } from "haunted";
import { html, nothing } from "lit-html";
import { fetchRunDay } from "../../api.js";
import { Pagination } from "../../components/pagination/index.js";
import { renderInlineDetail } from "../../components/inline-detail/inline-detail.js";
import {
  jurisdictionOcdidToPath,
  jurisdictionOcdidToState,
} from "../../components/ocdid-utils.js";
import { hostDispatch } from "../../utils/host-dispatch.js";
import { PIPELINE_LABELS, type PipelineKind } from "../../schemas/pipeline-kinds.js";
import { PipelineRunStatus } from "../../schemas/pipeline-run-status.js";
import { longDate } from "./month-model.js";

const CLOSE_EVENT = "close";
const PAGE_SIZE = 25;
const STILL_RUNNING = "running";

interface DayRun {
  pipeline_run_id: string;
  created_at: string;
  finished_at: string | null;
  jurisdiction_ocdid: string;
  name: string | null;
  kind: PipelineKind;
  status: string | null;
}

interface DayPage {
  total: number;
  rows: DayRun[];
}

interface DayDetailProps extends HTMLElement {
  day: string;
}

const timeOf = (iso: string) =>
  new Date(iso).toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });

const endOf = (row: DayRun) =>
  row.finished_at === null ? STILL_RUNNING : (row.status ?? "").toLowerCase();

function renderRow(row: DayRun) {
  const failed = row.status === PipelineRunStatus.ERROR;
  return html`<tr>
    <td class="cs-detail__time">${timeOf(row.created_at)}</td>
    <td>${jurisdictionOcdidToState(row.jurisdiction_ocdid).toUpperCase()}</td>
    <td>
      <a href="/${jurisdictionOcdidToPath(row.jurisdiction_ocdid)}"
        >${row.name ?? row.jurisdiction_ocdid}</a
      >
    </td>
    <td>${PIPELINE_LABELS[row.kind]}</td>
    <td class=${failed ? "cs-detail__failed" : ""}>${endOf(row)}</td>
  </tr>`;
}

function renderTable(page: DayPage) {
  if (!page.total) return html`<p class="cs-note">Nothing ran this day.</p>`;
  return html`<table class="cs-detail__table" aria-label="pipeline runs that day">
    <thead>
      <tr>
        <th>at (UTC)</th>
        <th>state</th>
        <th>jurisdiction</th>
        <th>pipeline</th>
        <th>status</th>
      </tr>
    </thead>
    <tbody>
      ${page.rows.map(renderRow)}
    </tbody>
  </table>`;
}

// What is on screen; it stays while the next day or page loads, so the grid moves once.
interface Shown {
  day: string;
  pageNumber: number;
  page: DayPage;
}

function CivCalendarDay(host: DayDetailProps) {
  const { day } = host;
  const [paging, setPaging] = useState({ day, pageNumber: 1 });
  const [shown, setShown] = useState<Shown | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pageNumber = paging.day === day ? paging.pageNumber : 1;

  useEffect(() => {
    let superseded = false;
    setError(null);
    fetchRunDay(day, PAGE_SIZE, (pageNumber - 1) * PAGE_SIZE)
      .then((page: DayPage) => {
        if (!superseded) setShown({ day, pageNumber, page });
      })
      .catch((err: Error) => {
        if (!superseded) setError(err.message);
      });
    return () => {
      superseded = true;
    };
  }, [day, pageNumber]);

  const handleClose = () => hostDispatch(host, CLOSE_EVENT);
  if (error) {
    return renderInlineDetail(
      longDate(day),
      "close",
      handleClose,
      html`<p class="cs-note">${error}</p>`,
    );
  }
  if (!shown) return nothing;
  const { page } = shown;
  const totalPages = Math.max(1, Math.ceil(page.total / PAGE_SIZE));
  const count = `, ${page.total} run${page.total === 1 ? "" : "s"}`;
  const pagination =
    totalPages > 1
      ? Pagination({
          page: shown.pageNumber,
          totalPages,
          onPrevious: () =>
            setPaging({ day, pageNumber: shown.pageNumber - 1 }),
          onNext: () => setPaging({ day, pageNumber: shown.pageNumber + 1 }),
        })
      : "";
  const body = html`${renderTable(page)} ${pagination}`;
  return renderInlineDetail(
    `${longDate(shown.day)}${count}`,
    "close",
    handleClose,
    body,
  );
}

customElements.define(
  "civ-calendar-day",
  component(CivCalendarDay as any, { useShadowDOM: false }),
);
