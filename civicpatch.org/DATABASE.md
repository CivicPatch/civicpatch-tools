# Database Schema

> **This is the authoritative schema reference.** Keep this diagram in sync with migrations. Whenever a migration adds, renames, or drops a column, table, or index, update the chart below.
>
> Types suffixed `_null` (e.g. `text_null`) are nullable. All others are NOT NULL.

```mermaid
erDiagram
    %% idx = regular index, functional idx noted inline
    users {
        uuid            id              PK
        text            provider        "unique: (provider, provider_user_id)"
        text            provider_user_id
        text            email
        text            username        "unique, not null; backfilled from id (192); CHECK letters/digits/./_/- only, <=50 chars (193)"
        text            role            "default: 'default', CHECK IN ('default','contributors','maintainers','admins')"
        timestamptz_null last_login_at  "set by upsert_user on every successful sign-in"
        timestamptz_null created_at
    }

    jurisdictions {
        text            jurisdiction_ocdid  PK
        text            status              "check: active|inactive, default: active. inactive = removed from the synced jurisdictions.yml upstream; derived from presence in the file, never read out of it"
        text_null       state               "idx"
        text            level               "idx, default: 'local'"
        jsonb_null      data                "idx: (data->>'geoid'), LOWER(data->>'name'); the open-data entry"
        text            search_text         "idx: GIN to_tsvector('simple',_), GIN gin_trgm_ops; default: ''; name+display_name+state code+state name, maintained by sync"
        text_array      meta_parent_ocdids  "idx: GIN; default: '{}'; ancestry most-specific-first, incl. the implied state; written by GenerateMapsWorkflow's boundary overlay"
        text_null       name                "240: the entry's name, written by the sync beside data; readers still use data"
        text_null       url                 "240: the entry's url, written by the sync"
        int_null        population          "240: the entry's population, written by the sync"
        text_null       geoid               "240: the entry's geoid, written by the sync"
        text_null       wiki_url            "240: the entry's wiki_url, written by the sync"
        text_null       extras_government_form "cp.org's own, set by a person or a scrape, never by the open-data sync; check: the ten GovernmentForm values (251 added village_board, 265 county_court, 268 plantation, each a state's own form); null = the config files decide"
        jsonb_null      extras_government_form_source "284: who set extras_government_form: a person ({user_id}) or a pipeline 2 run ({pipeline_run_id, quote}); a run never replaces a person's; check: null when the form is; null = not known"
        jsonb_null      extras_organizations "252: what the governing law says the government is made of, a flat list of OCD Posts each naming its organization_id (shared.schemas.GoverningLawOrganizations); written only by the organizations collector; its posts' selection_method overrides the role's for this jurisdiction's fold; null = not yet read"
        timestamptz_null updated_at
    }

    synced_files {
        text            path                PK
        text            blob_sha            "last-synced git blob SHA (sync cursor); data_source/** only"
        timestamptz     synced_at           "default: now()"
    }

    output_hashes {
        text            target              PK
        text            content_hash        "sha256 of the rows last written there; `synced_files` pointed outward, so a sweep can tell a change from a rewrite"
        timestamptz     written_at          "default: now(); set only after the write is confirmed"
    }

    changesets {
        uuid            id                  PK
        text            kind                "CHECK scrape|sheet_import|roster_edit|jurisdiction_edit|rollback (189; people_edit renamed roster_edit in 229). No default — a writer that does not say its producer should fail"
        text            jurisdiction_ocdid  FK  "idx"
        uuid_null       created_by_user_id FK  "the system user for a scrape nobody asked for; see Actors"
        timestamptz_null published_at       "set when a reviewer approves; this is the publish state"
        timestamptz_null dismissed_at       "set when a reviewer rejects. check: not both set"
        timestamptz_null verified_at       "185: when a *person* stood behind it, not when it published. Equal to published_at for every row so far, because nothing has ever auto-published; once the cadence flush lands a changeset can publish with published_at set and this NULL"
        text_null       dismissed_reason    "CHECK rejected|cancelled|errored|superseded|expired (208: expired = a sheet import the reaper dismissed after a week undecided)"
        uuid_null       resolved_by_user_id FK  "whoever published or dismissed it; NULL means not resolved yet"
        text_null       change_url          "where the change landed: a commit URL going forward, a PR URL on backfilled rows"
        timestamptz     created_at
        timestamptz_null updated_at
        uuid_null       batch_id            FK  "idx. NULL for every changeset made outside a batch, which is most"
        text            changeset_state     "GENERATED — open|published|dismissed. 170 cut it from five: running and failed are states of an attempt, and the attempt has its own table now. 177 renamed it from `state`, which collided with jurisdictions.state and left it with zero readers; 178 settled 'ready' → 'open' — 'pending' is taken by issues.status, and open is what an OSM changeset is"
        uuid_null       parent_changeset_id FK  "189. idx. ON DELETE SET NULL. The changeset this one layers on — live_roster_changeset (any kind except jurisdiction_edit) at mint time, resolved once rather than re-derived by every reader. A review pass's people_edit is the exception (223): its parent is the scrape it corrects. idx: UNIQUE (parent_changeset_id, created_by_user_id) WHERE kind = people_edit AND open — one review edit per person per scrape"
        jsonb_null      proposal_counts     "209. sheet_import only: {people, change_counts} counted at import against the roster published then. The batch page reads it instead of rebuilding every roster; NULL on other kinds, or where counting failed at import. 209 dropped the batches made before it"
        text_null       comment             "214. Why, in the admin's words; the rollback route requires it. 214 also minted one rollback changeset per (user, jurisdiction) for withdrawals filed before withdraw was a claim kind, with this set to say so"
    }

    pipeline_runs {
        uuid            id                  PK  "169: split back out of changesets, undoing 147"
        text            kind                "248: which pipeline (check: people_collector|governing_law_collector|organizations_collector, mirrors PipelineRunKind; no default: a writer says which pipeline it is). The cap, llm_calls, issues, cancel and the stale sweep serve every kind; the scrape's scheduling (LAST_ATTEMPT_JOIN, the unfinished-run sets, IN_FLIGHT_SQL, the per-run cost and time averages) and its monthly budget read only people_collector (249)"
        text            jurisdiction_ocdid  "NOT NULL — a run is always about somewhere"
        uuid_null       changeset_id        FK  "the proposal this run minted, NULL until ingest succeeds. ON DELETE SET NULL"
        text_null       status
        int_null        progress
        jsonb           arguments_json      "170: moved off changesets. What the scrape was asked to fetch"
        numeric_null    pipeline_run_cap_usd "183: the ceiling this run was dispatched under. 269: from its state's and pipeline's pipeline_settings row, else the pipeline's DEFAULT_RUN_CAP_USD (the scrape's NULL means inherit pipeline.yml). Resolved inside register_run's INSERT, so neither dispatch path can forget the lookup. Recorded rather than only resolved: the llm_calls total cannot say what it was measured against"
        uuid_null       created_by_user_id  FK
        timestamptz_null finished_at        "NULL means in flight; the stale-run sweep reads this"
        text_null       state_batch_id       "271: the claiming state batch's Temporal run id; NULL when started by hand. Partial idx (NOT NULL). A collector's candidates leave out places this batch already tried"
        timestamptz     created_at          "283: idx (jurisdiction_ocdid, kind, created_at DESC): each pipeline's newest run per jurisdiction"
        timestamptz     updated_at
    }

    llm_calls {
        uuid            id                  PK
        uuid            pipeline_run_id     FK  "idx. ON DELETE CASCADE — a call outlives nothing"
        text            prompt_name         "which prompt, not which step — steps get renamed and split, and this is the key the evals use. 246: municipality_officials became elected_officials"
        text_null       source_url          "what it read; with chunk_* these DESCRIBE a call, they do not identify it. The cache folder is format_url_to_folder(source_url), so it is derived, not stored"
        smallint_null   chunk_index
        smallint_null   chunk_count
        smallint        attempt             "transport retry inside one call (with_retry)"
        smallint_null   seed                "the OTHER loop: NULL = first heuristics pass, 1 = re-run with a new seed"
        text            gateway             "openrouter"
        text            model               "the slug we asked for"
        text            routed_model        "the versioned slug served"
        text            upstream_provider   "AtlasCloud, DigitalOcean"
        text_null       generation_id       "OpenRouter id, key to /api/v1/generation. idx: UNIQUE (pipeline_run_id, generation_id) WHERE generation_id IS NOT NULL — a resubmitted artifact re-sends the same calls, and a plain INSERT double-counted spend"
        int             input_tokens
        int             output_tokens
        int             cached_input_tokens
        int             reasoning_tokens
        numeric_null    cost_usd            "CHARGED, never computed. The price table this replaced fell through to zero for an unlisted (model, provider) pair, so a model bump reported free work. 245: NULL = the provider stated none (grounded Gemini); sums skip it, never read as free"
        bool            web_search
        int_null        duration_ms
        text_null       finish_reason       "OpenRouter's, verbatim. 'length' = WE truncated it at _MAX_OUTPUT_TOKENS, so it billed in full and could never parse"
        text_null       error     "ours: NULL = we used the response. One column, not a boolean beside it, so the two cannot disagree"
        timestamptz     created_at
    }

    changeset_batches {
        uuid            id                  PK
        text            kind                "CHECK sheet_import|state_scrape — mirrors BatchKind, NOT changesets.kind (a batch covers a whole state)"
        text            lock_key            "idx: (lock_key, started_at DESC). 'sheet:<id>' | 'state:wa' — what this run must not race"
        jsonb           arguments_json      "producer-specific inputs: the spreadsheet, or the state and how many"
        text            status              "CHECK running|succeeded|failed. lifecycle only, never progress"
        int_null        items_total         "how many the run will attempt. progress is count(changesets WHERE batch_id) out of this — the changesets are the items, so no counter and no result blob"
        text_null       error               "the batch itself failing: an exception, or abandoned"
        jsonb           errors              "RowError[]: sheet rows rejected at start, jurisdictions that failed during ingest (line null)"
        int_null        rows_read           "sheet rows read at start; null for batches that read no sheet"
        uuid            started_by_user_id  FK
        timestamptz     started_at
        timestamptz_null finished_at        "UNIQUE (lock_key) WHERE finished_at IS NULL — the lock, one running batch per target"
    }

    people {
        uuid            id                  PK
        text            jurisdiction_ocdid  FK  "idx"
        jsonb           data                "134: being retired into the columns below; still authoritative until every reader moves"
        text_null       name                "NULL when the fold names a person by a claim alone, with no live record; 219 dropped the NOT NULL 136 set once the old `data` column was retired"
        text_array      other_names         "134"
        text_array      phones              "134"
        text_array      emails              "134"
        text_array      urls                "134"
        text_array      source_urls         "134"
        text_null       image               "134"
        text_null       cdn_image           "134"
        timestamptz_null updated_at         "ours, not the source's: PERSON_UPSERT stamps now() on insert and on any real change; its DO UPDATE has a WHERE so an unchanged republish does not move it"
    }

    pipeline_outcomes {
        text            jurisdiction_ocdid  PK  "286: derived from pipeline_runs and pipeline_run_issues, one row per (jurisdiction_ocdid, kind). Written only by database/pipeline_outcome_refresh.py, beside every run and issue write, under an advisory lock per pair; one_offs/05 rebuilds it"
        text            kind                PK
        text            outcome             "check: failed|warning|not_run|ok, from the newest finished, uncancelled run"
        uuid_null       latest_run_id       FK  "idx. ON DELETE CASCADE"
        text_null       latest_status
        timestamptz_null latest_finished_at
        text_array      issue_types         "the latest run's pending issue types, sorted"
        uuid_null       running_run_id      FK  "the newest unfinished run. idx. ON DELETE CASCADE"
        text_null       running_step
        timestamptz_null running_updated_at
    }

    pipeline_run_issues {
        uuid            id                  PK
        uuid            pipeline_run_id     FK "unique: (pipeline_run_id, issue_type) — one issue of a type per run, so a retried activity refreshes"
        text            issue_type
        jsonb           data                "default: {}"
        text            status              "idx WHERE pending, check: pending|resolved|superseded"
        timestamptz_null resolved_at
        boolean         is_flagged          "default: false"
        timestamptz     created_at
    }

    changeset_issues {
        uuid            id              PK
        uuid            changeset_id    FK "idx"
        text            issue_type
        jsonb           data            "default: {}"
        text            status          "idx WHERE pending, check: pending|resolved|superseded"
        timestamptz_null resolved_at
        boolean         is_flagged      "default: false"
        timestamptz     created_at
    }

    review_sessions {
        uuid            id                      PK
        uuid            user_id                 FK
        text            state_code              "idx: unique (user_id, state_code) WHERE ended_at IS NULL"
        int             session_length
        int             current_entry_number    "default: 1"
        timestamptz     updated_at              "default: NOW()"
        timestamptz_null ended_at
        timestamptz_null created_at
    }

    review_session_entries {
        uuid            id                  PK
        uuid            review_session_id   FK  "idx: (review_session_id, status, created_at DESC)"
        text_array      changeset_ids
        text            jurisdiction_ocdid      "idx: unique WHERE status = 'claimed'"
        text            status              "CHECK claimed|passed|saved|resolved, default claimed. Migration 176 — it had none, and the four values had no enum either"
        int_null        entry_number
        timestamptz_null created_at
        timestamptz_null resolved_at
    }

    api_keys {
        int             id              PK
        uuid            user_id         FK  "idx"
        text            api_key_suffix
        text            api_key_hash        "idx"
        timestamptz_null created_at      "default: now()"
        timestamptz_null revoked_at      "idx"
        text            scope           "258: check: full|agent, mirrors ApiKeyScope; default: agent (keys before 258 are full)"
        text_null       label           "258: what the key is for, e.g. Claude Code on laptop"
        timestamptz_null last_used_at   "258: last successful lookup, written at most once a minute; null = unused since 258"
    }

    api_usage_limits {
        int             id          PK
        uuid            user_id     FK  "unique"
        int             daily_limit
    }

    activity_types {
        text            type                PK
    }

    activity {
        uuid            id                  PK
        text            type                FK  "references activity_types(type)"
        text_null       jurisdiction_ocdid  "idx"
        text_null       changeset_id        "the changeset the change belongs to; NULL for non-review changes"
        jsonb_null      changes             "type-specific payload; {field,from,to} diff for edit_person"
        uuid_null       user_id             FK  "the system user when no person did it; see Actors"
        timestamptz     created_at          "idx: created_at DESC, default: now()"
    }

    source_records {
        uuid            id                  PK
        uuid            changeset_id        FK  "idx; ON DELETE CASCADE — which scrape"
        text            jurisdiction_ocdid  FK  "idx"
        text            name                "verbatim, as the page spelled it"
        text_array      other_names         "210: default '{}'; names the source states outright (a sheet row); empty for a scrape"
        text            label               "idx; verbatim. ONE RECORD PER LABEL is the contract with the pipeline — a person seen under two titles is two rows"
        text_null       organization_placed_by "267: what placed it in its organization: role, heading, jev or llm (CHECK; mirrors OrganizationPlacedBy); null for ingest's default, sheets, edits and older rows. A card raises uncertain_organization on an llm one"
        text_null       organization_label  "260: verbatim, the organization as the page writes it over the person; organization_id is matched from it, so a placement can be re-matched; null before 260 and for sheets and edits"
        text            source_url          "the page this source record came from"
        text_null       url                 "the person's own link"
        text_null       phone
        text_null       email
        text_null       image               "where the photo came from; named as on people"
        text_null       cdn_image           "where we put it (R2). Stored, not composed from a template — where a file lives is a fact"
        text_null       start_date          "text, not date: sources give partial dates (2024, 2024-01)"
        text_null       end_date
        uuid            person_id           "224: NOT NULL, idx; moved here from source_record_identities. The matcher's answer at ingest, never rewritten: a re-link is a source_record/person_id claim. No FK: ids are minted at ingest, the people row arrives at publish"
        uuid            organization_id     FK "203: idx; 205: NOT NULL, ON DELETE RESTRICT (organizations.delete moves a body's rows to the default first) — which body's extraction produced it; 204 backfilled pre-203 rows; ingest stamps unstamped rows with the default and fails on an id that is not a current body"
        timestamptz     created_at          "default: now()"
    }

    law_versions {
        uuid            id                  PK  "247: one distinct text of a law, apart from source_pages (the people scrape's). default gen_random_uuid()"
        uuid            law_id              FK  "280: NOT NULL, ON DELETE CASCADE; its kind is the law's. Unique (law_id, text_blob_id): the same text again moves last_checked_at"
        text            source_url          "check: <> ''. The page read"
        uuid            text_blob_id        FK  "278: blobs; the markdown"
        uuid_null       file_blob_id        FK  "282: blobs; the file it was read from (its content_type on the blob); null = stored before 282"
        timestamptz     first_seen_at       "280: was collected_at. default now()"
        timestamptz     last_checked_at     "280: a run read this text again. default now()"
        uuid            pipeline_run_id     FK  "280: the run that first read it; check: exactly one of pipeline_run_id, uploaded_by_user_id"
        uuid            uploaded_by_user_id FK  "280: users"
    }

    pipeline_run_law_versions {
        uuid            pipeline_run_id     PK  "285: FK pipeline_runs, ON DELETE CASCADE; the pipeline 1 run that read it. Pipeline 2 reads each place's latest run's"
        uuid            law_version_id      PK  "285: FK law_versions, ON DELETE CASCADE; idx"
    }

    jurisdiction_documents {
        uuid            id                  PK  "289: a file a person added to a place: a copy of a url a pipeline couldn't download, or a file with no url (a clerk's email). default gen_random_uuid()"
        text            jurisdiction_ocdid  FK  "jurisdictions; idx: (jurisdiction_ocdid, created_at DESC)"
        uuid            file_blob_id        FK  "blobs"
        text            title               "check: <> ''"
        text            kind                "check: constitution, statute, charter, code, optional_plan, ballot_measure, roster, minutes, letter"
        text            obtained_how        "check: downloaded, emailed, mailed"
        text            copy_of_url         "nullable; check: <> ''. idx: (copy_of_url, created_at DESC) where not null. A law whose url this is reads the newest, from any place"
        text            publisher           "nullable; check: <> ''"
        text            obtained_from       "nullable; check: <> ''. An office, never a person's email"
        date            document_date       "nullable"
        date            current_through     "nullable"
        date            received_on         "nullable"
        text            note                "nullable; check: <> ''"
        uuid            added_by_user_id    FK  "users"
        timestamptz     created_at          "default now()"
    }

    document_tags {
        uuid            document_id         PK  "289: FK jurisdiction_documents, ON DELETE CASCADE"
        text            tag                 PK  "check: scanned, partial, certified_copy, draft"
        uuid            added_by_user_id    FK  "users"
        timestamptz     created_at          "default now()"
    }

    law_documents {
        uuid            law_id              PK  "289: FK laws, ON DELETE CASCADE; the document is that law's whole text"
        uuid            document_id         PK  "FK jurisdiction_documents, ON DELETE CASCADE; idx"
        text            law_url             "check: <> ''. The law's url when linked: a url saved since leaves the document behind"
        uuid            linked_by_user_id   FK  "users"
        timestamptz     created_at          "default now()"
    }

    upload_links {
        uuid            id                  PK  "289: a maintainer's one-time link for sending one document's file; using it deletes the row. default gen_random_uuid()"
        text            jurisdiction_ocdid  FK  "jurisdictions"
        jsonb           description         "what the file is, as DocumentDescription (schemas/documents.py)"
        text            token_hash          "check: <> ''. The token itself is never stored"
        uuid            created_by_user_id  FK  "users; the document is theirs"
        timestamptz     created_at          "default now()"
        timestamptz     expires_at          "check: > created_at"
    }

    blobs {
        uuid            id                  PK  "275: one row per stored object; a table that needs a file points here by blob_id. default gen_random_uuid()"
        text            bucket              "idx: unique (bucket, key); check: <> ''"
        text            key                 "the content's sha256: the same bytes in a bucket are one object and one row; check: <> ''"
        text            sha256              "check: <> ''"
        text            content_type        "check: <> ''"
        bigint          size_bytes          "check: >= 0"
        timestamptz     created_at          "default now()"
    }

    laws {
        uuid            id                  PK  "274: a law's table of contents, one per kind per place, and its parts (shared.schemas.Law); read by pipeline 1. default gen_random_uuid()"
        text            jurisdiction_ocdid  FK  "idx: unique (jurisdiction_ocdid, kind) where part_of_law_id is null"
        text            kind                "unchecked: the model's LawKind is the list"
        text            url                 "check: <> ''"
        text_null       name                "check: <> ''"
        text_null       citation            "check: <> ''"
        text_null       source_url          "check: <> ''. The page that cited the law, when it isn't the law's own"
        uuid_null       part_of_law_id      FK  "279: ON DELETE CASCADE; set on a part, which shares its law's kind. 281: idx: unique (part_of_law_id, url) where part_of_law_id is not null"
        int_null        sort_order          "290: a part's place in its law's table of contents, its link text in name. check: >= 1, only on a part"
        bool_null       form_of_government  "293: a part's mark from its statute's zip manifest (shared.utils.law_zip); null on a part read from the web. check: only on a part"
        uuid_null       added_by_user_id    FK  "the person who saved it, by hand or through their agent. check: exactly one of added_by_user_id, pipeline_run_id"
        uuid_null       pipeline_run_id     FK  "the run that found it"
        timestamptz     created_at          "default now()"
    }

    required_laws {
        uuid            id                  PK  "291: a kind of law every place of a state with that legal status word must have. default gen_random_uuid()"
        text            state               "idx: unique (state, lsad, kind)"
        text            lsad                "the legal status word its name ends in: city"
        text            kind                "unchecked: the model's LawKind is the list"
        text            citation            "the law that requires it: RSA 49-B:2"
        uuid            added_by_user_id    FK  "the person who saved it, by hand or through their agent"
        timestamptz     created_at          "default now()"
    }

    source_pages {
        uuid            id                          PK  "241: one row per url per run; unique: (pipeline_run_id, source_url)"
        text            source_url                  "idx: (source_url, created_at DESC); check: <> ''"
        text            jurisdiction_ocdid          FK  "idx"
        uuid            pipeline_run_id             FK  "ON DELETE CASCADE"
        uuid_null       changeset_id                FK  "idx; ON DELETE CASCADE; NULL for a run that never reached ingest"
        uuid_array      organization_ids            "default '{}'; what the fold reads the row as a read of. No FK (array)"
        text_null       page_hash                   "sha256 of preprocessed.md; NULL when never preprocessed"
        text_null       prompt_hash                 "sha256 of every prompt the page could be sent, minus its text"
        text_null       cache_path                  "the page's cached folder (original.html, preprocessed.md) in the debug bucket, <pipeline_run_id>/<path>, stored whole"
        text_null       anchor_text                 "the link text the page was reached by"
        boolean_null    is_relevant                 "NULL = the relevance check never ran"
        text_array_null relevant_urls               "links the relevance call proposed; replayed on a skip"
        text_array      heuristics_failures         "default '{}'; one reason per failed extraction attempt"
        uuid_null       unchanged_since_source_page_id FK "self; ON DELETE SET NULL; the row where the LLM last actually read this page (not the previous row); NULL = read in this run"
        timestamptz     created_at                  "default: now(); the fold's one clock"
    }

    roles {
        text            id                  PK "SLUG, not a uuid: council-member. Immune to label renames. check: id <> ''"
        text            label               "unique idx: (lower(label)); display name, renameable"
        text            status              "check: active|inactive"
        bool            is_unique           "default: false"
        int_null        priority            "NULL = unranked, sorts last"
        text            selection_method    "250: check: elected_by_voters|elected_by_members|appointed, mirrors SelectionMethod; default elected_by_voters; written by the config sync. Only elected_by_voters roles win a post"
        timestamptz     created_at
        text_null       config_path         "the open-data config file defining it; NULL = unmatched"
    }

    jurisdiction_configs {
        text            path                PK "as in open-data: data_source/tn/counties/config.yml. check: path <> ''"
        jsonb           content             "the whole file: roles, government_forms"
        text            commit_sha          "the open-data commit it was read at"
        timestamptz     synced_at           "default: now()"
    }

    role_aliases {
        uuid            id                  PK
        text            role_id             FK  "idx; ON UPDATE CASCADE, ON DELETE CASCADE"
        text            label               "242: unique idx: (role_id, lower(label)); may repeat across roles (the record's organization, then priority, picks). Was unique across ALL roles"
        text            status              "check: active|candidate, default: candidate"
        timestamptz     created_at
    }

    organizations {
        uuid            id                  PK
        text            jurisdiction_ocdid  FK  "unique: (jurisdiction_ocdid, name)"
        text            name                "one body — City Council, Township Board. Every jurisdiction has a default 'Government' one unconditionally (migration 195); named non-default bodies are created explicitly, not yet by any production path"
        text_null       url                 "198: a scrape target of the body's own, distinct from the jurisdiction's site; null for the default org"
        int             sort_order          "default: 0; display order only"
        boolean         meta_is_default     "202: default false; idx: unique (jurisdiction_ocdid) WHERE meta_is_default. Unflagged jurisdictions fall back to the first by (sort_order, name)"        timestamptz     created_at          "default: now()"
    }

    divisions {
        text            ocdid               PK "ocd-division/...; minted lazily when a post needs it"
        text            jurisdiction_ocdid  FK
        timestamptz     created_at          "default: now()"
    }

    posts {
        uuid            id                  PK "218: uuid5 over (organization_id, role_id, division_ocdid), the fold's PostKey.post_id, minted by the caller; also unique (id, organization_id) so memberships can FK the pair — kept: that column feeds a partial unique index and its failure would be silent"
        text            jurisdiction_ocdid  FK "denormalised for direct queries; 121 dropped the composite FK — a mismatch is visible, not silent"
        uuid            organization_id     FK
        text            role_id             FK "ON UPDATE CASCADE; the POST's own role — other roles the label named are parsed from it, not stored (226)"
        text_null       role_label          "264: what the post is called, written by the fold on every rebuild: what the place's law calls the role in that organization, else its config form, else the role's label (266 dropped organizations.extras_role_labels). Replaced the post_role_label() function"
        text            division_ocdid      FK "ON UPDATE CASCADE"
        timestamptz     created_at          "default: now(). Headcount and tracked are claims since 243 (defaults 1 / true), so a row is only its key"
    }

    memberships {
        uuid            id                  PK "227: PK (id, opened_at). uuid5(person, post), the key claims name, so every row of one membership shares it"
        uuid            post_id             FK "ON UPDATE CASCADE (218), and composite FK (post_id, organization_id) ON UPDATE CASCADE"
        uuid            organization_id     "unique idx: (person_id, organization_id) WHERE closed_at IS NULL — one open post per body"
        uuid            person_id           FK
        jsonb           sources             "206: default []; Popolo sources — [{url, note}], one per label a source gave for this membership, note verbatim, url the page (null only on rows 206 backfilled without a matching source record). Replaced source_labels; SQL function membership_source_labels(sources) gives the distinct notes in order for readers still named source_labels"
        text_null       label               "231 (10a): a human's label claim, else what the newest read's labels said beyond the post: designations, extra roles, unmatched text, joined with \", \". NULL = the post says it all"
        text_null       start_date          "144: text, not date — sources give partial dates and Popolo allows them (3,513 of 4,547 on dev are partial). From the source; we do not infer it"
        text_null       end_date            "144: text, as start_date. From the source — NOT set when someone stops appearing"
        timestamptz     opened_at           "225: was first_seen_at. PK part (227). When this period opened: stamped with when its facts were observed, never a page's date"
        timestamptz_null closed_at          "When this period closed; NULL = open. Not end_date, which is often a future term end"
    }

    claims {
        uuid            id                  PK
        text            entity_type         "CHECK post|membership|person|jurisdiction|organization|source_record|source_page|claim (last three 214: what a withdraw can name); no FK — heterogeneous subjects, the price of an event log"
        uuid            entity_id           "no FK; deletes are refused rather than cascaded. For entity_type membership, since 216: membership_id(person, post) = uuid5 over the person and the fold's post id (SQL function, twin of shared.utils.membership_ids); rows keyed by a memberships row id are the pre-216 originals, read by today's publish until the fold replaces it"
        text_null       field_path          "NULL only on a withdraw, which names a whole fact (CHECK, 214). Otherwise the field: list fields (incl. post_id since 159) key on the value, scalars on the field; the two partial indexes from 137 that enforced this were DROPPED in 187, since history means several rows can now exist per key"
        text            kind                "CHECK accept|reject|withdraw (214). A withdraw's entity is the fact it cancels: entity_type claim|source_record|source_page, entity_id that row's id, value 'null'; idx: (changeset_id) WHERE kind = 'withdraw' (218). A claim applies while claim_is_live(id) (236: SQL function, twin of core/projection/live_facts.py; a withdraw can itself be withdrawn). The withdrawn_* columns went in 236"
        jsonb_null      value               "corrections only; NULL = deliberately empty, which is why kind exists"
        jsonb           sources             "[{note, url}] — note may stand alone: 'phoned the clerk'. NOT NULL and non-empty since 220: a claim says where it came from, and an internal action records its own name"
        uuid            created_by          FK "NOT NULL — a claim nobody made is not a claim. Permanent since 187: a re-statement inserts, it never overwrites this. Renamed from asserted_by in 191, same reasoning as created_at below"
        timestamptz     created_at          "idx: (entity_type, entity_id, field_path, created_at DESC), widened in 187 to serve `asserted_values`. APPEND-ONLY since 187 — history is only trustworthy if rows never change. Renamed from asserted_at in 191: the table is insert-only, so there is no separate created/asserted moment, and this matches every other table's naming"
        uuid            changeset_id        FK "188. idx. Which changeset CREATED this claim — write-once, nothing updates it after insert. NOT NULL since 235 (234 attached the old ones); ON DELETE CASCADE, as source_records"
    }

    pipeline_settings {
        text            state               PK "269: with kind. No FK — `jurisdictions.state` is a column, not a table"
        text            kind                PK "check mirrors PipelineRunKind: every pipeline's settings, per state. Replaces state_settings and collector_settings"
        int_null        cadence_days        "NULL = manual: no schedule. CHECK > 0"
        date_null       cadence_anchor      "ScheduleIntervalSpec(offset=), so states stagger"
        numeric_null    pipeline_run_cap_usd "one run's ceiling. NULL = the kind's default"
        numeric_null    monthly_cap_usd     "this state's month for this pipeline. NULL = no ceiling; both CHECK >= 0, 0 means spend nothing"
        uuid_null       updated_by_user_id  FK
        timestamptz     updated_at
    }

    global_settings {
        int             id                  PK "CHECK (id = 1) — a single-row table that says so rather than hoping. Seeded by the migration, so every reader is a plain SELECT"
        numeric_null    monthly_cap_usd     "every pipeline in every state, together. NULL = no ceiling. A shared ceiling, NOT an allocation: SUM(pipeline_settings.monthly_cap_usd) may exceed it, and the UI shows that rather than refusing it"
        uuid_null       updated_by_user_id  FK
        timestamptz     updated_at
    }

    roster_comparison_runs {
        uuid            id                  PK "256: an uploaded roster (an agent's conversion of a state's officials) compared with civicpatch's. Kept forever, so a state's numbers can be followed across runs. Writes nothing else"
        text            state               "idx: (state, started_at DESC)"
        text            level               "262, CHECK state|counties|local, default local. Rows resolve only within it; runs saved before 262 are local"
        uuid            started_by_user_id  FK
        timestamptz     started_at
        jsonb           source_columns      "our field → the original file's column(s), as the agent reported them"
        jsonb           corrections         "what the agent's conversion changed in jurisdiction_ocdid or name; its own account, never checked"
        jsonb           left_out_rows       "263, default []: the original file's row numbers the user agreed to leave out; the agent's own account, never checked"
        jsonb           rates               "ComparisonRates for the state: counts only, percentages derived where shown"
        int             jurisdictions_not_named "civicpatch jurisdictions of the state at this level the upload never named; saved before 262, it counts every level"
    }

    roster_comparison_jurisdictions {
        uuid            run_id              PK "FK ON DELETE CASCADE"
        text            jurisdiction_ocdid  PK
        jsonb           rates               "ComparisonRates for this jurisdiction"
    }

    roster_comparison_people {
        uuid            run_id              PK "FK ON DELETE CASCADE"
        text            jurisdiction_ocdid  PK
        int             position            PK "order within the jurisdiction: uploaded rows first, then civicpatch-only people"
        text            outcome             "CHECK matched|possible_match|only_in_uploaded_data|only_in_civicpatch (PersonOutcome)"
        int_null        source_row          "row number in the original file; NULL for only_in_civicpatch"
        uuid_null       person_id           "no FK: the run keeps what civicpatch held then, even after a delete"
        jsonb           comparison          "the whole PersonComparison: uploaded row, candidates, per-field levels and values, warnings"
    }

    roster_comparison_drafts {
        uuid            id                  PK "257: an upload sent in batches through MCP tools (agents whose shell cannot reach the API). Deleted when finished into a run; expires after a day"
        uuid            owner_user_id       FK "ON DELETE CASCADE; only the owner may add rows or finish"
        timestamptz     created_at          "idx"
        text            state
        text            level               "262, CHECK state|counties|local, default local"
        jsonb           source_columns
        jsonb           rows                "UploadedRow[] appended batch by batch"
        int             row_count           "kept beside rows so the 20,000-row cap is checked without reading them"
    }

    roles ||--o{ role_aliases : "role_id"
    jurisdictions ||--o{ organizations : "jurisdiction_ocdid"
    jurisdictions ||--o{ divisions : "jurisdiction_ocdid"
    jurisdictions ||--o{ posts : "jurisdiction_ocdid"
    organizations ||--o{ posts : "organization_id"
    organizations ||--o{ source_records : "organization_id"
    roles ||--o{ posts : "role_id"
    divisions ||--o{ posts : "division_ocdid"
    posts ||--o{ memberships : "post_id"
    people ||--o{ memberships : "person_id"
    users ||--o{ claims : "created_by"
    changesets ||--o{ claims : "changeset_id"
    changesets ||--o{ changesets : "parent_changeset_id"
    users ||--o{ changeset_batches : "started_by_user_id"
    changeset_batches ||--o{ changesets : "batch_id"
    changesets ||--o{ source_records : "changeset_id"
    jurisdictions ||--o{ source_records : "jurisdiction_ocdid"
    jurisdictions ||--o{ source_pages : "jurisdiction_ocdid"
    pipeline_runs ||--o{ source_pages : "pipeline_run_id"
    laws ||--o{ law_versions : "law_id"
    jurisdictions ||--o{ jurisdiction_documents : "jurisdiction_ocdid"
    blobs ||--o{ jurisdiction_documents : "file_blob_id"
    users ||--o{ jurisdiction_documents : "added_by_user_id"
    jurisdiction_documents ||--o{ document_tags : "document_id (ON DELETE CASCADE)"
    jurisdiction_documents ||--o{ law_documents : "document_id (ON DELETE CASCADE)"
    laws ||--o{ law_documents : "law_id (ON DELETE CASCADE)"
    jurisdictions ||--o{ upload_links : "jurisdiction_ocdid"
    users ||--o{ upload_links : "created_by_user_id"
    blobs ||--o{ law_versions : "text_blob_id"
    blobs ||--o{ law_versions : "file_blob_id"
    pipeline_runs ||--o{ pipeline_run_law_versions : "pipeline_run_id"
    law_versions ||--o{ pipeline_run_law_versions : "law_version_id"
    jurisdictions ||--o{ laws : "jurisdiction_ocdid"
    users ||--o{ laws : "added_by_user_id"
    users ||--o{ required_laws : "added_by_user_id"
    laws ||--o{ laws : "part_of_law_id (ON DELETE CASCADE)"
    pipeline_runs ||--o{ laws : "pipeline_run_id"
    changesets ||--o{ source_pages : "changeset_id"
    source_pages ||--o{ source_pages : "unchanged_since_source_page_id"
    jurisdictions ||--o{ changesets : "jurisdiction_ocdid"
    jurisdictions ||--o{ people : "jurisdiction_ocdid"
    jurisdictions ||--o{ pipeline_runs : "jurisdiction_ocdid"
    changesets ||--o| pipeline_runs : "changeset_id"
    pipeline_runs ||--o{ llm_calls : "pipeline_run_id"
    pipeline_runs ||--o{ pipeline_run_issues : "pipeline_run_id (ON DELETE CASCADE)"
    pipeline_runs ||--o{ pipeline_outcomes : "latest_run_id, running_run_id (ON DELETE CASCADE)"
    changesets ||--o{ changeset_issues : "changeset_id (ON DELETE CASCADE)"
    users ||--o{ review_sessions : "user_id"
    users ||--o{ changesets : "created_by_user_id"
    users ||--o{ api_keys : "user_id (ON DELETE CASCADE)"
    users ||--o| api_usage_limits : "user_id (ON DELETE CASCADE)"
    activity_types ||--o{ activity : "type"
    users ||--o{ activity : "user_id (ON DELETE SET NULL)"
    users ||--o{ pipeline_settings : "updated_by_user_id"
    users ||--o{ global_settings : "updated_by_user_id"
    jurisdictions ||--o{ activity : "jurisdiction_ocdid"
    roles ||--o{ activity : "jurisdiction_ocdid"
    review_sessions ||--o{ review_session_entries : "review_session_id"
    users ||--o{ roster_comparison_runs : "started_by_user_id"
    roster_comparison_runs ||--o{ roster_comparison_jurisdictions : "run_id (ON DELETE CASCADE)"
    roster_comparison_runs ||--o{ roster_comparison_people : "run_id (ON DELETE CASCADE)"
    users ||--o{ roster_comparison_drafts : "owner_user_id (ON DELETE CASCADE)"
```

