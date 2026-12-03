import { ISSUE_TYPE_FILED_BY, KNOWN_ISSUE_TYPES, REVIEWER } from "../../schemas/issue-types.ts";
import { PIPELINE_KINDS, PIPELINE_LABELS } from "../../schemas/pipeline-kinds.ts";

export const ANY_RUN_LABEL = "any run";

export function getIssueTypeConfig(issueType) {
  return KNOWN_ISSUE_TYPES.find((t) => t.value === issueType);
}

export function formatIssueType(issueType) {
  return getIssueTypeConfig(issueType)?.label ?? issueType;
}

export function pipelineLabel(pipeline) {
  return `${PIPELINE_KINDS.indexOf(pipeline) + 1} ${PIPELINE_LABELS[pipeline].toLowerCase()}`;
}

function filedByEveryPipeline(filedBy) {
  return PIPELINE_KINDS.every((pipeline) => filedBy.includes(pipeline));
}

// A type sits under every pipeline that files it, or under "any run" when all do. Reviewer types are
// listed on the reported issues page, not here.
export function issueTypeGroups(pipelineKind) {
  const runTypes = KNOWN_ISSUE_TYPES.filter(({ value }) => ISSUE_TYPE_FILED_BY[value] !== REVIEWER);
  const anyRun = runTypes.filter(({ value }) => filedByEveryPipeline(ISSUE_TYPE_FILED_BY[value]));
  const pipelines = pipelineKind ? [pipelineKind] : PIPELINE_KINDS;
  const byPipeline = pipelines.map((pipeline) => ({
    label: pipelineLabel(pipeline),
    types: runTypes.filter(({ value }) => !anyRun.some((type) => type.value === value) && ISSUE_TYPE_FILED_BY[value].includes(pipeline)),
  }));
  return [{ label: ANY_RUN_LABEL, types: anyRun }, ...byPipeline];
}

export function formatDate(isoString) {
  if (!isoString) return "";
  return new Date(isoString).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}
