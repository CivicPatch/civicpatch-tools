// What the outcome views show and ask for: a cell's top level, and the page's filters to and from the
// URL and the API's query strings. Pure.

import type { PipelineKind } from "../../../schemas/pipeline-kinds.js";
import { PIPELINE_OUTCOMES, PipelineOutcome } from "../../../schemas/pipeline-outcome.js";
import { formatIssueType } from "../utils.js";

// Mirrors CellIssue, PipelineCell and JurisdictionPipelines in schemas/jurisdiction_pipelines.py.
export interface CellIssue {
  pipeline_run_id: string;
  issue_type: string;
  from_latest_run: boolean;
}

export interface PipelineCell {
  kind: PipelineKind;
  pipeline_run_id: string | null;
  status: string | null;
  progress: number | null;
  started_at: string | null;
  outcome: PipelineOutcome;
  latest_run_id: string | null;
  latest_status: string | null;
  latest_finished_at: string | null;
  issues: CellIssue[];
}

export interface JurisdictionPipelines {
  jurisdiction_ocdid: string;
  jurisdiction_name: string;
  state: string;
  cells: PipelineCell[];
}

// Mirrors PipelineFlowStep and its counts.
export interface OutcomeCount {
  outcome: PipelineOutcome;
  count: number;
}

export interface StepCount {
  step: string;
  count: number;
}

export interface PipelineFlowStep {
  kind: PipelineKind;
  running: number;
  outcomes: OutcomeCount[];
  running_steps: StepCount[];
}

// Under the flow, the page lists the issues themselves or the jurisdictions they sit on.
export const OutcomeList = { ISSUES: "issues", JURISDICTIONS: "jurisdictions" } as const;
export type OutcomeList = (typeof OutcomeList)[keyof typeof OutcomeList];

// No outcome ticked picks every outcome. The pipeline and issue types are the rail's own picks.
export interface OutcomeFilters {
  list: OutcomeList;
  outcomes: PipelineOutcome[];
  running: boolean;
  name_query: string;
  // With running: the step the picked pipeline's runs are on.
  step: string | null;
}

// The rail's picks the outcome views share with the issue list.
export interface RailPicks {
  stateCode: string;
  pipeline: PipelineKind | null;
  issueTypes: string[];
}

// The level a cell shows: the latest run's issues if it filed any, else those still open from earlier runs.
export type CellLevel = { older: boolean; issues: CellIssue[] };

export function splitIssues(issues: CellIssue[]): { latest: CellIssue[]; older: CellIssue[] } {
  return {
    latest: issues.filter((issue) => issue.from_latest_run),
    older: issues.filter((issue) => !issue.from_latest_run),
  };
}

export function cellLevel(cell: PipelineCell): CellLevel {
  const { latest, older } = splitIssues(cell.issues);
  if (latest.length) return { older: false, issues: latest };
  return { older: true, issues: older };
}

// The heaviest issue at the cell's level, and how many more it holds in all.
export function cellSummary(cell: PipelineCell): { name: string; more: number; older: boolean } | null {
  const level = cellLevel(cell);
  if (!level.issues.length) return null;
  return { name: formatIssueType(level.issues[0].issue_type), more: cell.issues.length - 1, older: level.older };
}

export function outcomeCount(step: PipelineFlowStep, outcome: PipelineOutcome): number {
  return step.outcomes.find((count) => count.outcome === outcome)?.count ?? 0;
}

const TRUE = "true";

// What narrows any listing to cells: the issue list sends only these.
export function cellQuery(filters: OutcomeFilters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.name_query) params.set(PARAM.NAME, filters.name_query);
  if (filters.running) {
    params.set(PARAM.RUNNING, TRUE);
    return params;
  }
  for (const outcome of filters.outcomes) params.append(PARAM.OUTCOME, outcome);
  return params;
}

// The query string /by_jurisdiction reads. Running overrides the outcome and issue picks, as the API does.
export function rowsQuery(filters: OutcomeFilters, picks: RailPicks, page: number, perPage: number): URLSearchParams {
  const params = cellQuery(filters);
  params.set("page", String(page));
  params.set("per_page", String(perPage));
  if (picks.stateCode) params.set("state_code", picks.stateCode);
  if (picks.pipeline) params.set(PARAM.PIPELINE, picks.pipeline);
  if (filters.running) {
    if (picks.pipeline && filters.step) params.set(PARAM.STEP, filters.step);
    return params;
  }
  for (const issueType of picks.issueTypes) params.append(PARAM.ISSUE_TYPE, issueType);
  return params;
}

// The API's parameter names.
const PARAM = {
  OUTCOME: "outcome",
  RUNNING: "running",
  NAME: "q",
  PIPELINE: "pipeline",
  ISSUE_TYPE: "issue_type",
  STEP: "step",
} as const;

// The page's own keys, the API's names where they mean the same; pipeline, issue types and state live in
// the URL under the issues page's keys.
const URL_KEY = {
  LIST: "list",
  OUTCOME: PARAM.OUTCOME,
  RUNNING: PARAM.RUNNING,
  NAME: PARAM.NAME,
  STEP: PARAM.STEP,
} as const;

function readOutcome(value: string): PipelineOutcome | null {
  return PIPELINE_OUTCOMES.find((outcome) => outcome === value) ?? null;
}

export function filtersFromUrl(search: string): OutcomeFilters {
  const params = new URLSearchParams(search);
  const outcomes: PipelineOutcome[] = [];
  for (const value of params.getAll(URL_KEY.OUTCOME)) {
    const outcome = readOutcome(value);
    if (outcome) outcomes.push(outcome);
  }
  return {
    list: params.get(URL_KEY.LIST) === OutcomeList.JURISDICTIONS ? OutcomeList.JURISDICTIONS : OutcomeList.ISSUES,
    outcomes,
    running: params.get(URL_KEY.RUNNING) === TRUE,
    name_query: params.get(URL_KEY.NAME) ?? "",
    step: params.get(URL_KEY.STEP),
  };
}

// Writes the filters over the page's other params (state, pipeline, paging), so those survive.
export function filtersToUrl(filters: OutcomeFilters, search: string): string {
  const params = new URLSearchParams(search);
  for (const key of Object.values(URL_KEY)) params.delete(key);
  if (filters.list === OutcomeList.JURISDICTIONS) params.set(URL_KEY.LIST, filters.list);
  for (const outcome of filters.outcomes) params.append(URL_KEY.OUTCOME, outcome);
  if (filters.running) params.set(URL_KEY.RUNNING, TRUE);
  if (filters.name_query) params.set(URL_KEY.NAME, filters.name_query);
  if (filters.step) params.set(URL_KEY.STEP, filters.step);
  return params.toString();
}

export function isRunning(cell: PipelineCell): boolean {
  return cell.pipeline_run_id !== null;
}
