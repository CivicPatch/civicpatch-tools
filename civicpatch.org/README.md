# civicpatch.org

The backend API for civicpatch.org. Receives scrape results from `civicpatch`, creates PRs to the [open-data](https://github.com/CivicPatch/open-data/) repository, and exposes data to the web UI.

## What it does

- Accepts ZIP payloads from `civicpatch` pipeline jobs and opens GitHub PRs to `open-data`
- Manages jurisdiction and people data in a PostGIS/PostgreSQL database
- Authenticates users via Supabase email OTP
- Exposes REST endpoints consumed by the `civicpatch` web UI
- Receives GitHub webhook events to keep PR state in sync without polling

## Project layout

```
src/
  routers/
    api/            ← versioned API routes (one file per resource)
    sso.py          ← Supabase email-OTP callback + logout
  webhooks/
    github.py       ← GitHub webhook receiver (pull_request events)
  services/         ← business logic (github_service, auth_service, etc.)
  database/
    database.py     ← all SQL queries
  schemas/          ← Pydantic request/response models
  stores/           ← Redis helpers
  utils/
  main.py           ← FastAPI app + lifespan + background tasks
database_operations/
  migrations/       ← numbered SQL migrations (NNN_description.up/down.sql)
  migrate.py        ← migration runner
tests/
  unit/
  factories/        ← test data builders
```

## Services and dependencies

| Service | Purpose | Default (dev) |
|---------|---------|---------------|
| PostgreSQL (PostGIS) | Primary data store | `localhost:8003` |
| Redis | Session/cache store | `localhost:6379` |
| Supabase | Auth (email-OTP, JWT issuance, email delivery via Resend SMTP) | Cloud Supabase project |
| GitHub App | Open-data PR creation, file reads, webhooks | Contact maintainer for keys |

## Environment variables

Most values have safe development defaults in `docker-compose.yml`. The only ones that require real credentials:

| Variable | Required | Notes |
|----------|----------|-------|
| `GITHUB_APP_ID` | Yes | Contact maintainer |
| `GITHUB_APP_PRIVATE_KEY_BASE64` | Yes | Contact maintainer |
| `GITHUB_APP_INSTALLATION_ID` | Yes | Contact maintainer |
| `SUPABASE_URL` | Yes | Your Supabase project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_SECRET_KEY` | Yes | Server-only. The backend is the only thing that talks to Supabase. |
| `GITHUB_WEBHOOK_SECRET` | Optional | Required to receive webhook events |
| `STORAGE_ENDPOINT` / `STORAGE_ACCESS_KEY_ID` / `STORAGE_SECRET_ACCESS_KEY` | Optional | Dev defaults to the local s2 server in compose; set these only to use real Cloudflare R2 |
| `STORAGE_ARTIFACTS_PUBLIC_URL` | Optional | Where the artifacts bucket is served; defaults to `https://{bucket}.civicpatch.org`, compose sets the s2 address |

Create `../civicpatch.org.env` with these values. Everything else in `docker-compose.yml` uses defaults.

## Permissions

Each level can do everything the levels below it can.

```
default  <  contributors  <  maintainers  <  admins
```

`users.role` stores the level. `build_permissions()` in `routers/frontend.py` gives the frontend
its flags, and `require_route_access` enforces the same on each route: change both together.
A page the visitor can't view redirects to `/`.

### Public (not signed in)

- View a jurisdiction page and all its data: people, history, roles, posts, organizations and
  memberships, including the roster on a past date and every membership period.
- View a person's page, `/people/{person_id}`, and every membership they held. Anyone ever
  published is a public person: their record, contacts included, stays public after they leave.
- Read the activity as an Atom feed at `/activities.xml`, with who did what.
- Read the OAuth discovery documents MCP clients start from: `/.well-known/oauth-protected-resource`
  and Supabase's authorization-server document, served on our origin.

### Default (signed in)

- Review: start, move through, pass and end a review session; publish the card being reviewed.
- Edit a roster within their own review.
- Create a post in an organization.
- Assign a person to a post and set their office label.
- View Activity.
- Read the days each pipeline's schedule fires in a month:
  `GET /api/v1/pipeline_settings/scheduled_runs`. Setting the cadence stays with admins.
- Read how many runs each pipeline started per day, and one day's runs with their status:
  `/api/v1/pipeline_run_summaries`. A run's own details stay with maintainers.
- Read jurisdictions, people, review cards and unmatched role text through the API.
- Read a jurisdiction's collected source pages through the API; the service key may too. Not
  public.

### Contributors

- View the Queue; publish or dismiss its cards; reject a scrape.

### Maintainers

- See the pages a scrape read: on a jurisdiction's activity page and through
  `GET /api/v1/reviews/{changeset_id}/pages`. Hidden from everyone below.
- Edit a jurisdiction's published data (opens a PR), and edit the live roster directly.
- Edit any jurisdiction field cp.org owns, saved at once with no PR, through
  `PATCH /api/v1/jurisdictions/{ocdid}`, or the MCP tool `update_jurisdiction`, which takes the same
  body: its government form, governing law and the organizations its law sets up; maintainers and the
  service key. Its laws: one place's law of a kind set through `PUT /api/v1/jurisdictions/{ocdid}/laws`
  and removed through `DELETE .../laws/{id}`, or a place's or a whole state's at once through the MCP tool
  `save_laws`, with `get_laws` and `remove_law`; maintainers only, since a law saved by hand is its
  maintainer's. A maintainer's agent key reaches them only through the MCP tools; the routes refuse it.
  A place's documents (a file a pipeline couldn't download, or one a clerk sent): `GET` and `POST .../documents` and
  `DELETE .../documents/{id}` (below, "Add a document"); maintainers only, agent keys refused, and private to
  maintainers. A maintainer's chat lists what pipelines were kept out of with the MCP tool
  `list_blocked_downloads`, gets one-time links from `start_uploads`, and reads or removes documents with
  `list_documents` and `remove_document`; a link's `PUT /api/v1/upload-links/{id}` takes the file with the
  link's `Upload-Token` instead of a key, and works once.
