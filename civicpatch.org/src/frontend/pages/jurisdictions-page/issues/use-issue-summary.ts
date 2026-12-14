import { useEffect, useState } from "haunted";
import { fetchJurisdictionIssueCounts, fetchPipelineRunsByJurisdiction } from "../../../api.js";
import { CHANGESET_ISSUES, PIPELINE_RUN_ISSUES } from "../../issues-page/issue-sections.js";
import type { PipelineCell } from "../../issues-page/outcomes/outcomes-model.js";
import { countIssues, placeCells, worstOutcome, type IssueSummary } from "./issue-summary.js";

type Counts = { data: Record<string, number> };

export function useIssueSummary(jurisdictionOcdid: string, canView: boolean): IssueSummary | null {
  const [summary, setSummary] = useState<IssueSummary | null>(null);
  useEffect(() => {
    if (!canView) return;
    Promise.all([
      fetchJurisdictionIssueCounts({ jurisdictionOcdid, kind: PIPELINE_RUN_ISSUES }),
      fetchJurisdictionIssueCounts({ jurisdictionOcdid, kind: CHANGESET_ISSUES }),
      fetchPipelineRunsByJurisdiction(new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid })),
    ])
      .then(([runCounts, reportCounts, outcomes]: [Counts, Counts, { data: { cells: PipelineCell[] }[] }]) =>
        setSummary({
          outcome: worstOutcome(placeCells(outcomes.data)),
          pipelineCount: countIssues(runCounts.data),
          reportCount: countIssues(reportCounts.data),
        }),
      )
      .catch(() => setSummary(null));
  }, [jurisdictionOcdid, canView]);
  return summary;
}
