import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { ISSUE_TYPE } from "../../schemas/issue-types.js";
import { fetchIssueDetails } from "../../api.js";
import { renderSegmented } from "../../components/segmented/segmented.js";
import { jurisdictionOcdidToPath } from "../../components/ocdid-utils.js";
import { TRIED_REASON_LABEL, type TriedUrl } from "../../schemas/governing-law.js";
import type { Issue } from "./issue-row.js";

const SOURCE_CONTEXT_LIMIT = 5;

const DEBUG_TAB = {
  LOG: "log",
  CONTEXT: "context",
  CACHE: "cache",
} as const;
type DebugTab = (typeof DEBUG_TAB)[keyof typeof DEBUG_TAB];

type IssueDetail = {
  changeset_id: string;
  error?: string;
  jurisdiction_name: string;
  jurisdiction_path?: string;
  url?: string;
  source_urls?: string[];
  pipeline_run_log_url?: string;
  pipeline_run_context_url?: string;
  debug_url?: string;
};

const GOVERNING_LAW_MISSES: string[] = [ISSUE_TYPE.SOURCE_BLOCKED, ISSUE_TYPE.GOVERNING_LAW_NOT_FOUND];

const triedList = (tried: TriedUrl[] | undefined) =>
  tried?.length
    ? html`<ul class="issues-page__details-tried">
        ${tried.map(
          (attempt) => html`<li>
            <a href=${attempt.url} target="_blank" rel="noopener noreferrer">${attempt.url}</a>
            ${TRIED_REASON_LABEL[attempt.reason]}
          </li>`,
        )}
      </ul>`
    : null;

const debugTabsOf = (detail: IssueDetail) =>
  [
    detail.pipeline_run_log_url && { value: DEBUG_TAB.LOG, label: "Logs" },
    detail.pipeline_run_context_url && { value: DEBUG_TAB.CONTEXT, label: "Context" },
    detail.debug_url && { value: DEBUG_TAB.CACHE, label: "Cache" },
  ].filter((tab): tab is { value: DebugTab; label: string } => Boolean(tab));

type IssueDetailsHost = HTMLElement & { issue: Issue };

