import "./source-content-debug-modal.css";
import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { buildSourceUrlMap, sourceKey } from "../../utils/source-color-utils.js";
import { MODAL_SIZE_WIDE } from "../basic/modal.js";
import "../basic/modal.js";
import { renderSegmented } from "../segmented/segmented.js";
import { pageText } from "./page-text.js";
import { dateStringToFriendly } from "../../utils/date-utils.js";

// `markdown` and `html` are the debug bucket's copies of the page: what the pipeline read, and
// what it fetched. Admins only; null for everyone else, who never open this modal. `cached_at`
// and `is_cached_by_this_scrape` say whether the copy in front of the reviewer is this scrape's.
export type SourceContentUrl = {
  url: string;
  markdown: string | null;
  html: string | null;
  cached_at: string | null;
  is_cached_by_this_scrape: boolean;
};

type SourceContentDebugModalHost = HTMLElement & {
  sourceContentUrls: SourceContentUrl[] | null;
};

type PageCopies = { fetched: string; read: string };

const NO_COPIES: PageCopies = { fetched: "", read: "" };
const FAILED_TO_LOAD = "Failed to load.";

async function fetchText(url: string | null): Promise<string> {
  if (!url) return "";
  const response = await fetch(url);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.text();
}

async function loadCopies(source: SourceContentUrl): Promise<PageCopies> {
  const [fetchedHtml, read] = await Promise.all([
    fetchText(source.html).catch(() => null),
    fetchText(source.markdown).catch(() => FAILED_TO_LOAD),
  ]);
  return {
    fetched: fetchedHtml === null ? FAILED_TO_LOAD : pageText(fetchedHtml),
    read,
  };
}

function SourceContentDebugModal(host: SourceContentDebugModalHost) {
  const sourceContentUrls = host.sourceContentUrls ?? [];
  const [debugTab, setDebugTab] = useState(0);
  const [copies, setCopies] = useState<PageCopies>(NO_COPIES);

  const safeTab = sourceContentUrls.length > 0
    ? Math.min(debugTab, sourceContentUrls.length - 1)
    : 0;

  useEffect(() => {
    setCopies(NO_COPIES);
    if (sourceContentUrls.length === 0) return;
    let isMounted = true;
    loadCopies(sourceContentUrls[safeTab]).then((loaded) => {
      if (isMounted) setCopies(loaded);
    });
    return () => { isMounted = false; };
  }, [safeTab, sourceContentUrls]);

  const handleClose = () =>
    host.dispatchEvent(new CustomEvent("modal-close", { bubbles: true, composed: true }));

  if (sourceContentUrls.length === 0) return html``;

  const urlMap = buildSourceUrlMap(sourceContentUrls);
  const tabs = sourceContentUrls.map(({ url }, index) => {
    const entry = urlMap.get(url)!;
    return {
      value: index,
      label: html`<span class=${entry.colorClass}>${entry.number}</span> ${sourceKey(url)}`,
    };
  });

  const content = html`
    ${renderSegmented<number>("Source", tabs, safeTab, (index) => setDebugTab(index))}
    <p class="source-content-debug-modal__links">
      <a href=${sourceContentUrls[safeTab].url} target="_blank" rel="noopener noreferrer">Live page</a>
    </p>
    ${sourceContentUrls[safeTab].cached_at &&
    !sourceContentUrls[safeTab].is_cached_by_this_scrape
      ? html`<p class="source-content-debug-modal__stale">
          not read by this scrape — page as of
          ${dateStringToFriendly(sourceContentUrls[safeTab].cached_at)}
        </p>`
      : null}
    <div class="source-content-debug-modal__columns">
      <section class="source-content-debug-modal__column">
        <h3 class="source-content-debug-modal__heading">
          Page text
          ${sourceContentUrls[safeTab].html
            ? html`<a
                class="source-content-debug-modal__source"
                href=${sourceContentUrls[safeTab].html}
                target="_blank"
                rel="noopener noreferrer"
              >Fetched HTML</a>`
            : null}
        </h3>
        <pre class="source-content-debug-modal__text">${copies.fetched}</pre>
      </section>
      <section class="source-content-debug-modal__column">
        <h3 class="source-content-debug-modal__heading">Markdown the pipeline read</h3>
        <pre class="source-content-debug-modal__text">${copies.read}</pre>
      </section>
    </div>
  `;

  return html`
    <civ-modal
      .heading=${"Source content"}
      .content=${content}
      .modalProps=${{ open: true, onClose: handleClose, size: MODAL_SIZE_WIDE }}
    ></civ-modal>
  `;
}

customElements.define(
  "source-content-debug-modal",
  component(SourceContentDebugModal as unknown as () => unknown, { useShadowDOM: false }),
);
