import { afterEach, describe, expect, it, vi } from "vitest";
import { formatAttr, formatExpiry, shorten, verifyLink } from "./format";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("links", () => {
  it("builds verify links from the current origin", () => {
    vi.stubGlobal("window", { location: { origin: "https://proofpass.example" } });
    expect(verifyLink("1234")).toBe("https://proofpass.example/verify/1234");
  });
});

describe("formatAttr", () => {
  it("renders booleans as Yes / No", () => {
    expect(formatAttr({ name: "member", label: "Member", type: "boolean" }, true)).toBe("Yes");
    expect(formatAttr({ name: "member", label: "Member", type: "boolean" }, false)).toBe("No");
  });

  it("renders numbers and text as-is", () => {
    expect(formatAttr({ name: "n", label: "N", type: "number" }, 42)).toBe("42");
    expect(formatAttr({ name: "s", label: "S", type: "string" }, "Alice")).toBe("Alice");
  });

  it("renders missing values as a dash", () => {
    expect(formatAttr({ name: "n", label: "N", type: "number" }, undefined)).toBe("-");
  });

  it("formats dates without shifting the calendar day", () => {
    const text = formatAttr({ name: "d", label: "D", type: "date" }, "1999-12-31");
    expect(text).toContain("1999");
    expect(text).toContain("31");
  });
});

describe("formatExpiry", () => {
  it("handles credentials that never expire", () => {
    expect(formatExpiry(null)).toBe("Never expires");
  });

  it("distinguishes future and past expiry", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-06-15T12:00:00Z"));
    const past = Date.parse("2026-01-01T00:00:00Z") / 1000;
    const future = Date.parse("2027-01-01T00:00:00Z") / 1000;
    expect(formatExpiry(past)).toMatch(/^Expired /);
    expect(formatExpiry(future)).toMatch(/^Valid until /);
  });
});

describe("shorten", () => {
  it("leaves short values alone", () => {
    expect(shorten("abc")).toBe("abc");
  });

  it("keeps the head and tail of long values", () => {
    expect(shorten("0123456789abcdefghijklmnop")).toBe("01234567…klmnop");
  });
});
