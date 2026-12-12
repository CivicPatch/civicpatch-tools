import { describe, it, expect } from "vitest";
import { popupAnchors } from "../components/popup/popup-model.js";

describe("popupAnchors", () => {
  it("anchors the popup to its own trigger by the shared id", () => {
    expect(popupAnchors("popup-3")).toEqual({
      trigger: "anchor-name: --popup-3",
      popup: "position-anchor: --popup-3",
    });
  });
});