**Notes:**

- `jurisdictions.data` — jurisdiction metadata (name, geoid, etc.)
- `pipeline_runs` was folded into `requests` in migration 147: `changeset_id` was UNIQUE NOT NULL and every request had exactly one run, so the two tables were a vertical partition of one entity that 21 queries had to join. **Undone by 169 and 170 (2026-09-04)** — the premise stopped holding once a changeset was minted at ingest rather than at dispatch, so a run that fails has no changeset and the relationship became one-to-zero-or-one. `status`, `progress` and `arguments_json` went back to `pipeline_runs`, and `changesets.changeset_state` (then `state`) lost `running` and `failed` — those describe an attempt, not a proposal. `pull_requests` went the same way in 141 — nothing opens a pull request for a scrape any more, and every column it held either lived on `requests` already or died with the merge queue.
- **`requests` became `changesets` in migration 152**, with `request_batches` → `changeset_batches`, `source_records.request_id` → `changeset_id`, and `change_logs.request_id` → `changeset_id`. Pure rename, including every index and constraint name — a rename that leaves `requests_pkey` on `changesets` puts the old vocabulary back into the schema in a dozen places. The table grew from "a job someone asked for" and that fits only the oldest of its four producers: nobody _requests_ a sheet import, and both hand-edit kinds are born published. What all four are is a bundle of proposed changes to one jurisdiction, by one producer, at one time, awaiting a decision. `submissions` was rejected as past tense — it misnames the whole dispatched-and-running phase of a scrape, which exists at `status = PENDING, progress = 0` before it has any `source_records`, exactly the state an OSM changeset models as open-and-empty. **Migration 156 finished the job**: `issues.request_ids` and `review_session_entries.request_ids` — plural arrays 152 did not touch — became `changeset_ids`, and `requested_by_user_id` became `created_by_user_id`, matching its neighbour `resolved_by_user_id` and `changeset_batches.started_by_user_id`. It stays nullable, and the null _was_ load-bearing: a changeset with no user was machine-triggered — **superseded by migration 160**, which gives the machine a user instead. `issues.pull_request_url` kept its name at the time — it was a genuine GitHub pull request — but **migration 174 dropped it along with the `pr_opened` status**: `open_issue_pull_request` was the only writer of either and had zero callers, so nothing could set them and the webhook that looked an issue up by that url could never match. Both were vestiges of resolving an issue via a `resolve/` PR against open-data.
- **`change_logs` became `activity`, and `change_log_types` became `activity_types`, in
  migration 190.** Pure rename, same idiom as 152 above (every index and constraint name moves
  too). The table started as a log of edits, then grew to carry pipeline-run events as well, and
  the home page's live feed — the reason for this rename — reads it as neither logs nor changes
  but the thing a user watches happen. The API route stays `/api/v1/change_logs`; that is a
  contract, not a mirror of the table name.
