import { component } from "haunted";
import { html, nothing } from "lit-html";
import { fetchJurisdictionsByOcdids, fetchMembershipHistory, fetchPersonMemberships } from "../../api.js";
import { useAsyncData } from "../../hooks/use-async-data.js";
import { utcDay } from "../../utils/day-format.js";
import { firstCheck } from "../jurisdictions-page/roster-history-model.js";
import { renderPersonPage, type PersonPageData } from "./person-sections.js";

interface PersonPageProps {
  person_id: string;
}

// The jurisdiction's own first check, not the person's: "(first check)" marks where records start.
async function loadPersonPage(personId: string): Promise<PersonPageData> {
  const body = await fetchPersonMemberships(personId);
  const { person, memberships } = body.data;
  const [jurisdictions, history] = await Promise.all([
    fetchJurisdictionsByOcdids([person.jurisdiction_ocdid]),
    fetchMembershipHistory(person.jurisdiction_ocdid),
  ]);
  return {
    person,
    memberships,
    jurisdiction_name: jurisdictions.data[0].name,
    first_check: firstCheck(history.data.memberships),
  };
}

function PersonPage({ person_id }: PersonPageProps) {
  const { data, error } = useAsyncData(() => loadPersonPage(person_id), [person_id]);
  if (error) return html`<p class="person-page__muted">could not load this person.</p>`;
  if (data === null) return nothing;
  return html`<div class="page-content">${renderPersonPage(data, utcDay(new Date()))}</div>`;
}

customElements.define(
  "civ-person-page",
  component(PersonPage as any, { useShadowDOM: false, observedAttributes: ["person_id"] }),
);
