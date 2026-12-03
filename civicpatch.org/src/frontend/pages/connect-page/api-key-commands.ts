const API_KEY_VARIABLE = "CIVICPATCH_API_KEY";
const SERVER_NAME = "civicpatch";
// Where a key goes before one is made; never a real key.
export const KEY_PLACEHOLDER = "<your agent key>";

// One value to paste somewhere, so a dialog with several boxes gets one field per box.
export type SetupField = {
  label: string;
  value: string;
};

export type SetupStep = {
  text: string;
  fields: SetupField[];
};

export type AgentSetup = {
  agent: string;
  // A few words beside the agent's name: whether it needs a key.
  note: string;
  // The page puts "make an agent key" before `steps` when this is set.
  needsKey: boolean;
  steps: SetupStep[];
};

export const exportLine = (key: string) => `export ${API_KEY_VARIABLE}=${key}`;

export const mcpUrl = (origin: string) => `${origin}/mcp`;

const json = (value: object) => JSON.stringify(value, null, 2);

const NEEDS_A_KEY = "needs an agent key";

// ChatGPT accepts only OAuth: it registers itself and sends the user to our consent page, so no key.
function chatGptSetup(url: string): AgentSetup {
  return {
    agent: "ChatGPT",
    note: "no key needed",
    needsKey: false,
    steps: [
      { text: "Open chatgpt.com/plugins. Click + then Add custom MCP server.", fields: [] },
      { text: "Name it. Paste the server URL.", fields: [{ label: "server URL", value: url }] },
      { text: "Authentication: OAuth. Leave client id and secret empty.", fields: [] },
      { text: "Tick the warning, create, install. Approve it on civicpatch.", fields: [] },
    ],
  };
}

// The key only ever goes in the shell profile; the command names the variable.
function shellSetup(agent: string, server: SetupStep, key: string | null): AgentSetup {
  return {
    agent,
    note: NEEDS_A_KEY,
    needsKey: true,
    steps: [
      {
        text: "Add it to your shell profile. Never paste it in a chat.",
        fields: [{ label: "shell profile", value: exportLine(key ?? KEY_PLACEHOLDER) }],
      },
      server,
    ],
  };
}

// A browser app has no shell to read a variable from, so its header holds the key itself.
function claudeAiSetup(url: string, key: string | null): AgentSetup {
  return {
    agent: "Claude.ai",
    note: NEEDS_A_KEY,
    needsKey: true,
    steps: [
      { text: "Open Settings, Connectors, Add custom connector. Choose no sign in.", fields: [] },
      {
        text: "Fill in each box.",
        fields: [
          { label: "name", value: SERVER_NAME },
          { label: "URL", value: url },
          { label: "request header name", value: "Authorization" },
          { label: "request header value", value: `Bearer ${key ?? KEY_PLACEHOLDER}` },
        ],
      },
    ],
  };
}

/** `key` is a just-created agent key, filled in where a setup needs it; null shows a placeholder. */
export function agentSetups(origin: string, key: string | null): AgentSetup[] {
  const url = mcpUrl(origin);
  return [
    chatGptSetup(url),
    claudeAiSetup(url, key),
    shellSetup(
      "Claude Code",
      {
        text: "Add the server.",
        fields: [
          {
            label: "command",
            value: `claude mcp add --scope user --transport http ${SERVER_NAME} ${url} --header 'Authorization: Bearer \${${API_KEY_VARIABLE}}'`,
          },
        ],
      },
      key,
    ),
    shellSetup(
      "Codex CLI",
      {
        text: "Add the server.",
        fields: [{ label: "command", value: `codex mcp add ${SERVER_NAME} --url ${url} --bearer-token-env-var ${API_KEY_VARIABLE}` }],
      },
      key,
    ),
    shellSetup(
      "Gemini CLI",
      {
        text: "Add the server to ~/.gemini/settings.json.",
        fields: [
          {
            label: "settings",
            value: json({
              mcpServers: {
                [SERVER_NAME]: { httpUrl: url, headers: { Authorization: `Bearer \${${API_KEY_VARIABLE}}` } },
              },
            }),
          },
        ],
      },
      key,
    ),
    // Cursor: unverified; its `${env:…}` in remote-server headers was reported broken in one release.
    // {
    //   agent: "Cursor",
    //   where: "Add to ~/.cursor/mcp.json",
    //   fields: [{ label: "Settings", value: json({
    //     mcpServers: { [SERVER_NAME]: { url, headers: { Authorization: `Bearer \${env:${API_KEY_VARIABLE}}` } } },
    //   }) }],
    // },
    {
      agent: "VS Code",
      note: "asks for the key once",
      needsKey: true,
      steps: [
        {
          text: "Add the server to .vscode/mcp.json.",
          fields: [
            {
              label: "settings",
              value: json({
                servers: {
                  [SERVER_NAME]: {
                    type: "http",
                    url,
                    headers: { Authorization: `Bearer \${input:${SERVER_NAME}-api-key}` },
                  },
                },
                inputs: [
                  {
                    type: "promptString",
                    id: `${SERVER_NAME}-api-key`,
                    description: "civicpatch API key",
                    password: true,
                  },
                ],
              }),
            },
          ],
        },
        { text: "Start the server. Paste the key when VS Code asks.", fields: [] },
      ],
    },
  ];
}
