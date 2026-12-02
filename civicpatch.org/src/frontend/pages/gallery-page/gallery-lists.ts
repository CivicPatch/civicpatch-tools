import { html, nothing } from "lit-html";
import { activityRow, activityRowHeader } from "../../components/activity-row/activity-row.js";
import "../../components/stat-cards/index.js";
import "../../components/streak-graph/streak-graph.js";
import { renderSection } from "./gallery-section.js";

const SAMPLE_STATS = [
  { key: "today", label: "Today", value: 4, sub: "reviews" },
  { key: "all_time", label: "All time", value: 312, sub: "reviews" },
  { key: "best", label: "Best streak", value: 9, sub: "days" },
  { key: "avg", label: "Avg time", value: "41s", sub: "per review" },
];

const SAMPLE_DAILY_COUNTS = [
  { date: "2026-11-30", count: 3 },
  { date: "2026-11-28", count: 8 },
  { date: "2026-11-25", count: 1 },
];

function sampleRow(at: string, place: string, verb: string, who: string) {
  return activityRow({
    at,
    lead: [],
    what: html`<a class="activity-row__stretch" href="#">${place}</a> <em>${verb}</em>`,
    trail: [html`${who}`],
    detail: nothing,
    tones: [],
  });
}

export function renderActivityRows() {
  return renderSection(
    "Activity rows",
    html`<div class="gallery-page__activity">
      ${activityRowHeader(["when", "what", "who"])}
      ${sampleRow("Nov 12", "Marion County", "was published", "michelle")}
      ${sampleRow("Nov 11", "Salem", "was scraped", "pipeline")}
      ${sampleRow("Nov 10", "Keizer", "had an issue opened", "sam")}
    </div>`,
  );
}

export function renderStatCards() {
  return renderSection("Stat cards", html`<stat-cards .stats=${SAMPLE_STATS}></stat-cards>`);
}

export function renderStreakGraph() {
  return renderSection(
    "Streak graph",
    html`<civ-streak-graph
      .dailyCounts=${SAMPLE_DAILY_COUNTS}
      .streak=${3}
      .currentDate=${"2026-11-30"}
    ></civ-streak-graph>`,
  );
}
