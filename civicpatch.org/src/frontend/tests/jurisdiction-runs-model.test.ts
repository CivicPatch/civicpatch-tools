import { describe, expect, it } from "vitest";

import { PipelineKind } from "../schemas/pipeline-kinds.js";
import { PipelineStage } from "../schemas/pipeline-stage.js";
import {
  cellDetail,
  rowsFor,
  waitsOn,
  type JurisdictionPipelines,
  type PipelineCell,
} from "../pages/pipelines-page/jurisdiction-runs/jurisdiction-runs-model.js";

const NOW = new Date("2026-12-02T12:10:00Z");

const cell = (kind: PipelineKind, stage: PipelineStage, extra: Partial<PipelineCell> = {}): PipelineCell => ({
  kind,
  stage,
  pipeline_run_id: null,
  status: null,
  progress: null,
  started_at: null,
  last_done_at: null,
  ...extra,
});

// Brighton: law done, organizations being read, people waiting on them.
const BRIGHTON: PipelineCell[] = [
  cell(PipelineKind.GOVERNING_LAW, PipelineStage.DONE, { last_done_at: "2026-11-20T15:00:00Z" }),
  cell(PipelineKind.ORGANIZATIONS, PipelineStage.RUNNING, {
    progress: 40,
    started_at: "2026-12-02T12:07:00Z",
  }),
  cell(PipelineKind.PEOPLE, PipelineStage.WAITING),
];

describe("waitsOn", () => {
  it("names the nearest earlier pipeline that is running", () => {
    expect(waitsOn(BRIGHTON, 2)).toBe(PipelineKind.ORGANIZATIONS);
  });

  it("is null when nothing earlier runs", () => {
    expect(waitsOn(BRIGHTON, 1)).toBeNull();
  });
});

describe("cellDetail", () => {
  it("gives a running cell its progress and time so far", () => {
    expect(cellDetail(BRIGHTON, 1, NOW)).toBe("40%, 3m 0s");
  });

  it("gives a done cell its date", () => {
    expect(cellDetail(BRIGHTON, 0, NOW)).toBe("Nov 20");
  });

  it("says what a waiting cell waits on", () => {
    expect(cellDetail(BRIGHTON, 2, NOW)).toBe("on organizations");
  });
});

const row = (cells: PipelineCell[]): JurisdictionPipelines => ({
  jurisdiction_ocdid: "ocd-jurisdiction/x",
  jurisdiction_name: "X",
  state: "vt",
  cells,
});

describe("rowsFor", () => {
  const lawRunning = row([
    cell(PipelineKind.GOVERNING_LAW, PipelineStage.RUNNING),
    cell(PipelineKind.ORGANIZATIONS, PipelineStage.WAITING),
    cell(PipelineKind.PEOPLE, PipelineStage.WAITING),
  ]);

  it("keeps every row with no pick", () => {
    expect(rowsFor([row(BRIGHTON), lawRunning], null)).toHaveLength(2);
  });

  it("keeps the rows where the picked pipeline runs", () => {
    expect(rowsFor([row(BRIGHTON), lawRunning], PipelineKind.GOVERNING_LAW)).toEqual([lawRunning]);
  });
});
