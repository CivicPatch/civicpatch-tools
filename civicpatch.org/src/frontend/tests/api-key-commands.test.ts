import { describe, it, expect } from "vitest";
import {
  agentSetups,
  exportLine,
  mcpUrl,
  KEY_PLACEHOLDER,
  type AgentSetup,
  type SetupField,
} from "../pages/connect-page/api-key-commands.js";

const ORIGIN = "https://civicpatch.org";
const KEY = "cp_abc123";

const setupFor = (agent: string, key: string | null = KEY) => {
  const setup = agentSetups(ORIGIN, key).find((candidate) => candidate.agent === agent);
  if (!setup) throw new Error(`no setup for ${agent}`);
  return setup;
};

const fieldsOf = (setup: AgentSetup): SetupField[] => setup.steps.flatMap((step) => step.fields);
const textOf = (setup: AgentSetup) => fieldsOf(setup).map((field) => field.value).join("\n");

describe("api key commands", () => {
  it("puts the key in the export line, and only there", () => {
    expect(exportLine(KEY)).toBe("export CIVICPATCH_API_KEY=cp_abc123");
  });

  it("points every agent at this site's /mcp", () => {
    for (const setup of agentSetups(ORIGIN, KEY)) {
      expect(textOf(setup)).toContain("https://civicpatch.org/mcp");
    }
  });

  it("puts the key only in the shell profile line and Claude.ai's header box", () => {
    const keyHolders = new Set(["shell profile", "request header value"]);
    for (const setup of agentSetups(ORIGIN, KEY)) {
      for (const field of fieldsOf(setup).filter((candidate) => !keyHolders.has(candidate.label))) {
        expect(field.value).not.toContain(KEY);
      }
    }
    expect(fieldsOf(setupFor("Claude Code"))[0]).toEqual({ label: "shell profile", value: exportLine(KEY) });
  });

  it("without a key, shows a placeholder where one goes", () => {
    expect(fieldsOf(setupFor("Claude Code", null))[0].value).toBe(exportLine(KEY_PLACEHOLDER));
    expect(textOf(setupFor("Claude.ai", null))).toContain(`Bearer ${KEY_PLACEHOLDER}`);
    for (const setup of agentSetups(ORIGIN, null)) {
      expect(textOf(setup)).not.toContain(KEY);
    }
  });

  it("uses each agent's own syntax for the key", () => {
    expect(textOf(setupFor("Claude Code"))).toContain("'Authorization: Bearer ${CIVICPATCH_API_KEY}'");
    expect(textOf(setupFor("Codex CLI"))).toContain("--bearer-token-env-var CIVICPATCH_API_KEY");
    expect(textOf(setupFor("VS Code"))).toContain("Bearer ${input:civicpatch-api-key}");
  });

  it("gives Claude.ai one field per box in its dialog, the header value holding the key itself", () => {
    const fields = Object.fromEntries(fieldsOf(setupFor("Claude.ai")).map((field) => [field.label, field.value]));

    expect(fields).toEqual({
      name: "civicpatch",
      URL: "https://civicpatch.org/mcp",
      "request header name": "Authorization",
      "request header value": `Bearer ${KEY}`,
    });
  });

  it("lists ChatGPT first, with the same /mcp, its steps and no key", () => {
    const [first] = agentSetups(ORIGIN, KEY);

    expect(mcpUrl(ORIGIN)).toBe("https://civicpatch.org/mcp");
    expect(first.agent).toBe("ChatGPT");
    expect(first.needsKey).toBe(false);
    expect(fieldsOf(first)).toEqual([{ label: "server URL", value: "https://civicpatch.org/mcp" }]);
    expect(first.steps.length).toBeGreaterThan(1);
  });

  it("asks every other agent for a key", () => {
    const [, ...rest] = agentSetups(ORIGIN, null);

    expect(rest.every((setup) => setup.needsKey)).toBe(true);
  });
});