- **`issues` split in two in migration 186.** One table held two different things behind one
  polymorphic reference: `changeset_ids text[]` carried a changeset id — or a *pipeline-run* id
  when the scrape died before minting a changeset — as text, with no foreign key either way.
  `pipeline_run_issues` says a run went wrong (`pipeline_error`, `cost_cap_reached`,
  `fewer_than_expected`, `no_roster_found`, `domain_inactive`); `changeset_issues` says a person
  flagged something about a proposal (`user_reported`). Each side now names its subject with a
  real FK, and the run side reaches a jurisdiction through `pipeline_runs.jurisdiction_ocdid`
  without touching `changesets` at all — which is what the old join could not do, so a run that
  died before ingest fell out of every state-filtered view. The array was never many: migration
  063 added it for `unrecognized_role`, which keyed on the role name and legitimately spanned
  changesets; that type is retired, and every surviving type keys on its own subject, so every
  row held exactly one id. `issue_key` and its `(issue_type, issue_key)` uniqueness went with
  it — a recurring problem files a fresh row per run and is dismissed again, which is what it
  already did, since each run mints its own changeset. Uniqueness is kept only on the run side,
  `(pipeline_run_id, issue_type)`, so a retried activity refreshes rather than duplicates;
  **`changeset_issues` deliberately has none**, because a run reporting the same fault twice is
  one fault but a person reporting two things about one roster is two reports — the index on
  both sides collapsed five user reports into three on the first backfill. `merge_failed` was
  dropped rather than migrated: nothing had been able to raise one since 2026-09-04, when
  rosters moved to committing straight to `main`.

