import { describe, expect, it } from "vitest";
import { ACTIONS } from "./AdminPage";
import { statusMessage } from "./MerchantPage";

describe("merchant approval states", () => {
  it("only an approved merchant gets no warning", () => {
    expect(statusMessage("APPROVED")).toBeNull();
    for (const s of ["PENDING_VERIFICATION", "REJECTED", "SUSPENDED"] as const) {
      expect(statusMessage(s)).toBeTruthy();
    }
  });

  it("offers the admin only transitions the backend allows", () => {
    expect(ACTIONS.PENDING_VERIFICATION).toEqual(["approve", "reject"]);
    expect(ACTIONS.APPROVED).toEqual(["suspend"]);
    expect(ACTIONS.SUSPENDED).toEqual(["reactivate"]);
    expect(ACTIONS.REJECTED).toEqual([]);
  });
});
