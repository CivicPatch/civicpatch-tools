# civicpatch-tools coding standards

## Changes

These rules keep diffs small enough for a human to reason about one thing at a time.

- Never commit or push here: the user commits by hand.
- Only make the change that was asked for. Do not refactor, reformat or improve surrounding code.
- Do not add type annotations, docstrings or comments to code you did not change.
- Never mix a structural change (rename, move, restructure) with a behavioural one (new logic, bug fix). Do the structural change first and flag it.
- Before writing any matcher, normaliser, parser or helper, search the codebase for one that already does it and say in your reply which one you reused or why none fit.
- Follow existing patterns. A new pattern needs a stated reason.
- For a change that touches more than one function, agree its shape in prose before writing code.

## Comments

- Default to none. Names and structure carry the meaning.
- Add one only for a hidden constraint, a non-obvious invariant, a workaround for a specific bug, or a cross-file contract. One line; two is the ceiling.
- Explain why, never what. No docstrings on functions whose name and signature already say it.

## Code

- Functional style: pure functions, no argument mutation. Side effects (I/O, DB, network, env reads) at the edges, pure logic in the middle.
- Pure logic never calls `get_env_vars()`, makes HTTP calls or touches the filesystem. Pass loggers, config and clients as arguments.
- Pydantic models for all structured data crossing a function or module boundary. No raw dicts between layers. Validation lives in the model.
- One level of abstraction per function. Return early rather than nest.
- Files under 300 lines; 400 is the ceiling.
- Python naming: `snake_case` for variables, functions, modules; `PascalCase` for classes.
- No abbreviations on data-layer names: DB columns, API fields, cross-boundary keys use full words (`pull_request_url`, not `pr_url`).
- No magic strings: a literal that is compared, dispatched, stored under or repeated gets a named module-level constant. One-off display strings are fine.
- Plain over clever: explicit loops and a few named steps, never a dense one-liner, walrus or set algebra.
- No speculative optionality: a value the context guarantees is required, not `| None` with a fallback. Before adding a fallback or empty-state branch, check the state can occur; if it can't, don't add it.
- Replace, don't keep both: when new code supersedes old, move every caller and delete the old path in the same change. No deprecation shims.
- Ambiguous input is refused with the reason, for a person to settle. No chains of guesses.
- Prefer immutable data: frozen models, and append-only rows over overwriting in place.
- `get_` reads our database; `fetch_` calls a third party.
- `mise run lint` enforces the rest: function length, imports at the top, bare and blind excepts, boolean flag arguments, magic numbers. An import that must sit inside a function (circular import, optional heavy dependency) carries `# noqa: PLC0415` and the reason.
- `mise run hotspots` ranks files by commits times complexity. A change that lands in a top-ten file is a reason to simplify that file first, or to say why not.

## Testing

- Every new function has a test. Pure functions are tested directly with no mocks; mock only real process boundaries (database, network, third-party APIs). More than two mocks for one check means the wrong layer.
- A test observes the behaviour the change alters, not a proxy for it. Say plainly what no test covers.
- Touching a prompt eval (its cases, labels, inputs, scoring, a run, or a prompt it judges): follow the `evals` skill.
- Always `mise run <task>`, never `uv run pytest`: `tpipes`, `pytest-shared`, `tcp`, `tcp-integration`. `evals` are paid: never run unasked.
- Typechecks: `typecheck-cp`, `typecheck-pipelines`, `typecheck-shared`, `typecheck-fe`. `LiteralString` in SQL is the injection guard; keep it typing.

## Done

Before saying a change is done, unasked:

1. Reread the whole diff as a reviewer: names, layers, duplication, anything untested. Fix what that finds.
2. Run the tests, typechecks and `mise run lint` for what changed, and report the results, failures included. Green tests are not the review.

## Security

- Never hardcode secrets, tokens or credentials. Read them through the project's `get_env_vars()`.
- Parameterized queries only. Never interpolate user input into SQL.
- Never log env vars, tokens, passwords or credential values. Log keys or redacted placeholders.
- Verify HMAC signatures before processing any inbound webhook payload.

## Errors

- Catch only what you can handle. If you need the logging side effect but cannot recover, log and re-raise.

## Workspace

- uv workspace: `pipelines`, `civicpatch.org`, `shared` are sibling packages. Cross-cutting logic goes in `shared`. Each project's `src/` is the package root, so no `src.` prefix in imports.
- Schema questions: `mise run psql -- -c "\d <table>"`. Never infer schema from migration files.

## Domain words

The model is Popolo. One word per concept, so searches find all the code.

- **organization**, never "body" (a council, mayor's office, school board). Exception: text inside an LLM prompt.
- **post** (the position) or **membership** (someone holding it), never "seat". Don't mass-rename old "seat" wording.
- **post role** (the role that wins and names the post) and **member roles** (the rest, on the membership), never "title".

Law follows ELI's levels (FRBR's Work, Expression, Item) in American words.

- **law**: a constitution, statute, charter or code (ELI LegalResource), never "law source" or "legal resource".
- **law version**: a text of a law as read (`law_versions`), never "source page" or "legal expression".
- **table of contents**: the page that lists a law's parts, the link a law is saved by, never "index" (in law
  publishing an index is the subject index; USLM's `toc`).
- **part**: a page of a law below its table of contents (`part_of_law_id`; schema.org `isPartOf`).
- **blob**: a stored file, law or not.