- **`people_edit` became `roster_edit`, migration 229.** The kind carries post assignments,
  labels, term dates and merges as well as person fields, so it is named for the roster, like
  the route (`roster-edits`) and modules (`core/`/`services/roster_edits.py`) that write it; it
  pairs with `jurisdiction_edit`, which edits the jurisdiction itself. 229 rewrites the rows, the
  `kind` CHECK and 223's partial index. A wire change: kinds reach API responses.

- **One membership row per period held, migrations 225-228 (step 15).** Holding a post twice
  is two rows; history is every row, open is `closed_at IS NULL`. 225 renames `first_seen_at`
  to `opened_at`, pairing it with `closed_at` and the "open membership" the code already says.
  Both are ours, and cannot be merged with `start_date` / `end_date`, which a page states and
  which is often a future term end for someone sitting now. 227 keys a row by `(id, opened_at)`:
  `id` stays `uuid5(person, post)` because claims are filed against the pair, so an override
  applies to every period of it. The writer rebuilds every row from facts, one fold per publish,
  so rows before deploy B's closed ones are replaced by history recomputed from facts.
  228 dropped `last_seen_at` (the latest record confirming a row) and `created_at` (reset on
  every rebuild): neither bounds a period, and nothing read them. 226 dropped `membership_roles`: nothing read it but the projection diff checking it against
  itself, and the extra roles a label names are parsed from the verbatim label (step 10a).

