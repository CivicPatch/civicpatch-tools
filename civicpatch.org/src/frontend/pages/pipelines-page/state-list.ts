// The state list: one row per state for the picked pipeline, with its column header.

import { html, nothing } from "lit-html";
import { PipelineKind } from "../../schemas/pipeline-kinds.js";
import {
  describeAnchor,
  describeBudget,
  describeCadence,
  describeNextPass,
  describeNextRun,
  describePerRun,
  type GlobalPanel,
  type PassAverages,
  type PipelinePanel,
} from "./pipeline-settings.js";
import { INLINE_DETAIL_OWNER } from "../../components/inline-detail/inline-detail.js";
import { openRowLink } from "../../utils/row-link.js";

// The rail's states link here.
export const stateRowId = (state: string) => `pipelines-state-${state}`;

const COLS = [
  { key: "cadence", label: "cadence" },
  { key: "next-run", label: "next run" },
  { key: "per-run", label: "avg per run" },
  { key: "month", label: "this month" },
  { key: "due", label: "due" },
  { key: "est-cost", label: "est. cost" },
  { key: "wall-clock", label: "wall-clock" },
  { key: "total", label: "total time" },
] as const;

// Run time is measured for the scrape only, so the other pipelines show cost and no time.
function passAverages(panel: PipelinePanel, fleet: GlobalPanel): PassAverages {
  const scrape = panel.kind === PipelineKind.PEOPLE;
  return {
    cost_per_run_usd: scrape ? fleet.cost_per_run_this_month_usd : panel.cost_per_run_this_month_usd,
    seconds_per_run: scrape ? fleet.seconds_per_run_this_month : null,
    concurrency: fleet.pipeline_run_concurrency,
  };
}

const ESTIMATE_NOTE_ID = "pipelines-estimate-note";

function renderEstimateNote(concurrency: number) {
  return html`
    <button
      class="pipelines-page__info"
      popovertarget=${ESTIMATE_NOTE_ID}
      aria-label="How the estimates are worked out"
    >
      <i class="fa-solid fa-circle-info" aria-hidden="true"></i>
    </button>
    <div id=${ESTIMATE_NOTE_ID} popover class="pipelines-page__popover">
      Wall-clock is how long the pass takes: due runs go ${concurrency} at a time, each batch
      taking about one average run. Total is every run's time added up, which is what counts
      against rate limits. The average run is this month's successful runs, measured from when
      each was queued to when it finished.
    </div>
  `;
}

export function renderHead(fleet: GlobalPanel | null) {
  return html`
    <div class="pipelines-page__row pipelines-page__row--head">
      <span class="pipelines-page__row-state">state</span>
      ${COLS.map(
        (col) =>
          html`<span class="pipelines-page__row-fig pipelines-page__row-fig--${col.key}"
            >${col.label}${col.key === "wall-clock" && fleet
              ? renderEstimateNote(fleet.pipeline_run_concurrency)
              : nothing}</span
          >`,
      )}
      <span></span>
      <span></span>
    </div>
  `;
}

export function renderRow(
  panel: PipelinePanel,
  fleet: GlobalPanel | null,
  editing: boolean,
  onEdit: (state: string) => void,
  onScrapeClick: (state: string) => void,
  starting: string | null,
  scrapeError: string | null,
) {
  const overBudget = panel.cap_reached !== null;
  const anchor = describeAnchor(panel);
  const nextPass = fleet ? describeNextPass(panel.candidates_due, passAverages(panel, fleet)) : null;
  return html`
    <div
      class="pipelines-page__row row-link ${editing ? INLINE_DETAIL_OWNER : ""}"
      id=${stateRowId(panel.state)}
      @click=${openRowLink}
    >
      <span class="pipelines-page__row-state">${panel.state}</span>
      <span class="pipelines-page__row-fig pipelines-page__row-fig--cadence">
        ${describeCadence(panel)}${anchor ? html`, ${anchor}` : nothing}
      </span>
      <span class="pipelines-page__row-fig pipelines-page__row-fig--next-run">
        ${describeNextRun(panel.next_run_at, new Date())}
      </span>
      <span class="pipelines-page__row-fig pipelines-page__row-fig--per-run">
        ${describePerRun(panel.cost_per_run_this_month_usd, panel.pipeline_run_cap_usd)}
      </span>
      <span
        class="pipelines-page__row-fig pipelines-page__row-fig--month
          ${overBudget ? "pipelines-page__row-fig--alert" : ""}"
      >
        ${describeBudget(panel.spent_this_month_usd, panel.monthly_cap_usd)}
        ${panel.cost_cap_hits_this_month
          ? html`<span class="pipelines-page__row-alert"
              >${panel.cost_cap_hits_this_month} hit the cap</span
            >`
          : nothing}
      </span>
      <span class="pipelines-page__row-fig pipelines-page__row-fig--due">
        ${panel.candidates_due ? `${panel.candidates_due} due` : "none"}
      </span>
      <span class="pipelines-page__row-fig pipelines-page__row-fig--est-cost">
        ${nextPass?.cost}
      </span>
      <span class="pipelines-page__row-fig pipelines-page__row-fig--wall-clock">
        ${nextPass?.wall_clock}
      </span>
      <span class="pipelines-page__row-fig pipelines-page__row-fig--total">
        ${nextPass?.total}
      </span>
      <button class="pipelines-page__edit" data-row-link aria-expanded=${editing ? "true" : "false"} @click=${() => onEdit(panel.state)}>edit</button>
      <span class="pipelines-page__scrape">
        <button
          class="btn btn-sm pipelines-page__scrape-btn"
          ?disabled=${starting === panel.state}
          @click=${() => onScrapeClick(panel.state)}
        >
          ${starting === panel.state ? "Starting…" : "Run now"}
        </button>
        ${scrapeError ? html`<span class="pipelines-page__scrape-error">${scrapeError}</span>` : nothing}
      </span>
    </div>
  `;
}
