import { describe, it, expect } from "vitest";
import { visitorRoleLabel } from "../pages/jurisdictions-page/visitor-place-model.js";

describe("visitorRoleLabel", () => {
  it("keeps a matched role's own label", () => {
    expect(visitorRoleLabel("mayor", "Mayor", ["Mayor of Salem"])).toBe("Mayor");
  });

  it("reads an unmatched role as the source wrote it", () => {
    expect(visitorRoleLabel(null, "Other", [null, "District Attorney"])).toBe("District Attorney");
  });

  it("falls back to the group label when the source gave none", () => {
    expect(visitorRoleLabel(null, "Other", [null])).toBe("Other");
  });
});