- **`source_record_identities` folded into `source_records.person_id`, migration 224.** It was
  kept apart so re-linking could rewrite it without touching evidence, but nothing ever rewrote
  it, and a re-link is now a `source_record` / `person_id` claim the fold applies. The up
  migration refuses if any record has no identity rather than dropping it.

- **A person's `exists` claim is gone, migration 221.** `field_path = 'exists'` on an
  `entity_type = 'person'` row meant "not a member of anything in this jurisdiction", written by
  `PUT /api/v1/people/{id}/not-a-member`. Nothing read it once the fold replaced
  `memberships.close_for_people_rejected_here`: the fold names the fields it reads and `exists`
  was not among them, so the button succeeded and changed nothing. Migration 217 had already
  converted the claims that meant something — §1 into `posts` claims, §3 into withdrawals of the
  source records behind them — so 221 deletes the residue and the endpoint went with it.
  Removal of a person from a post is `memberships.reject`, per post, and always was.

- **`post_id` became a list-valued claim field in migration 159.** A reviewer picks one post, so a scalar claim looks right — but its uniqueness is per `(person, field_path)`, and a person holds one open membership per _organization_. With a second body in a jurisdiction, picking their school-board post would overwrite their council post on the same key, silently. A post names its own organization, so a list is self-scoping and one-per-organization stays enforced by `memberships_one_open_per_organization`. **The array of list fields is written in three places** — `core/people_edits.LIST_FIELDS`, these two partial indexes, and the `ON CONFLICT` predicates in `database/claims.py` (now derived from the first). They must agree exactly: postgres matches a conflict predicate against an index's, and a mismatch fails with "no unique or exclusion constraint matching the ON CONFLICT specification".

