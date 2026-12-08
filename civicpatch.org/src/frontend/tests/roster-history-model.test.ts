import { describe, it, expect } from "vitest";
import {
  changesSince,
  countsText,
  emptyPosts,
  firstCheck,
  FIRST_CHECK_SUMMARY,
  isListedOn,
  rosterMarks,
  TODAY_SUMMARY,
  totalCounts,
} from "../pages/jurisdictions-page/roster-history-model.js";
import { period } from "./membership-period-fixture.js";

const TODAY = "2026-12-07";

// A sheriff handover on 7 jan 2025, a commissioner listed after 2 dec 2024 who has since gone,
// and a clerk listed since the first check.
const sheriffOut = period({ id: "a", person_name: "Joe Kast", post_id: "sheriff", post_label: "sheriff", organization_name: "County Officers", closed_on: "2025-01-07" });
const sheriffIn = period({ id: "b", person_name: "Nick Hunter", post_id: "sheriff", post_label: "sheriff", organization_name: "County Officers", opened_on: "2025-01-07" });
const brief = period({ id: "c", person_name: "Sam Brentano", post_id: "commissioner-5", opened_on: "2025-03-01", closed_on: "2025-06-01" });
const clerk = period({ id: "d", person_name: "Bill Burgess", post_id: "clerk", post_label: "county clerk", organization_name: "County Officers" });
const HISTORY = [sheriffOut, sheriffIn, brief, clerk];
const addedToday = period({ id: "e", person_name: "Ana Ruiz", post_id: "commissioner-6", opened_on: TODAY });

describe("isListedOn", () => {
  it("lists someone from the day they were found until the day they were gone", () => {
    expect(isListedOn(sheriffOut, "2025-01-06")).toBe(true);
    expect(isListedOn(sheriffOut, "2025-01-07")).toBe(false);
    expect(isListedOn(sheriffIn, "2025-01-07")).toBe(true);
    expect(isListedOn(sheriffIn, "2025-01-06")).toBe(false);
  });
});

describe("firstCheck", () => {
  it("is the earliest day anyone was found", () => {
    expect(firstCheck(HISTORY)).toBe("2023-02-14");
  });

  it("is null with no history", () => {
    expect(firstCheck([])).toBeNull();
  });
});

describe("countsText", () => {
  it("leaves out a count of nothing", () => {
    expect(countsText({ added: 3, left: 2 })).toBe("3 added, 2 no longer listed");
    expect(countsText({ added: 1, left: 0 })).toBe("1 added");
    expect(countsText({ added: 0, left: 0 })).toBe("");
  });
});

describe("rosterMarks", () => {
  it("runs today, each change newest first, then the first check", () => {
    expect(rosterMarks(HISTORY, TODAY)).toEqual([
      { day: TODAY, summary: TODAY_SUMMARY },
      { day: "2025-06-01", summary: "1 no longer listed" },
      { day: "2025-03-01", summary: "1 added" },
      { day: "2025-01-07", summary: "1 added, 1 no longer listed" },
      { day: "2023-02-14", summary: FIRST_CHECK_SUMMARY },
    ]);
  });

  it("counts a change made today on today's mark, listed once", () => {
    const marks = rosterMarks([...HISTORY, addedToday], TODAY);
    const todays = marks.filter((mark) => mark.day === TODAY);
    expect(todays).toEqual([{ day: TODAY, summary: `${TODAY_SUMMARY}, 1 added` }]);
  });
});

describe("changesSince", () => {
  it("groups each day's changes by organization, newest day first", () => {
    const days = changesSince(HISTORY, "2024-12-02", TODAY);

    expect(days.map((day) => day.day)).toEqual(["2025-06-01", "2025-03-01", "2025-01-07"]);
    const [handover] = days[2].organizations;
    expect(handover.organization_name).toBe("County Officers");
    expect(handover.left.map((entry) => entry.person_name)).toEqual(["Joe Kast"]);
    expect(handover.added.map((entry) => entry.person_name)).toEqual(["Nick Hunter"]);
  });

  it("shows a membership that started and ended after the date as both added and gone", () => {
    const days = changesSince(HISTORY, "2024-12-02", TODAY);
    const names = days.flatMap((day) =>
      day.organizations.flatMap((entry) => [...entry.added, ...entry.left].map((item) => item.person_name)),
    );

    expect(names.filter((name) => name === "Sam Brentano")).toHaveLength(2);
  });

  it("agrees with the sidebar's change days, today's included", () => {
    const since = "2024-12-02";
    const history = [...HISTORY, addedToday];
    const sidebarDays = rosterMarks(history, TODAY)
      .filter((mark) => mark.day > since && mark.summary !== TODAY_SUMMARY)
      .map((mark) => mark.day);

    expect(changesSince(history, since, TODAY).map((day) => day.day)).toEqual(sidebarDays);
    expect(sidebarDays[0]).toBe(TODAY);
  });

  it("is empty when nothing changed after the date", () => {
    expect(changesSince(HISTORY, "2025-06-01", TODAY)).toEqual([]);
  });
});

describe("totalCounts", () => {
  it("adds up every day's changes", () => {
    expect(totalCounts(changesSince(HISTORY, "2024-12-02", TODAY))).toEqual({ added: 2, left: 2 });
  });
});

describe("emptyPosts", () => {
  it("names who is listed next in a post nobody held that day", () => {
    const empty = emptyPosts(HISTORY, "2024-12-02");
    expect(empty.map((post) => [post.post_id, post.next?.person_name])).toEqual([["commissioner-5", "Sam Brentano"]]);
  });

  it("has no next holder when nobody was listed later", () => {
    const empty = emptyPosts(HISTORY, "2025-07-01");
    expect(empty.map((post) => [post.post_id, post.next])).toEqual([["commissioner-5", null]]);
  });
});
