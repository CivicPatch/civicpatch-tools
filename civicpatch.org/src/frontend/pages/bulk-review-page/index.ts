import "./bulk-review-page.css";
import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { useAuth } from "../../hooks/useAuth.js";
import {
  dismissReviewSelection,
  fetchPullRequestsWithData,
  fetchStateRollup,
  publishReviewSelection,
} from "../../api.js";
import "./bulk-review-list.js";
import type { QueueRow } from "./bulk-review-list.js";
import type { PublishResult } from "../import-page/import-types.js";
import {
  PageLinks,
  SectionNav,
  SectionNavGroup,
  CURRENT_ITEM,
  manageSection,
} from "../../components/section-nav/index.js";
import { stateLabelForCode } from "../../components/ocdid-utils.js";
import { PER_PAGE_OPTIONS } from "../../components/pagination/index.js";
import { useSummary } from "../../hooks/useSummary.js";

function getIntParam(key: string, fallback: number, allowed: number[] | null = null): number {
  const val = parseInt(new URLSearchParams(window.location.search).get(key) ?? "", 10);
  if (isNaN(val) || val < 1) return fallback;
  if (allowed && !allowed.includes(val)) return fallback;
  return val;
}

const STATE_QUERY_KEY = "state";

function getStateFromUrl(): string {
  const val = new URLSearchParams(window.location.search).get(STATE_QUERY_KEY);
  return val ? val.toLowerCase() : "";
}

const PAGE_PATH = "/bulk-review";
// The rail's waiting counts come from the state rollup; its window does not touch `to_review`.
const ROLLUP_WINDOW_DAYS = 30;

interface StateWaiting {
  state: string;
  to_review: number;
}

// Every state by default: an unfiltered queue is a valid worklist, so no fallback to the navbar's state.
const stateHref = (code: string) => (code ? `${PAGE_PATH}?${STATE_QUERY_KEY}=${code}` : PAGE_PATH);

function stateRail(waiting: StateWaiting[], current: string) {
  const states = waiting
    .filter((row) => row.to_review > 0 || row.state === current)
    .sort((a, b) => stateLabelForCode(a.state).localeCompare(stateLabelForCode(b.state)))
    .map((row) => ({
      label: stateLabelForCode(row.state),
      href: stateHref(row.state),
      count: row.to_review || undefined,
    }));
  return SectionNavGroup(
    "state",
    [{ label: "all states", href: PAGE_PATH }, ...states],
    stateHref(current),
    CURRENT_ITEM,
  );
}

function setPrParamsInUrl(page: number, perPage: number): void {
  const params = new URLSearchParams(window.location.search);
  params.set("pr_page", String(page));
  params.set("pr_per_page", String(perPage));
  window.history.pushState({}, "", `${window.location.pathname}?${params}`);
}

function BulkReviewPage() {
  const { permissions } = useAuth();
  const [stateCode] = useState(getStateFromUrl());
  const [waiting, setWaiting] = useState<StateWaiting[]>([]);
  useEffect(() => {
    fetchStateRollup(ROLLUP_WINDOW_DAYS)
      .then(setWaiting)
      .catch(() => setWaiting([]));
  }, []);
  // Global, not scoped to this page's own state filter — the sidebar badge is a
  // constant "how much is waiting overall" figure, the same wherever it appears.
  const globalSummary = useSummary(true, "");
  const [rows, setRows] = useState<QueueRow[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<PublishResult[]>([]);
  // Bumped after a publish or dismiss: the pool has changed, so the page is re-read.
  const [reloads, setReloads] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(getIntParam("pr_page", 1));
  const [perPage, setPerPage] = useState(getIntParam("pr_per_page", PER_PAGE_OPTIONS[0], PER_PAGE_OPTIONS));
  const [totalPages, setTotalPages] = useState(1);

  useEffect(() => {
    const onPopState = () => {
      setPage(getIntParam("pr_page", 1));
      setPerPage(getIntParam("pr_per_page", PER_PAGE_OPTIONS[0], PER_PAGE_OPTIONS));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchPullRequestsWithData(stateCode, page, perPage)
      .then((result: { data?: QueueRow[]; total_pages?: number }) => {
        setRows(result.data || []);
        setTotalPages(result.total_pages || 1);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [stateCode, page, perPage, reloads]);

  const decide = async (action: (ids: string[]) => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await action(selected);
      setSelected([]);
      setReloads(reloads + 1);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  };

  const handlePublish = () =>
    decide(async (ids) => {
      const { data } = await publishReviewSelection(ids);
      setResults(data);
    });

  const handleDismiss = () =>
    decide(async (ids) => {
      await dismissReviewSelection(ids);
      setResults([]);
    });

  const handleSelection = (e: CustomEvent<{ selected: string[] }>) =>
    setSelected(e.detail.selected);

  const handlePageChange = (newPage: number) => {
    setPrParamsInUrl(newPage, perPage);
    setPage(newPage);
    setSelected([]);
  };

  const handlePerPageChange = (newPerPage: number) => {
    setPrParamsInUrl(1, newPerPage);
    setPerPage(newPerPage);
    setPage(1);
    setSelected([]);
  };

  const failed = results.filter((result) => !result.published);

  return html`
    <main class="bulk-review page-content" data-layout="mux">
      ${PageLinks("manage", manageSection(permissions, globalSummary?.open_prs), PAGE_PATH)}
      <div class="sectioned">
        <div class="sectioned__rail">${SectionNav("manage", stateRail(waiting, stateCode))}</div>
        <div class="secbody">
          <div class="page-head">
            <h1 class="page-head__title">Bulk review</h1>
          </div>
          ${results.length
            ? html`<section class="bulk-review__results">
                <p>Published ${results.length - failed.length} of ${results.length}.</p>
                ${failed.map(
                  (result) => html`<p class="bulk-review__failure">
                    ${result.jurisdiction_ocdid}: ${result.error}
                  </p>`,
                )}
              </section>`
            : null}

          <bulk-review-list
            .rows=${rows}
            .selected=${selected}
            .busy=${busy}
            .loading=${loading}
            .error=${error}
            .page=${page}
            .perPage=${perPage}
            .totalPages=${totalPages}
            .onPageChange=${handlePageChange}
            .onPerPageChange=${handlePerPageChange}
            @selection-change=${handleSelection}
            @publish-selection=${handlePublish}
            @dismiss-selection=${handleDismiss}
          ></bulk-review-list>
        </div>
      </div>
    </main>
  `;
}

customElements.define("bulk-review-page", component(BulkReviewPage, { useShadowDOM: false }));
export default BulkReviewPage;
