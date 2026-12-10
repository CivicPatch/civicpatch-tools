// The outcome views' state: filters, the panel's pick and paging in the URL, the flow and the rows polled.

import { useEffect, useState } from "haunted";
import type { Ref } from "lit/directives/ref.js";
import { cancelPipelineRun, fetchPipelineFlow, fetchPipelineRunsByJurisdiction } from "../../../api.js";
import { PER_PAGE_OPTIONS } from "../../../components/pagination/index.js";
import { usePagerRef } from "../../../hooks/use-pager-ref.js";
import {
  filtersFromUrl,
  filtersToUrl,
  OutcomeList,
  rowsQuery,
  type JurisdictionPipelines,
  type OutcomeFilters,
  type PipelineFlowStep,
  type RailPicks,
} from "./outcomes-model.js";

// The rows show runs' progress, so they poll; each flow count asks every state.
const ROWS_POLL_MS = 5000;
const FLOW_POLL_MS = 30000;
const PAGE_PARAM = "runs_page";
const PER_PAGE_PARAM = "runs_per_page";
const JURISDICTION_PARAM = "jurisdiction";

function intParam(key: string, fallback: number, allowed: number[] | null = null): number {
  const value = parseInt(new URLSearchParams(window.location.search).get(key) ?? "", 10);
  if (isNaN(value) || value < 1) return fallback;
  if (allowed && !allowed.includes(value)) return fallback;
  return value;
}

function pushParams(params: URLSearchParams): void {
  window.history.pushState({}, "", `${window.location.pathname}?${params}`);
}

export interface Outcomes {
  filters: OutcomeFilters;
  setFilters: (next: OutcomeFilters) => void;
  flow: PipelineFlowStep[];
  neverRun: number;
  rows: JurisdictionPipelines[];
  rowsLoaded: boolean;
  page: number;
  perPage: number;
  totalPages: number;
  goTo: (page: number) => void;
  listRef: Ref<HTMLElement>;
  setPerPage: (perPage: number) => void;
  selected: string | null;
  select: (ocdid: string) => void;
  cancelling: Set<string>;
  cancel: (pipelineRunId: string) => void;
}

export function useOutcomes(picks: RailPicks): Outcomes {
  const [filters, setFiltersState] = useState<OutcomeFilters>(filtersFromUrl(window.location.search));
  const [flow, setFlow] = useState<PipelineFlowStep[]>([]);
  const [neverRun, setNeverRun] = useState(0);
  const [rows, setRows] = useState<JurisdictionPipelines[]>([]);
  const [rowsLoaded, setRowsLoaded] = useState(false);
  const [page, setPage] = useState(intParam(PAGE_PARAM, 1));
  const [perPage, setPerPageState] = useState(intParam(PER_PAGE_PARAM, PER_PAGE_OPTIONS[0], PER_PAGE_OPTIONS));
  const [totalPages, setTotalPages] = useState(1);
  const [selected, setSelected] = useState<string | null>(
    new URLSearchParams(window.location.search).get(JURISDICTION_PARAM),
  );
  const [cancelling, setCancelling] = useState<Set<string>>(new Set());
  const { listRef, scrollToTop } = usePagerRef<HTMLElement>();

  const loadFlow = () =>
    fetchPipelineFlow(picks.stateCode || undefined)
      .then((result: { data: PipelineFlowStep[]; never_run: number }) => {
        setFlow(result.data ?? []);
        setNeverRun(result.never_run ?? 0);
      })
      .catch(() => setFlow([]));

  const query = rowsQuery(filters, picks, page, perPage).toString();
  const listing = filters.list === OutcomeList.JURISDICTIONS;
  const loadRows = () => {
    if (!listing) return Promise.resolve();
    return fetchPipelineRunsByJurisdiction(query)
      .then((result: { data: JurisdictionPipelines[]; total_pages: number }) => {
        setRows(result.data ?? []);
        setTotalPages(result.total_pages || 1);
      })
      .catch(() => setRows([]))
      .finally(() => setRowsLoaded(true));
  };

  useEffect(() => {
    loadFlow();
    const timer = setInterval(loadFlow, FLOW_POLL_MS);
    return () => clearInterval(timer);
  }, [picks.stateCode]);

  useEffect(() => {
    setRowsLoaded(false);
    loadRows();
    const timer = setInterval(loadRows, ROWS_POLL_MS);
    return () => clearInterval(timer);
  }, [query, listing]);

  useEffect(() => {
    const onPopState = () => {
      setFiltersState(filtersFromUrl(window.location.search));
      setPage(intParam(PAGE_PARAM, 1));
      setPerPageState(intParam(PER_PAGE_PARAM, PER_PAGE_OPTIONS[0], PER_PAGE_OPTIONS));
      setSelected(new URLSearchParams(window.location.search).get(JURISDICTION_PARAM));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  // A new filter is a new list, so it starts on its first page.
  const setFilters = (next: OutcomeFilters) => {
    const params = new URLSearchParams(filtersToUrl(next, window.location.search));
    params.set(PAGE_PARAM, "1");
    pushParams(params);
    setFiltersState(next);
    setPage(1);
  };

  const goTo = (next: number) => {
    const params = new URLSearchParams(window.location.search);
    params.set(PAGE_PARAM, String(next));
    pushParams(params);
    setPage(next);
    scrollToTop();
  };

  const setPerPage = (next: number) => {
    const params = new URLSearchParams(window.location.search);
    params.set(PAGE_PARAM, "1");
    params.set(PER_PAGE_PARAM, String(next));
    pushParams(params);
    setPerPageState(next);
    setPage(1);
  };

  const select = (ocdid: string) => {
    const params = new URLSearchParams(window.location.search);
    params.set(JURISDICTION_PARAM, ocdid);
    pushParams(params);
    setSelected(ocdid);
  };

  const cancel = async (pipelineRunId: string) => {
    setCancelling((prev) => new Set(prev).add(pipelineRunId));
    try {
      await cancelPipelineRun(pipelineRunId);
      loadRows();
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

  return {
    filters,
    setFilters,
    flow,
    neverRun,
    rows,
    rowsLoaded,
    page,
    perPage,
    totalPages,
    goTo,
    listRef,
    setPerPage,
    selected,
    select,
    cancelling,
    cancel,
  };
}
