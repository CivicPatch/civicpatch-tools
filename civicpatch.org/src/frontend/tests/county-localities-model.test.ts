import { describe, it, expect } from "vitest";
import { isCountyOcdid, localitiesInCounty } from "../pages/jurisdictions-page/county-localities-model.js";

const COUNTY = "ocd-jurisdiction/country:us/state:or/county:marion/government";
const locality = (name: string, counties: string[]) => ({
  jurisdiction_ocdid: `ocd-jurisdiction/country:us/state:or/place:${name}/government`,
  name,
  status: "gap",
  counties: counties.map((jurisdiction_ocdid) => ({ jurisdiction_ocdid, name: "x" })),
});

describe("isCountyOcdid", () => {
  it("is true for a county's own record", () => {
    expect(isCountyOcdid(COUNTY)).toBe(true);
  });

  it("is false for a place, including one named under its county", () => {
    expect(isCountyOcdid("ocd-jurisdiction/country:us/state:or/place:salem/government")).toBe(false);
    expect(isCountyOcdid("ocd-jurisdiction/country:us/state:mi/county:macomb/place:macomb/government")).toBe(false);
  });
});

describe("localitiesInCounty", () => {
  it("keeps the localities in the county, by name, including ones across a county line", () => {
    const rows = [locality("Salem", [COUNTY]), locality("Aurora", [COUNTY, "other"]), locality("Bend", ["other"])];
    expect(localitiesInCounty(rows, COUNTY).map((row) => row.name)).toEqual(["Aurora", "Salem"]);
  });

  it("is empty when none sit in it", () => {
    expect(localitiesInCounty([locality("Bend", ["other"])], COUNTY)).toEqual([]);
  });
});