function IssueDetails(host: IssueDetailsHost) {
  const issue = host.issue;
  const [sourceDetails, setSourceDetails] = useState<IssueDetail[] | null>(null);
  const [showAllDetails, setShowAllDetails] = useState(false);
  const [debugTab, setDebugTab] = useState<DebugTab | null>(null);
  const [logContent, setLogContent] = useState<string | null | undefined>(null);
  const [contextContent, setContextContent] = useState<string | null | undefined>(null);

  useEffect(() => {
    setSourceDetails([]);
    fetchIssueDetails(issue.id)
      .then((r: { data?: IssueDetail[] }) => setSourceDetails(r.data || []))
      .catch(() => setSourceDetails([]));
  }, []);

  const detail = sourceDetails?.[0] ?? null;

  useEffect(() => {
    setDebugTab(null);
    setLogContent(null);
    setContextContent(null);
  }, [detail?.changeset_id]);

  useEffect(() => {
    if (!detail) return;
    const tabKey = debugTab ?? debugTabsOf(detail)[0]?.value;
    if (tabKey === DEBUG_TAB.LOG && logContent === null && detail.pipeline_run_log_url) {
      setLogContent(undefined);
      fetch(detail.pipeline_run_log_url)
        .then((r) => r.text())
        .then((t) => setLogContent(t))
        .catch(() => setLogContent("Failed to load log."));
    }
    if (tabKey === DEBUG_TAB.CONTEXT && contextContent === null && detail.pipeline_run_context_url) {
      setContextContent(undefined);
      fetch(detail.pipeline_run_context_url)
        .then((r) => r.json())
        .then((j) => setContextContent(JSON.stringify(j, null, 2)))
        .catch(() => setContextContent("Failed to load context."));
    }
  }, [debugTab, detail?.changeset_id]);

  const data = issue.data || {};
  const newUrl = data.discovered_url || data.resolved_url;

  // The rows unique to each issue type, then the URL change any type may carry.
  const typeRows: [string, unknown][] =
    issue.issue_type === ISSUE_TYPE.PIPELINE_ERROR
      ? [["error", detail?.error && html`<code>${detail.error}</code>`]]
      : issue.issue_type === ISSUE_TYPE.DOMAIN_NAVIGATION_ERROR
        ? [
            ["failure", data.failure_reason && html`<code>${data.failure_reason}</code>`],
            ["failure source", data.failure_source && html`<code>${data.failure_source}</code>`],
          ]
        : GOVERNING_LAW_MISSES.includes(issue.issue_type)
          ? [
              ["missing", data.missing],
              ["tried", triedList(data.tried)],
            ]
          : [];
  const urlLink = (url: string) =>
    html`<a href=${url} target="_blank" rel="noopener noreferrer">${url}</a>`;
  const metaRows = [
    ...typeRows,
    ["configured url", data.original_url && urlLink(data.original_url)],
    ["new url", data.original_url && newUrl && urlLink(newUrl)],
  ].filter(([, value]) => value);

  const metaSection = metaRows.length === 0 ? null : html`
    <dl class="issues-page__details-meta">
      ${metaRows.map(([label, value]) => html`<dt>${label}</dt><dd>${value}</dd>`)}
    </dl>
  `;

  const debugTabs = detail ? debugTabsOf(detail) : [];
  const activeTab = debugTabs.find((tab) => tab.value === debugTab)?.value ?? debugTabs[0]?.value;
  const textOrLoading = (text: string | null | undefined) =>
    text == null
      ? html`<span class="issues-page__details-source-loading">Loading…</span>`
      : html`<pre class="issues-page__details-debug-pre">${text}</pre>`;

  const debugSection = !detail || debugTabs.length === 0 ? null : html`
    <div class="issues-page__details-debug">
      ${renderSegmented<DebugTab>("Run output", debugTabs, activeTab, setDebugTab)}
      ${activeTab === DEBUG_TAB.LOG ? textOrLoading(logContent) : null}
      ${activeTab === DEBUG_TAB.CONTEXT ? textOrLoading(contextContent) : null}
      ${activeTab === DEBUG_TAB.CACHE ? html`
        <p class="issues-page__details-debug-cache">
          <a href=${detail.debug_url} target="_blank" rel="noopener noreferrer">Open in R2</a>
        </p>
      ` : null}
    </div>
  `;

  const sourceSection = html`
    <div class="issues-page__details-source">
      <div class="issues-page__details-source-label">Source context</div>
      ${sourceDetails === null || sourceDetails.length === 0
        ? html`<div class="issues-page__details-source-loading">Loading…</div>`
        : html`
          ${(showAllDetails ? sourceDetails : sourceDetails.slice(0, SOURCE_CONTEXT_LIMIT)).map((d) => {
            const urls = [...new Set([d.url, ...(d.source_urls || [])].filter(Boolean))];
            return html`
              <div class="issues-page__details-source-entry">
                <div class="issues-page__details-source-header">
                  <span class="issues-page__details-source-name">${d.jurisdiction_name}</span>
                  ${d.jurisdiction_path ? html`
                    <a class="issues-page__details-source-link" href="/${jurisdictionOcdidToPath(d.jurisdiction_path)}" target="_blank" rel="noopener noreferrer">view page →</a>
                  ` : null}
                </div>
                ${urls.map((u) => html`<a class="issues-page__details-source-url" href=${u} target="_blank" rel="noopener noreferrer">${u}</a>`)}
              </div>
            `;
          })}
          ${sourceDetails.length > SOURCE_CONTEXT_LIMIT ? html`
            <button class="btn-ghost issues-page__details-source-toggle" @click=${() => setShowAllDetails(!showAllDetails)}>
              ${showAllDetails ? "Show less" : `Show all ${sourceDetails.length}`}
            </button>
          ` : null}
        `
      }
    </div>
  `;

  return html`
    <div class="issues-page__details-content">
      ${metaSection}${debugSection}${sourceSection}
    </div>
  `;
}

customElements.define(
  "issue-details",
  component(IssueDetails as unknown as () => unknown, { useShadowDOM: false }),
);