- Edit a post's headcount and tracked state; delete a post, or fold it into another.
- Choose a jurisdiction's default organization. (Creating, editing and deleting organizations is
  off while they come only from the config sync.)
- Correct the roles an organization holds in its place, as a claim with a source:
  `POST /api/v1/claims` with entity `organization`, field `roles` and value `{role, label}`.
  Accept adds a role its law and config miss (an office made by ordinance); reject removes one
  (an office voted away). A rerun of the organizations collector never undoes it.
- Store a collected law version; the service key may too.
- Read a law's text: its page `/laws/{id}` (a law with parts lists them, each on `/laws/{id}/parts/{part_id}`)
  and `GET /api/v1/law_versions/{id}`; the service key may read the route too. Hidden from everyone below.
- Scrape a single jurisdiction; read pipeline run details; resume a paused run.
- Read, flag and dismiss pipeline issues and reviewers' reports through `/api/v1/pipeline_runs/issues` and its
  `counts`, `details`, `flag`, `resolve` and `dismiss` routes; `jurisdiction_ocdid` narrows the list and counts
  to one place. A run's log and debug folder stay with admins.
- See a jurisdiction's issues on its page `/{ocdid path}/issues`, linked from its details page. Hidden from
  everyone below.
- Run a curated-sheet import and publish what it produced. Starting one is paused in the UI;
  `POST /api/v1/imports` still accepts it.
- Compare an uploaded roster with civicpatch's (`/api/v1/roster-comparisons`) and read every
  run, whoever started it, on `/roster-comparisons/{id}`. Read-only towards everything else.
- Use `/mcp`, the MCP server, with an agent key (see "Connect your agent") or from an app they
  connected (see "Connected apps").
- Create and revoke their own API keys (see "API keys").
- Approve an app that signs in by OAuth (ChatGPT) on `/oauth/consent`, and list or disconnect
  their own connected apps (see "Connected apps").

### Admins

- `/pipelines`: scrape costs, batch scrapes, cadence, cost caps and in-progress runs.
- Start a governing-law collection, for one jurisdiction or a whole state (API only), and set the
  collectors' cost caps.
- Cancel a run; read a running run's Temporal state.
- The issues pages for every place, `/issues/pipeline` and `/issues/reported`.
- Change other users' levels; roll back a user's hand-made edits.
- Open the debug copies of the pages a scrape read.
- The admin-bus endpoints (`od_sync`, `sheet_sync` and the rest).

The service key alone, no person: syncing configs (`POST /api/admin/jurisdiction_configs/sync`)
and starting a state's map build (`POST /api/admin/maps/{state}`).

### API keys

A key acts as its owner, at its owner's level, but only as far as its access allows:

