// Each jurisdiction with a run in flight, its three pipelines side by side. Owns its paging,
// polling and cancel; the page passes the state and the pipeline pick, which narrows the rows.

import "../../../components/panel/panel.css";
import "../../../components/action-btn/action-btn.css";
import "./jurisdiction-runs.css";
import { html, nothing } from "lit-html";
import { component, useEffect, useState } from "haunted";
import { ref } from "lit/directives/ref.js";
import { cancelPipelineRun, fetchPipelineRunsByJurisdiction } from "../../../api.js";
import { jurisdictionOcdidToPath } from "../../../components/ocdid-utils.js";
import { Pagination, PER_PAGE_OPTIONS } from "../../../components/pagination/index.js";
import { pane } from "../../../components/panel/pane.js";
import { usePagerRef } from "../../../hooks/use-pager-ref.js";
import { PIPELINE_LABELS, type PipelineKind } from "../../../schemas/pipeline-kinds.js";
import { PipelineStage } from "../../../schemas/pipeline-stage.js";
import {
  STAGE_WORD,
  cellDetail,
  rowsFor,
  type JurisdictionPipelines,
  type PipelineCell,
} from "./jurisdiction-runs-model.js";

const POLL_MS = 5000;
const PAGE_PARAM = "runs_page";
const PER_PAGE_PARAM = "runs_per_page";

type JurisdictionRunsHost = HTMLElement & {
  stateCode: string;
  picked: PipelineKind | null;
  canCancel: boolean;
};

function intParam(key: string, fallback: number, allowed: number[] | null = null): number {
  const value = parseInt(new URLSearchParams(window.location.search).get(key) ?? "", 10);
  if (isNaN(value) || value < 1) return fallback;
  if (allowed && !allowed.includes(value)) return fallback;
  return value;
}

function setPagingInUrl(page: number, perPage: number): void {
  const params = new URLSearchParams(window.location.search);
  params.set(PAGE_PARAM, String(page));
  params.set(PER_PAGE_PARAM, String(perPage));
  window.history.pushState({}, "", `${window.location.pathname}?${params}`);
}

function JurisdictionRuns(host: JurisdictionRunsHost) {
  const { stateCode, picked, canCancel } = host;
  const [rows, setRows] = useState<JurisdictionPipelines[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [page, setPage] = useState(intParam(PAGE_PARAM, 1));
  const [perPage, setPerPage] = useState(intParam(PER_PAGE_PARAM, PER_PAGE_OPTIONS[0], PER_PAGE_OPTIONS));
  const [totalPages, setTotalPages] = useState(1);
  const [cancelling, setCancelling] = useState<Set<string>>(new Set());
  const { listRef, scrollToTop } = usePagerRef();

  const load = () => {
    fetchPipelineRunsByJurisdiction(stateCode || undefined, page, perPage)
      .then((result: { data: JurisdictionPipelines[]; total_pages: number }) => {
        setRows(result.data ?? []);
        setTotalPages(result.total_pages || 1);
      })
      .catch(() => setRows([]))
      .finally(() => setLoaded(true));
  };

  useEffect(() => {
    const onPopState = () => {
      setPage(intParam(PAGE_PARAM, 1));
      setPerPage(intParam(PER_PAGE_PARAM, PER_PAGE_OPTIONS[0], PER_PAGE_OPTIONS));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  // Always, not only while runs exist: a batch registers its runs after Run now returns.
  useEffect(() => {
    load();
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [stateCode, page, perPage]);

  const handleCancel = async (pipelineRunId: string) => {
    setCancelling((prev) => new Set(prev).add(pipelineRunId));
    try {
      await cancelPipelineRun(pipelineRunId);
      load();
    } catch {
      // Left on screen so it can be tried again.
    } finally {
      setCancelling((prev) => {
        const next = new Set(prev);
        next.delete(pipelineRunId);
        return next;
      });
    }
  };

  const goTo = (next: number) => {
    setPagingInUrl(next, perPage);
    setPage(next);
    scrollToTop();
  };

  const handlePerPage = (next: number) => {
    setPagingInUrl(1, next);
    setPerPage(next);
    setPage(1);
  };

  const renderCell = (cells: PipelineCell[], index: number) => {
    const cell = cells[index];
    const runId = cell.pipeline_run_id;
    const isCancelling = runId !== null && cancelling.has(runId);
    return html`<span class="jurisdiction-runs__cell jurisdiction-runs__cell--${cell.stage}">
      <span class="jurisdiction-runs__word">${isCancelling ? "cancelling" : STAGE_WORD[cell.stage]}</span>
      ${cell.stage === PipelineStage.RUNNING
        ? html`<span class="jurisdiction-runs__bar"><i style="width:${cell.progress ?? 0}%"></i></span>`
        : nothing}
      <span>${cellDetail(cells, index, new Date())}</span>
      ${canCancel && runId !== null
        ? html`<button
            class="civ-action-btn civ-action-btn--danger jurisdiction-runs__cancel"
            ?disabled=${isCancelling}
            @click=${() => handleCancel(runId)}
          >cancel</button>`
        : nothing}
    </span>`;
  };

  const renderRow = (row: JurisdictionPipelines) => html`
    <div class="jurisdiction-runs__row">
      <span class="jurisdiction-runs__who">
        <a href="/${jurisdictionOcdidToPath(row.jurisdiction_ocdid)}">${row.jurisdiction_name}</a>
        <span class="jurisdiction-runs__state">${row.state}</span>
      </span>
      ${row.cells.map((_, index) => renderCell(row.cells, index))}
    </div>
  `;

  if (loaded && rows.length === 0) return html`<p class="pipelines-page__empty">No runs in progress.</p>`;

  const pager = Pagination({
    page,
    totalPages,
    onPrevious: () => goTo(page - 1),
    onNext: () => goTo(page + 1),
    perPage,
    onPerPageChange: handlePerPage,
  });
  const shown = rowsFor(rows, picked);
  const scope = picked === null ? "" : `, ${PIPELINE_LABELS[picked].toLowerCase()} running`;
  return pane(
    html`<b>running</b><span class="pane__title-right">${shown.length} jurisdictions on this page${scope}</span>`,
    null,
    html`${pager}
      <div class="jurisdiction-runs">
        <div class="jurisdiction-runs__row jurisdiction-runs__row--head">
          <span>jurisdiction</span>
          ${rows[0]?.cells.map((cell, index) => html`<span>${index + 1} ${PIPELINE_LABELS[cell.kind].toLowerCase()}</span>`) ?? nothing}
        </div>
        ${shown.map(renderRow)}
      </div>
      ${pager}`,
    ref(listRef),
  );
}

customElements.define(
  "civ-jurisdiction-runs",
  component(JurisdictionRuns as unknown as () => unknown, { useShadowDOM: false }),
);