- **Actors: the system got a user in migration 160.** `change_logs.user_id`,
  `changesets.created_by_user_id` and `changesets.resolved_by_user_id` all used NULL to mean
  "no person did this" — so a supersede sweep or an auto-publish was indistinguishable from an
  unattributed write, and every reader had to know the convention. `claims.claimed_by` had
  already refused nulls for the same reason. A fixed row
  (`00000000-0000-4000-8000-000000000001`, username **CivicPatch**) is now that actor;
  `database.users.SYSTEM_USER_ID` names it, and the write paths coalesce onto it.
  **Nothing can log in as it**: `upsert_user` is the auth path's only writer of `users` and
  always passes provider `supabase` (a hardcoded property), so provider `system` is unreachable
  there; the email uses `.invalid`, and the role is `default` — least privilege.
  **The columns stay nullable on purpose.** Attributing system actions and forbidding nulls are
  two changes: a `SET NOT NULL` in 160 failed 52 existing writers at once. Once no path
  produces a null, the constraint can land on its own. `resolved_by_user_id` keeps its null
  permanently — there it means _not resolved yet_, which is now its only meaning.
- **`changesets.organization_id` arrived in migration 158 and was dropped by 207.** A review is no longer about one body: the derivation files each person under the body that sighted them, and publishing closes only in the bodies the changeset read (`source_records.organization_id`). What 158 was for: A review is one organization at a time, and `posts_identity_uq` is `(organization_id, role_id, division_ocdid)` — the organization is the scope a post's identity sits inside. Until 158 that scope was implied: `posts.create_all` and `publications._bind_memberships` each resolved it with `organizations.find_or_create(jurisdiction)`, which is right only while a jurisdiction has exactly one body. Deliberately not on `DerivedPost`: a scrape reads a page and has no evidence for "this is the school board rather than the council" — which body is being scraped is a targeting decision, like `jurisdiction_ocdid` itself. Nullable, backfilled from each jurisdiction's single existing organization; the 16 rows left null are scrapes against jurisdictions that have never published, and `organizations.find_or_create_for_changeset` fills them in as they do.
- **`organizations` stopped being populated lazily in migration 195.** It backfilled a default `'Government'` organization for every jurisdiction that lacked one — 6,086 rows, taking the table from 3,438 to 9,524 — and `services/sources/open_data.py` now creates one the moment a jurisdiction is synced in (active or not), so the invariant "every jurisdiction has a default organization" holds unconditionally going forward rather than only for jurisdictions that happen to have published. Motivated by source-page caching needing to key off `organization_id` (jurisdictions are moving to multiple bodies), which has nowhere to attach for a jurisdiction that has never published. `database.organizations.find_or_create(jurisdiction)` — the lazy path this replaces for the default-name case — is now `get_default`, which looks up and raises rather than creates; `find_or_create` itself stays, for the still-unbuilt case of a named, non-default body.
- **`open_data_url` became `change_url` in migration 157.** The column always held a commit url _or_ a PR url, so the old name said which repo the thing was in rather than what it is; both are "the change". It stutters as `changesets.change_url`, accepted deliberately — the entity is a changeset and so is what the url points at, so there is no second noun to learn.
- **`request_type` became `kind` in migration 153**, and started saying _which producer made this changeset_ rather than which domain object it was about. Every row used to read `people`, leaving three producers told apart by a conjunction of `status IS NULL` and `batch_id IS NOT NULL` — neither of which is about provenance. Two CHECKs now hold what nothing enforced: the four-value vocabulary, and `(kind = 'scrape') = (status IS NOT NULL)`, which makes the nullable pipeline columns a _consequence_ of the kind instead of the only way to guess it. **The default was dropped deliberately** — a writer that does not say which producer it is should fail, not quietly become a scrape. `changeset_batches.kind` lost its `state_` prefix in the same migration so both columns share one vocabulary, which is what lets the backfill read the batch's own answer rather than infer from `batch_id IS NOT NULL` — a rule that holds only while state scrapes create no batch rows. `jurisdiction_edit` is a kind here only until those edits move to their own table; see the ▶ Next entry in `plans/TODO.md`.
- `people` has no FK to `changesets` — it is written by the publish transaction, not by a merge
- `state_configs` was **dropped in migration 150**, along with `sync_log` (superseded by `synced_files` and untouched since migration 003) and `logs` (0 rows, no reader; application logs go to Grafana). 103 had dropped `state_configs.min_scraped_at` when freshness became a computed rolling window and kept the shell as the home for the next per-state setting; two months on it held none, had no reader, and `jurisdictions.state` already answered which states exist. Bringing it back is one statement if a per-state setting ever arrives.
- `publish_timestamp_backup_117` was **dropped in migration 151**, on the judgement that 117 is permanent. It was never in this diagram — it was 117's snapshot of the `published_at` / `dismissed_at` / `resolved_by_user_id` values it re-stamped, kept because they cannot be recomputed (115 stored `pr.updated_at` as it stood then, and pr_sync rewrote that column on every reconciliation). **151 is deliberately irreversible**: its down is a no-op rather than an empty recreation, because 117's down is an `UPDATE … FROM` that against an empty table would update zero rows and report success — silently leaving the re-stamped values in place while appearing to restore them. Note 117's up could not be replayed anyway: it reads `pull_requests`, dropped in 141.
- `roles` replaced `role_terms` / `role_aliases` in migration 106, and migration 109 **flattened it**: the `scope` column (NULL=global / state ocdid / place ocdid) is gone, along with per-scope resolution, alias unioning, and the `roles_global_complete` check. It carried 24 global rows and 1 scoped test row while costing the promotion trap — promoting a role was DELETE + INSERT, minting a new uuid and breaking any FK pointing at it. One flat list, `unique (lower(label))`. #2470 and #2471 ask for _more_ hierarchy and are inverted by this; see `plans/archive/2026-08-12-plan-flat-roles.md`.
- **`roles.id` is a slug, not a uuid** — `council-member`, derived from `label` at creation. Migration 109 swapped the uuid for it. Read that carefully: `id` is a uuid in every other domain table, and this schema's other text-PK tables name the column for its content (`geoid`, `path`, `type`), so `roles.id` matches neither convention. It is named `id` so Phase 2's FK reads `posts.role_id` rather than `posts.role_slug`.
- The consequence of that choice: unlike a uuid, this id is _derived_, so it can be **wrong**. Mint "Concil Member", fix the label to "Council Member", and the id stays `concil-member` — a rename moves `label` and deliberately leaves `id`, which is what keeps published references resolving. Phase 2's `posts.role_id` should use `ON UPDATE CASCADE` so correcting a mis-derived id stays one statement.
- **Slugging is lossy, so the PK is a stricter constraint than `unique (lower(label))`.** Same lowercase label ⟹ same slug, but not the reverse: `Council/Member` and `Council Member` are two distinct labels that reduce to one id. The label index therefore catches nothing the PK doesn't — it is kept as documentation of intent, not for coverage. `shared.utils.layered_config` refuses a config file listing one id twice; the PK is the backstop.
- `roles_id_not_empty` exists because `NOT NULL` does not cover `''`: a label of pure punctuation slugs to the empty string, which would otherwise insert silently as published identity. The check covers every writer.
- **A label names exactly one role; an alias may name several (242).** No index can stop one role claiming another's _label_ as an alias (`roles_label_lower_uq` spans `roles` only), so `shared.utils.layered_config` enforces it on the config files, which are the only source of role writes. A shared alias ("member": Council Member and Select Board Member) is allowed on purpose: parsing a record moves its organization's roles to the front, and otherwise `get_role_alias_map` gives it to the highest-priority role. A role restating _its own_ label as an alias is allowed: it resolves to itself, and seeded rows do it (`Select Board Member`, `Deputy Mayor Pro Tempore`).
- `roles.status`: `active` matches; `inactive` is not matched at all, and is what the config sync sets for a role its file no longer lists, so the row and any seat history survive. Migration 244 dropped `candidate`, which nothing set: a role is listed in a file or it is not. **`shared.utils.config_utils.get_role_configs` filters to `active` and is the only reader.** Migration 238 dropped `excluded` (a known non-role to drop): its roles became active, ranked last. The `exclude_role` / `include_role` activity types stay, because existing `activity` rows FK to them.
- `role_aliases` was a `roles.aliases text[]` between migrations 106 and 110. The array could not express either thing the table exists for: a per-alias approval state (an alias must not match until approved), and uniqueness _across_ roles. Migration 242 gave up the second half on purpose: an alias may now repeat across roles, and the matcher's answer is decided by the record's organization, then priority, not left arbitrary. The index is `role_aliases_role_id_label_lower_uq`, unique per role.
- `role_aliases.status` defaults to `candidate`, but every alias the config sync writes is `active`: a config file lists only approved aliases. The default is aimed at a future auto-mint path, which is the case approval was designed for. `get_roles` returns only `active` aliases, so the wire shape stays `aliases: ["…"]` and the pipeline cannot accidentally match an unapproved one.
- `roles.priority` stays nullable on purpose: `ORDER BY priority NULLS LAST` treats NULL as a real state (unranked, sorts to the end), which `NOT NULL DEFAULT 0` would collapse into "ranked first". **The config sync is its only writer**: a role's priority comes from its place in its config file.
- `synced_files` is keyed by repo path (e.g. `data_source/tx/local/jurisdictions.yml`) — no FK; it holds the last-synced git blob SHA per file the open-data sync tree-diffs. **`data_source/**`only.** Migration 150 deleted 3,430`data/**`(people) cursors and`get_current_tree`/`get_stored_tree`stopped computing them: people files are rendered *from* the database and overwritten on every publish, so a cursor over them describes a direction that no longer exists — and got staler with every write. The sync is one-way per path:`data_source/**`flows open-data → DB,`data/\*\*` flows DB → open-data.
- **`jurisdictions.scraped_at` was dropped by migration 181.** This entry used to claim it was "**not** bumped by manual people edits (so hand-corrected jurisdictions don't read as freshly scraped)" — which was the *intent*, never the behaviour: `_record_publish` stamped it on every publish with no filter, and 10 published `people_edit` changesets had done exactly that. Freshness derives now, from `max(changesets.updated_at)` over published changesets of a collection kind — `LAST_COLLECTED_JOIN` in `database/changeset_predicates.py`, indexed by 180. The rule was already written down in two other places that the live path ignored: the zero-caller `stamp_scraped_at`, and `advances_last_seen`, which guards `memberships.last_seen_at` a few lines above where the stamp used to be
- `users.provider` + `users.provider_user_id` form a unique constraint; `id` is the actual primary key
- `users.role` is a single trust level per user (one of `default`, `contributors`, `maintainers`, `admins`); permissions cascade downward (admin implies maintainer implies contributor implies default). The `user_roles` join table was dropped in migration 087.
- `api_keys`, `api_usage_limits` use `user_id` (UUID FK to `users.id`); the deprecated composite `(provider, provider_user_id)` shape was migrated out in migration 086.