- **Agent** (the default): `/mcp` (whose jurisdiction tools edit jurisdictions for a maintainer),
  the roster-comparison routes and public routes. Every other
  route refuses it, whatever its owner's level. A route takes agent keys only by passing
  `agent_key=AgentKey.ACCEPTED` to `require_route_access`, and every such route is listed in
  `AGENT_KEY_ROUTES` (`tests/unit/test_route_gates.py`), which fails if the two disagree.
  Routes and pages that read the caller themselves (`get_optional_person`: pages, `/api/v1/me`,
  `/api/permissions`, a jurisdiction's activity) treat an agent key as signed out, so its owner's
  role reaches nothing outside those routes.
- **Full**: every route its owner can reach, for a script or scheduled job. Keys made before
  agent keys existed are full.

A key is revoked, never deleted, so a leaked key stays on record. The Connect page, `/connect`, shows each
key's label, access and when it was last used (written at most once a minute). Calling `/logout`
with a key does not end its owner's browser session.

### Connected apps

An app that takes no API key (ChatGPT) signs in through Supabase's OAuth server and our consent
page, which only a maintainer can approve. Its token is limited exactly like an agent key, by the
same checks; `test_route_gates.py` runs the agent sweep for both. The Connect page, `/connect`, lists the
apps a maintainer approved (`/api/v1/connected-apps`). Disconnecting one ends its sessions and
refresh tokens; a token it already holds works until it expires, within the hour.

### Username

Every account has a `username`, chosen once at sign-up: the email-OTP form (`components/email-login`) asks for one alongside the verification code, and `POST /api/v1/auth/supabase/verify-otp` passes it to `upsert_user`, which only writes it on the row's first INSERT — a later login never overwrites it. This is what the activity feed and any other surface that shows authorship renders instead of falling back to the user's email. Usernames must be unique, and can be changed later from the overview page, `/overview` (`POST /api/v1/user/username`).

### Bootstrapping the first admin

The user must have signed in via Supabase OTP at least once so a `users` row exists.

```sh
mise run grant_role -- <user-email> admins         # local dev stack, from this repo
mise run prod-grant-role -- <user-email> admins    # against civicpatch.org, from cp-infrastructure
```

Runs `src/scripts/grant_role.py` inside the app container (`docker exec` locally, `kubectl exec` in prod), not through the API: the role route takes no service key, so cluster access is what bootstrapping takes. **Sets the level unconditionally** — passing `default` demotes back to the baseline. Valid role args: `default`, `contributors`, `maintainers`, `admins`. If multiple `users` rows share an email (one per sign-in provider), every match gets the role, and their sessions are dropped so it takes effect.

**After bootstrap — admin UI:**

Once your account is at `admins`, visit `/admin/users` to manage other users' roles via clickable chips. Each user shows the chip for their current level filled in; click an outlined chip to promote/demote to that level, or click the currently-filled chip to revoke back to default. Contributor changes toggle instantly with a status toast; Maintainer and Admin changes open a confirm modal. Your own row is locked at both layers — to change your own role, use `mise run grant_role` (local) or cp-infrastructure's `prod-grant-role`.

**Fallback — direct SQL:**

```sql
UPDATE users SET role = 'admins'
WHERE provider='supabase' AND email='<user-email>';
```

The session picks up the new role on the next request — no logout required.

## Connect your agent

Maintainers can let their own agent compare a list of officials with civicpatch's, a whole
state at a time. Any agent that takes an API key works: Claude Code, Codex CLI, Gemini CLI,
VS Code, and Claude.ai in the browser. ChatGPT accepts only OAuth: it signs in instead of
taking a key (the Connect page shows its steps; see "Connected apps"). The Gemini app in the
browser accepts only OAuth too, and has not been tried.

1. Create an agent key (the default access) on the Connect page, `/connect`. The page shows the key
   once, with the setup for each agent. A full key works too, but reaches everything you can.
2. Put `export CIVICPATCH_API_KEY=…` in your shell profile. Never paste the key into a chat.
3. Add the server with your agent's setup from that page. For Claude Code:
   ```sh
   claude mcp add --scope user --transport http civicpatch https://civicpatch.org/mcp \
     --header 'Authorization: Bearer ${CIVICPATCH_API_KEY}'
   ```
   For dev, use `http://localhost:8000/mcp`; it signs in through local Supabase's OAuth server
   (`supabase/config.toml`, `[auth.oauth_server]`), which starts with the local stack. After changing that file,
   restart it: `cd civicpatch.org && supabase stop && supabase start`. It worked when
   `curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/.well-known/oauth-authorization-server` prints
   `200`. Check it with `/mcp` inside Claude Code, or with
   `npx @modelcontextprotocol/inspector` (Streamable HTTP, same url and header). Claude.ai calls
   from Anthropic's servers, so on dev it needs a public tunnel and that tunnel's host in
   `MCP_ALLOWED_HOSTS`.
4. Hand the agent your file and ask it to compare. The server's instructions tell it how: read a
   sample and convert every row, then upload one of two ways. An agent whose shell has the key and
   can reach civicpatch runs a local script and sends the file with `curl` to
   `POST /api/v1/roster-comparisons`, so the rows never pass through the model. Any other agent
   (Claude.ai, whose code sandbox reaches only package managers by default and never sees the
   connector's key) uploads through the draft tools in batches of 500 rows, which costs it
   tokens. Either way it replies with the run's page, `/roster-comparisons/{id}`.

The tools: `find_jurisdiction`, `list_jurisdictions`, `get_jurisdiction_people`, `list_roster_comparisons`,
`get_roster_comparison`, `get_roster_comparison_jurisdiction`, `get_roster_comparison_people`, and
for batched uploads `start_roster_comparison`, `add_roster_comparison_rows`,
`finish_roster_comparison`. Each mirrors one `/api/v1/` route. A draft belongs to whoever started
it and expires after a day.

### Save a state's laws

Each place's laws, one per kind (its charter, its code, its ballot measures), become `laws` rows through the MCP
tool `save_laws`: the link to each law's table of contents, not a chapter. The state's own constitution and
statutes are saved on the state's jurisdiction (`ocd-jurisdiction/country:us/state:<state>/government`); pipeline
1 reads them for every place in the state. A maintainer's agent key reaches it
only through MCP; the agent finds each link itself, and nothing is kept in a file.

1. Deploy: a PR from `dev` to `main`. It worked when `get_laws` answers for any state.
2. Connect your agent (above).
3. For each state, ask your agent: "Save `<state>`'s laws." It hands you the url of any page it can't fetch to
   open in a browser, and you paste what it shows back.
4. It worked when the answer's `added` names the state's places and the state itself (its statutes), and nothing
   is refused. Saving the same laws
   again answers with every law under `unchanged`.

A session that stops halfway loses nothing saved: ask again, and the agent reads which places and kinds are set
(`get_laws`) and does the rest. When a state's publishers may have changed: "Re-research `<state>`'s laws with
the state-offices skill, then save what changed."

### Add a document

Where a pipeline can't download a page (its issue says `source_blocked`), or a clerk sends a file, a maintainer
adds it to the place as a document: a PDF, a scanned PDF, a Word file (.docx; not an old .doc) or a saved web page,
up to 100 MB (Cloudflare, in front of civicpatch.org, refuses a larger body). Each document says what it is
(`DocumentDescription` in `src/schemas/documents.py`): a title, a kind, how it was obtained, the url it is a copy
of when there is one, and the law it is the whole text of, if any.

Pipeline 1 reads a law's text in place of its url, until it is removed or the law gets a new url; failing that, the
newest copy of the law's url from any place. Either starts the place's pipeline 1 run, unless one is going, when the
next run reads it. A state's statutes or constitution are the state's law: add their text on the state's ocdid
(`ocd-jurisdiction/country:us/state:<state>/government`). The state's own pipeline 1 run reads it, and its places'
pipeline 2 runs read what that run stored. A statute's text is a zip of its chapters' pages with `manifest.json` at
its top (`LawZipManifest`, `shared/utils/law_zip.py`); a zip of pages is refused on any other law. The routes refuse
agent keys, so adding by hand needs a full key.

Deploy order, the first time: cp.org first (its pods apply migrations 287 to 290 as they start), then pipelines
straight after. A pipeline deployed first refuses cp.org's law list (it has no `document` field yet), and one left
on its old code after cp.org saves parts through a route that is gone (one `PUT .../parts` replaced each part's
`POST`): either way its pipeline 1 runs end in error.

The state-law deploy (migration 293) goes in the same order: cp.org first, then pipelines straight after. It worked
when this prints `293_laws_form_of_government`:
```
cd ~/CivicPatch/cp-infrastructure && \
  mise run prod-sql <<< \
  "select version from schema_migrations where version = '293_laws_form_of_government'"
```

From a chat with the civicpatch connector, a maintainer can ask: "Clear `<state>`'s blocked downloads." The chat
lists them (`list_blocked_downloads`), gets each file the way its publisher allows, asks for one yes a batch, and
sends them through one-time links (`start_uploads`). Its code tool must be allowed to reach civicpatch.org; the chat
says where when it can't. By hand:

1. Make a **Full** key on `/connect` and put it in your shell: `export CIVICPATCH_API_KEY=<the key>`.
2. For a law's text, find the law's id: `curl -sS "https://civicpatch.org/api/v1/jurisdictions?jurisdiction_ocdid=<ocdid>" | jq '.laws[] | {id, kind, url}'`.
3. Add it:
   ```
   curl -sS -X POST "https://civicpatch.org/api/v1/jurisdictions/<ocdid>/documents" \
     -H "Authorization: Bearer $CIVICPATCH_API_KEY" -F "file=@charter.pdf;type=application/pdf" \
     -F 'description={"title": "<title>", "kind": "charter", "obtained_how": "downloaded", "copy_of_url": "<url>", "law_id": "<law id>"}'
   ```
   A saved web page goes as `type=text/html`. It worked when the answer's `data.document.id` is set and, for a
   law's text, `data.pipeline_run_id` names the run it started (null when a run was already going).
4. For a law's text, it worked when that run's page shows the law stored, with no `source_blocked` issue for it.

To remove it: `curl -sS -X DELETE "https://civicpatch.org/api/v1/jurisdictions/<ocdid>/documents/<document id>" -H "Authorization: Bearer $CIVICPATCH_API_KEY"`;
it answers `{"data": null}`.

### The blobs bucket (one time, before the first deploy that stores blobs)

Every stored file is a `blobs` row over the private `civicpatch-blobs` bucket (`lib/buckets.py`).

1. Make the buckets: `cd ~/CivicPatch/cp-infrastructure && mise run tf-plan`, then `mise run tf-apply`. It worked
   when a second `mise run tf-plan` shows no changes.
2. If the app's R2 token lists its buckets, add `civicpatch-blobs` to it in the Cloudflare dashboard. It worked
   when a put and a presigned get of a test object in that bucket succeed with the app's key.
3. Deploy cp-infrastructure's `apps/civicpatch` manifests, which set `STORAGE_BLOBS_BUCKET`. It worked when
   `kubectl exec` into the app and a worker prints `civicpatch-blobs` for `printenv STORAGE_BLOBS_BUCKET`.
4. Dev: `cd ~/CivicPatch/civicpatch-tools && docker compose up -d civicpatch-org-s2 civicpatch-org-s2-proxy`. It
   worked when `docker compose logs civicpatch-org-s2` lists `civicpatch-blobs-nonprod` among its buckets.

## Local setup

See the [root README](../README.md) for `mise install` / Docker setup.

Once the env file is in place:

```sh
# Start the API + database + Redis
docker compose up

# API is available at http://localhost:8000
# Database is available at localhost:8003 (PostGIS)
```

## Migrations

Migrations are numbered SQL files in `database_operations/migrations/`.

```sh
# Apply all pending migrations
mise migrate_up

# Roll back the most recent migration
mise migrate_down
```

When adding a feature that changes the schema, create a new migration file:
`NNN_description.up.sql` / `NNN_description.down.sql` — do not edit existing ones.

## Testing

```sh
# Unit tests (from workspace root)
mise tcp
```

## GitHub webhook

The API listens for `pull_request` events at `POST /webhooks/github`. It uses HMAC-SHA256 signature verification (`X-Hub-Signature-256`). On each event it updates `pull_request_status` on the corresponding `jobs` row, keeping PR state in sync without polling GitHub.

An hourly background task also reconciles DB state against GitHub's open-PR list to recover from any missed events.

To register the webhook in GitHub, set the payload URL to `https://civicpatch.org/webhooks/github` and set the secret to match `GITHUB_WEBHOOK_SECRET`.

## Database schema

See [DATABASE.md](DATABASE.md) for the full Mermaid ER diagram and column notes.

## Links

- [Democracy Club — Volunteer](https://candidates.democracyclub.org.uk/volunteer/) — a similar volunteer-driven project in the UK that verifies candidate data for elections

