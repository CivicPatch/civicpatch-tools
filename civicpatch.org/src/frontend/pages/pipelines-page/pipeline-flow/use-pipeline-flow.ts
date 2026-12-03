import { useEffect, useState } from "haunted";
import { fetchPipelineFlow } from "../../../api.js";
import { type PipelineKind } from "../../../schemas/pipeline-kinds.js";

// Mirrors PipelineFlowStep in schemas/jurisdiction_pipelines.py.
export interface PipelineFlowStep {
  kind: PipelineKind;
  running: number;
  due: number;
  open_issues: number;
}

// Slower than the runs list: each due count asks every state's candidates.
const POLL_MS = 30000;

export function usePipelineFlow(stateCode: string): PipelineFlowStep[] {
  const [steps, setSteps] = useState<PipelineFlowStep[]>([]);
  useEffect(() => {
    const load = () =>
      fetchPipelineFlow(stateCode || undefined)
        .then((result: { data: PipelineFlowStep[] }) => setSteps(result.data ?? []))
        .catch(() => setSteps([]));
    load();
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [stateCode]);
  return steps;
}
