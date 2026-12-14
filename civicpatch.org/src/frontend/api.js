import { parseSaveError } from "./api-errors.js";
import { getCsrfCookie } from "./api-csrf.js";

export const fetchPullRequests = async (jurisdictionOcdid) => {
  const params = new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid });
  const res = await fetch(`/api/v1/reviews/with-data?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

// cellQuery narrows run issues to cells by outcome, running or name; see outcomes-model's cellQuery.
export const fetchIssueCounts = async (stateCode, kind, pipelineKind = null, cellQuery = null) => {
  const params = new URLSearchParams(cellQuery ?? undefined);
  if (stateCode) params.set("state_code", stateCode);
  if (kind) params.set("kind", kind);
  if (pipelineKind) params.set("pipeline_kind", pipelineKind);
  const query = params.toString() ? `?${params}` : "";
  const res = await fetch(
    `/api/v1/pipeline_runs/issues/counts${query}`,
    { credentials: "include" },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

// `kinds` repeats in the query, one per kind; none sent means every kind.
export const fetchActivities = async ({ who, kinds = [], page = 1, perPage = 20 }) => {
  const params = new URLSearchParams({ who, page, per_page: perPage });
  kinds.forEach((kind) => params.append("kinds", kind));
  const res = await fetch(`/api/v1/activities?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchActivityCounts = async ({ who, kinds = [] }) => {
  const params = new URLSearchParams({ who });
  kinds.forEach((kind) => params.append("kinds", kind));
  const res = await fetch(`/api/v1/activities/counts?${params}`, { credentials: "include" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdictionIssueCounts = async ({ jurisdictionOcdid, kind }) => {
  const params = new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid, kind });
  const res = await fetch(`/api/v1/pipeline_runs/issues/counts?${params}`, { credentials: "include" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdictionIssues = async ({ jurisdictionOcdid, kind, pipelineKind, archived, sort, perPage }) => {
  const params = new URLSearchParams({
    jurisdiction_ocdid: jurisdictionOcdid,
    kind,
    sort,
    page: 1,
    per_page: perPage,
  });
  if (pipelineKind) params.set("pipeline_kind", pipelineKind);
  if (archived) params.set("show_archived", "true");
  const res = await fetch(`/api/v1/pipeline_runs/issues?${params}`, { credentials: "include" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJobIssues = async (
  tags,
  page,
  perPage,
  sort,
  stateCode,
  showArchived = false,
  kind,
  pipelineKind = null,
  cellQuery = null,
) => {
  const params = new URLSearchParams(cellQuery ?? undefined);
  params.set("page", page);
  params.set("per_page", perPage);
  params.set("sort", sort);
  if (tags && tags.length) params.set("tags", tags.join(","));
  if (stateCode) params.set("state_code", stateCode);
  if (showArchived) params.set("show_archived", "true");
  if (kind) params.set("kind", kind);
  if (pipelineKind) params.set("pipeline_kind", pipelineKind);
  const res = await fetch(`/api/v1/pipeline_runs/issues?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchIssueDetails = async (issueId) => {
  const res = await fetch(
    `/api/v1/pipeline_runs/issues/${issueId}/details`,
    {
      credentials: "include",
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const flagIssue = async (issueId, is_flagged) => {
  const res = await fetch(
    `/api/v1/pipeline_runs/issues/${issueId}/flag`,
    {
      credentials: "include",
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": getCsrfCookie(),
      },
      body: JSON.stringify({ is_flagged }),
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const dismissIssue = async (issueId) => {
  const res = await fetch(
    `/api/v1/pipeline_runs/issues/${issueId}/dismiss`,
    {
      credentials: "include",
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": getCsrfCookie(),
      },
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const dismissIssues = async (issueIds) => {
  const res = await fetch(`/api/v1/pipeline_runs/issues/dismiss`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ issue_ids: issueIds }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchPullRequestsWithData = async (stateCode, page = 1, perPage = 10) => {
  const params = new URLSearchParams();
  if (stateCode) params.set("state_code", stateCode);
  params.set("page", page);
  params.set("per_page", perPage);
  const res = await fetch(`/api/v1/reviews/with-data?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

const postChangesetSelection = async (url, changesetIds) => {
  const res = await fetch(url, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ changeset_ids: changesetIds }),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail || body.error || `HTTP ${res.status}`);
  return body;
};

export const publishReviewSelection = (changesetIds) =>
  postChangesetSelection(`/api/v1/reviews/publish`, changesetIds);

export const dismissReviewSelection = (changesetIds) =>
  postChangesetSelection(`/api/v1/reviews/dismiss`, changesetIds);

export const fetchReviewCards = async (changesetIds) => {
  const params = new URLSearchParams();
  for (const changesetId of changesetIds) params.append("changeset_ids", changesetId);
  const res = await fetch(`/api/v1/reviews/cards?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const publishReview = async (
  changeset_id,
  jurisdiction_ocdid,
  people,
) => {
  const res = await fetch(`/api/v1/reviews/${changeset_id}/publish`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({
      changeset_id,
      jurisdiction_ocdid,
      ...(people ? { data: people } : {}),
    }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const err = new Error(parseSaveError(body, res.status));
    err.status = res.status;
    throw err;
  }
  return res.json();
};

export const saveReviewData = async (
  changeset_id,
  jurisdiction_ocdid,
  people,
) => {
  const res = await fetch(`/api/v1/reviews/${changeset_id}/save`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ changeset_id, jurisdiction_ocdid, data: people }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const err = new Error(parseSaveError(body, res.status));
    err.status = res.status;
    throw err;
  }
  return res.json();
};

export const batchResolvePeople = async (jurisdictionOcdid, people) => {
  const res = await fetch(`/api/v1/people/batch-resolve`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({
      jurisdiction_ocdid: jurisdictionOcdid,
      people: people.map((p) => ({
        id: p.id,
        name: p.name,
        email: p.emails?.[0] ?? null,
      })),
      with_data: true,
    }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

// No level is every role; a level narrows to it, with one state's additions when a state is named.
// A jurisdiction gets its own level's and state's.
export const fetchRoles = async ({ level = "", state = "", jurisdictionOcdid = "" } = {}) => {
  const params = new URLSearchParams();
  if (jurisdictionOcdid) params.set("jurisdiction_ocdid", jurisdictionOcdid);
  if (level) params.set("level", level);
  if (level && state) params.set("state", state);
  const query = params.toString();
  const res = await fetch(`/api/v1/roles${query ? `?${query}` : ""}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

// Every period anyone was listed in this jurisdiction, open and closed.
export const fetchMembershipHistory = async (jurisdictionOcdid) => {
  const res = await fetch(`/api/v1/memberships/history/${jurisdictionOcdid}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

// One person and every period they were listed.
export const fetchPersonMemberships = async (personId) => {
  const res = await fetch(`/api/v1/people/${personId}/memberships`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchMemberships = async (jurisdictionOcdid, asOf = null) => {
  const query = asOf ? `?as_of=${asOf}` : "";
  const res = await fetch(
    `/api/v1/memberships/${jurisdictionOcdid}${query}`,
    {
      credentials: "include",
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};


// One hand edit to a jurisdiction's roster. With a `changesetId` it is a save inside that
// review and publishes nothing; without one it edits the live roster and publishes on the spot,
// which is maintainer-only. The changeset id comes back either way: undo is rolling it back.
export const editJurisdictionRoster = async (
  jurisdictionOcdid,
  people,
  changesetId = null,
) => {
  const res = await fetch(`/api/v1/jurisdictions/${jurisdictionOcdid}/roster-edits`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    credentials: "include",
    body: JSON.stringify({ people, changeset_id: changesetId }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const createPost = async (organizationId, body) => {
  const res = await fetch(`/api/v1/organizations/${organizationId}/posts`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify(body),
  });
  if (res.status === 409)
    throw new Error("That role and division already has a post.");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchUnmatchedText = async (page = 1, perPage = 20) => {
  const query = new URLSearchParams({ page, per_page: perPage });
  const res = await fetch(`/api/v1/memberships/unmatched?${query}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdictionActivity = async (
  jurisdictionOcdid,
  page = 1,
  perPage = 25,
) => {
  const params = new URLSearchParams({
    jurisdiction_ocdid: jurisdictionOcdid,
    page,
    per_page: perPage,
  });
  const res = await fetch(`/api/v1/jurisdictions/activity?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdictionInFlight = async (jurisdictionOcdid) => {
  const params = new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid });
  const res = await fetch(`/api/v1/jurisdictions/in-flight?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchRosterSourceUrls = async (jurisdictionOcdid) => {
  const res = await fetch(`/api/v1/jurisdictions/${jurisdictionOcdid}/roster-source-urls`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const generatePersonId = async () => {
  const res = await fetch(`/api/v1/people/generate-id`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const data = await res.json();
  return data.data.person_id;
};

export const fetchReview = async (changesetId) => {
  const res = await fetch(`/api/v1/reviews/${changesetId}/review`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchScrapePages = async (changesetId) => {
  const res = await fetch(`/api/v1/reviews/${changesetId}/pages`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchReportedIssues = async (changesetId) => {
  const res = await fetch(`/api/v1/reviews/${changesetId}/issues`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const reportReviewIssue = async (changesetId, description) => {
  const res = await fetch(`/api/v1/reviews/${changesetId}/issues`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ description }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const dismissReview = async (changeset_id) => {
  const res = await fetch(`/api/v1/reviews/${changeset_id}`, {
    credentials: "include",
    method: "DELETE",
    headers: {
      "X-CSRF-Token": getCsrfCookie(),
    },
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchPeopleDirectory = async (
  jurisdictionOcdid,
  page = 1,
  perPage = 20,
) => {
  const params = new URLSearchParams({
    jurisdiction_ocdid: jurisdictionOcdid,
    page,
    per_page: perPage,
  });
  const res = await fetch(`/api/v1/people/directory?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

const JURISDICTION_PULL_REQUEST_FIELDS = ["url", "geoid", "population"];

// Only the fields the caller sent: one left out stays as it is, and null clears it.
const jurisdictionPullRequestBody = (data) => {
  const body = {};
  for (const field of JURISDICTION_PULL_REQUEST_FIELDS) {
    if (!(field in data)) continue;
    const value = data[field];
    if (field === "population") {
      body.population = value === null || value === "" ? null : Number(value);
    } else {
      body[field] = value;
    }
  }
  return body;
};

// FastAPI answers a refusal with `detail`: a sentence, or a list of field errors on a 422.
const errorDetail = (body, status) => {
  if (Array.isArray(body.detail)) return body.detail.map((error) => error.msg).join("; ");
  return body.detail || `HTTP ${status}`;
};

// Every change to a jurisdiction's entry is a pull request a person merges; the response names it.
export const openJurisdictionPullRequest = async (jurisdictionOcdid, data) => {
  const res = await fetch(`/api/v1/jurisdictions/${jurisdictionOcdid}/pull_requests`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify(jurisdictionPullRequestBody(data)),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorDetail(body, res.status));
  return body;
};

// Saved at once, no pull request; the response is the details panel's fields as they now are.
export const setGovernmentForm = async (jurisdictionOcdid, governmentForm) => {
  const res = await fetch(`/api/v1/jurisdictions/${jurisdictionOcdid}`, {
    method: "PATCH",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ extras_government_form: governmentForm }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorDetail(body, res.status));
  return body;
};

// A place's laws: a save answers the law as saved, a removal null; maintainers only.
const lawsRequest = async (jurisdictionOcdid, path, method, change) => {
  const res = await fetch(`/api/v1/jurisdictions/${jurisdictionOcdid}/laws${path}`, {
    method,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: change ? JSON.stringify(change) : undefined,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorDetail(body, res.status));
  return body.data;
};

export const saveLaw = (jurisdictionOcdid, law) => lawsRequest(jurisdictionOcdid, "", "PUT", law);
export const removeLaw = (jurisdictionOcdid, lawId) => lawsRequest(jurisdictionOcdid, `/${lawId}`, "DELETE", null);

export const fetchPeopleClaims = async (jurisdictionOcdid) => {
  const params = new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid });
  const res = await fetch(`/api/v1/people/claims?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchPeople = async (jurisdictionOcdid) => {
  const params = new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid });
  const res = await fetch(`/api/v1/people?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdictionsByOcdids = async (ocdids) => {
  const res = await fetch(`/api/v1/jurisdictions/by-ocdids`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ocdids }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchBlogPosts = async (limit = 3) => {
  const params = new URLSearchParams({ limit });
  const res = await fetch(`/api/v1/blog/posts?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchDashboard = async () => {
  const res = await fetch(`/api/v1/data/dashboard`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchMapsCoverage = async () => {
  const res = await fetch(`/api/v1/coverage`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchRecentPublications = async (limit = 10) => {
  const params = new URLSearchParams({ limit });
  const res = await fetch(
    `/api/v1/activities/recent-publications?${params}`,
    {
      credentials: "include",
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchLocalStatus = async (state) => {
  const res = await fetch(`/api/v1/coverage/${state}/local/status`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchStateCoverageSummary = async (state) => {
  const res = await fetch(`/api/v1/coverage/${state}/summary`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchMunicipalityList = async (state, level = "local") => {
  const res = await fetch(
    `/api/v1/coverage/${state}/${level}`,
    { credentials: "include" },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchLeaderboard = async (period) => {
  const params = new URLSearchParams();
  if (period) params.set("period", period);
  const query = params.toString() ? `?${params}` : "";
  const res = await fetch(`/api/v1/leaderboard${query}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const triggerPipelineRun = async (
  jurisdictionOcdid,
  name,
  url,
  sourceUrls,
) => {
  const res = await fetch(`/api/v1/pipeline_runs`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({
      jurisdiction_ocdid: jurisdictionOcdid,
      name,
      url,
      ...(sourceUrls?.length ? { source_urls: sourceUrls } : {}),
    }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `HTTP ${res.status}`);
  }
  return res.json();
};

// `params` is the whole query string: outcomes, running, picks, state and paging (outcomes-model's rowsQuery).
export const fetchPipelineRunsByJurisdiction = async (params) => {
  const res = await fetch(`/api/v1/pipeline_runs/by_jurisdiction?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchPipelineFlow = async (stateCode) => {
  const params = new URLSearchParams();
  if (stateCode) params.set("state_code", stateCode);
  const res = await fetch(`/api/v1/pipeline_runs/flow?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchTemporalWorkflowState = async (changesetId) => {
  const res = await fetch(
    `/api/v1/pipeline_runs/${changesetId}/temporal-workflow-state`,
    {
      credentials: "include",
    },
  );
  if (!res.ok) return null;
  const body = await res.json().catch(() => ({}));
  return body.data ?? null;
};

export const cancelPipelineRun = async (pipelineRunId) => {
  const res = await fetch(
    `/api/v1/pipeline_runs/${pipelineRunId}/cancel`,
    {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": getCsrfCookie() },
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdictionsGeojson = async (lat, lng, zoom) => {
  const params = new URLSearchParams({ lat, long: lng, zoom });
  const res = await fetch(`/api/v1/jurisdictions/geojson?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchReviewStats = async (stateCode) => {
  const params = new URLSearchParams(stateCode ? { state_code: stateCode } : {});
  const res = await fetch(`/api/v1/review-sessions/stats?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchAvailableReviewStates = async () => {
  const res = await fetch(
    `/api/v1/review-sessions/available-states`,
    { credentials: "include" },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchActiveReviewSession = async (stateCode) => {
  const res = await fetch(
    `/api/v1/review-sessions/active?state_code=${encodeURIComponent(stateCode)}`,
    { credentials: "include" },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const createReviewSession = async (stateCode, sessionLength) => {
  const res = await fetch(`/api/v1/review-sessions`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({
      state_code: stateCode,
      session_length: sessionLength,
    }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const navigateToEntry = async (sessionId, entryNumber) => {
  const res = await fetch(
    `/api/v1/review-sessions/${sessionId}/navigate`,
    {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": getCsrfCookie(),
      },
      body: JSON.stringify({ entry_number: entryNumber }),
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const endReviewSession = async (sessionId) => {
  const res = await fetch(
    `/api/v1/review-sessions/${sessionId}/end`,
    {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": getCsrfCookie() },
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchSummary = async (stateCode) => {
  const params = new URLSearchParams();
  if (stateCode) params.set("state_code", stateCode);
  const query = params.toString() ? `?${params}` : "";
  const res = await fetch(`/api/v1/summary${query}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdictionForState = async (stateCode) => {
  const params = new URLSearchParams({ limit: 1, state: stateCode });
  const res = await fetch(`/api/v1/jurisdictions/search?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchAllJurisdictionsForState = async (stateCode) => {
  const params = new URLSearchParams({ state: stateCode });
  const res = await fetch(`/api/v1/jurisdictions/search?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

// One review card, by the changeset it is about. `by-request` in the path is the old name for
// a changeset (migration 152 renamed the table); the route is a contract, so it stays until it
// is deprecated deliberately. Nothing here is a pull request — `pull_requests` went in 141.
export const fetchReviewCard = async (changesetId) => {
  const res = await fetch(
    `/api/v1/reviews/by-request/${changesetId}`,
    {
      credentials: "include",
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchAdminUsers = async () => {
  const res = await fetch(`/api/admin/users`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchAdminUser = async (userId) => {
  const res = await fetch(`/api/admin/users/${userId}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const setUserRole = async (userId, role) => {
  const res = await fetch(`/api/admin/users/${userId}/role`, {
    credentials: "include",
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ role }),
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`HTTP ${res.status}: ${body}`);
  }
  return res.json();
};

export const fetchRollbackCandidates = async (userId) => {
  const res = await fetch(
    `/api/admin/users/${userId}/rollback-candidates`,
    {
      credentials: "include",
    },
  );
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const rollbackUserChangesets = async (userId, changesetIds, comment) => {
  const res = await fetch(`/api/admin/users/${userId}/rollback`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({
      changeset_ids: changesetIds,
      comment,
    }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(parseSaveError(body, res.status));
  }
  return res.json();
};

export const setUsername = async (username) => {
  const res = await fetch(`/api/v1/user/username`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ username }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const err = new Error(parseSaveError(body, res.status));
    err.status = res.status;
    throw err;
  }
  return res.json();
};

let jurisdictionSearchController = null;

/**
 * @param {string} query
 * @param {{ page?: number; limit?: number; state?: string; level?: string }} [opts]
 */
export const searchJurisdictions = async (
  query,
  { page = 1, limit = 10, state, level } = {},
) => {
  jurisdictionSearchController?.abort();
  jurisdictionSearchController = new AbortController();
  const params = new URLSearchParams({ q: query, page, limit });
  if (state) params.set("state", state);
  if (level) params.set("level", level);
  const res = await fetch(`/api/v1/jurisdictions/search?${params}`, {
    credentials: "include",
    signal: jurisdictionSearchController.signal,
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const fetchJurisdiction = async (jurisdictionOcdid) => {
  const params = new URLSearchParams({ jurisdiction_ocdid: jurisdictionOcdid });
  const res = await fetch(`/api/v1/jurisdictions?${params}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

const IMPORTS_URL = `/api/v1/imports`;

async function importsRequest(path, method) {
  const res = await fetch(`${IMPORTS_URL}${path}`, {
    credentials: "include",
    method,
    headers: { "X-CSRF-Token": getCsrfCookie() },
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

export const startImport = async () => importsRequest("", "POST");

export const fetchLatestImport = async () => importsRequest("/latest", "GET");

export const fetchSheetUrl = async () => importsRequest("/sheet", "GET");

export const fetchImportHistory = async (page = 1, perPage = 10) =>
  importsRequest(`/history?page=${page}&per_page=${perPage}`, "GET");

export const fetchImportProgress = async (batchId) =>
  importsRequest(`/${batchId}`, "GET");

export const fetchBatchReview = async (batchId) =>
  importsRequest(`/${batchId}/review`, "GET");

export const publishBatch = async (batchId, changesetIds) => {
  const res = await fetch(`${IMPORTS_URL}/${batchId}/publish`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ changeset_ids: changesetIds }),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
};

export const dismissBatch = async (batchId, changesetIds) => {
  const res = await fetch(`${IMPORTS_URL}/${batchId}/dismiss`, {
    credentials: "include",
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ changeset_ids: changesetIds }),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
};

const API_KEYS_URL = `/api/v1/api_keys`;

async function apiKeysRequest(path, method, payload) {
  const res = await fetch(`${API_KEYS_URL}${path}`, {
    credentials: "include",
    method,
    headers: { "X-CSRF-Token": getCsrfCookie(), "Content-Type": "application/json" },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body;
}

export const fetchApiKeys = async () => apiKeysRequest("", "GET");

export const createApiKey = async ({ label, scope }) =>
  apiKeysRequest("", "POST", { label, scope });

export const revokeApiKey = async (apiKeyId) =>
  apiKeysRequest(`/${apiKeyId}/revoke`, "POST");

const CONNECTED_APPS_URL = `/api/v1/connected-apps`;

async function connectedAppsRequest(path, method) {
  const res = await fetch(`${CONNECTED_APPS_URL}${path}`, {
    credentials: "include",
    method,
    headers: { "X-CSRF-Token": getCsrfCookie() },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body;
}

export const fetchConnectedApps = async () => connectedAppsRequest("", "GET");

export const disconnectApp = async (clientId) =>
  connectedAppsRequest(`/${clientId}`, "DELETE");

const SUMMARIES_URL = `/api/v1/changeset_summaries`;

const summariesRequest = async (path) => {
  const res = await fetch(`${SUMMARIES_URL}${path}`, {
    credentials: "include",
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body.data;
};

export const fetchStateRollup = async (windowDays) =>
  summariesRequest(`/rollup?window_days=${windowDays}`);

const RUN_SUMMARIES_URL = `/api/v1/pipeline_run_summaries`;

const runSummariesRequest = async (path) => {
  const res = await fetch(`${RUN_SUMMARIES_URL}${path}`, {
    credentials: "include",
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body.data;
};

export const fetchRunCalendarMonth = async (month) =>
  runSummariesRequest(`/calendar?month=${month}`);

export const fetchRunDay = async (day, limit, offset) => {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return runSummariesRequest(`/days/${day}?${params}`);
};

export const fetchElections = async () => {
  const res = await fetch(`/api/v1/elections`, {
    credentials: "include",
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body.data;
};

const PIPELINE_SETTINGS_URL = `/api/v1/pipeline_settings`;

const pipelineSettingsRequest = async (path, options = {}) => {
  const res = await fetch(`${PIPELINE_SETTINGS_URL}${path}`, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    ...options,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body.data;
};

export const fetchScheduledRuns = async (month) =>
  pipelineSettingsRequest(`/scheduled_runs?month=${month}`);

const pipelinePath = (state, kind) =>
  `/${encodeURIComponent(state)}/${encodeURIComponent(kind)}`;

export const fetchPipelinePanel = async (state, kind) =>
  pipelineSettingsRequest(pipelinePath(state, kind));

export const fetchGlobalPipelineSettings = async () => pipelineSettingsRequest("/global");

export const saveGlobalCap = async (monthlyCapUsd) =>
  pipelineSettingsRequest("/global", {
    method: "PUT",
    body: JSON.stringify({ monthly_cap_usd: monthlyCapUsd }),
  });

export const saveCadence = async (state, kind, cadenceDays, cadenceAnchor) =>
  pipelineSettingsRequest(`${pipelinePath(state, kind)}/cadence`, {
    method: "PUT",
    body: JSON.stringify({
      cadence_days: cadenceDays,
      cadence_anchor: cadenceAnchor,
    }),
  });

export const saveCaps = async (state, kind, pipelineRunCapUsd, monthlyCapUsd) =>
  pipelineSettingsRequest(`${pipelinePath(state, kind)}/caps`, {
    method: "PUT",
    body: JSON.stringify({
      pipeline_run_cap_usd: pipelineRunCapUsd,
      monthly_cap_usd: monthlyCapUsd,
    }),
  });

export const fetchJurisdictionStates = async () => {
  const res = await fetch(`/api/v1/jurisdictions/states`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()).data;
};

// The scrape's start lives at /pipeline_runs/batch; pipelines 1 and 2 under their kind. Both start
// the same pass.
const PEOPLE_COLLECTOR = "people_collector";
const batchUrl = (kind) =>
  kind === PEOPLE_COLLECTOR
    ? `/api/v1/pipeline_runs/batch`
    : `/api/v1/pipeline_runs/${encodeURIComponent(kind)}/batch`;

export const startStatePass = async (kind, state, numJurisdictions = null) => {
  const res = await fetch(batchUrl(kind), {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCsrfCookie(),
    },
    body: JSON.stringify({ state, num_jurisdictions: numJurisdictions }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body;
};
