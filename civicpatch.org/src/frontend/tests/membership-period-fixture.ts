import type { MembershipPeriod } from "../schemas/membership-period.js";

export const period = (over: Partial<MembershipPeriod> = {}): MembershipPeriod => ({
  id: "m-1",
  person_id: "p-1",
  person_name: "Colm Willis",
  post_id: "post-1",
  post_label: "commissioner",
  organization_id: "o-1",
  organization_name: "Board of County Commissioners",
  jurisdiction_ocdid: "ocd-jurisdiction/country:us/state:or/county:marion/government",
  role_label: "Commissioner",
  label: null,
  start_date: null,
  end_date: null,
  opened_on: "2023-02-14",
  closed_on: null,
  source_labels: [],
  source_urls: [],
  ...over,
});
