import { describe, expect, it } from "vitest";
import {
  DECLINE_REASONS,
  formatCountdown,
  resultLabel,
  secondsLeft,
  studentReasonText,
} from "./checks";
import { PRODUCTS, cartTotals, discountedPrice, formatPrice } from "./shop";

describe("student-facing result text", () => {
  it("is generic for unknown or missing reasons", () => {
    expect(studentReasonText(null)).toBe("Eligibility could not be confirmed.");
    expect(studentReasonText("<script>")).toBe("Eligibility could not be confirmed.");
  });

  it("has text for every reason a wallet may report", () => {
    for (const code of DECLINE_REASONS) {
      expect(studentReasonText(code)).not.toBe("Eligibility could not be confirmed.");
    }
  });

  it("labels outcomes", () => {
    expect(resultLabel("ELIGIBLE")).toBe("Eligible");
    expect(resultLabel("NOT_ELIGIBLE")).toBe("Not eligible");
    expect(resultLabel(null)).toBe("Pending");
  });
});

describe("countdown", () => {
  const now = Date.UTC(2026, 0, 1, 12, 0, 0);
  it("counts down and never goes negative", () => {
    expect(secondsLeft(new Date(now + 90_500).toISOString(), now)).toBe(90);
    expect(secondsLeft(new Date(now - 5_000).toISOString(), now)).toBe(0);
  });
  it("formats minutes and seconds", () => {
    expect(formatCountdown(90)).toBe("1:30");
    expect(formatCountdown(5)).toBe("0:05");
    expect(formatCountdown(0)).toBe("0:00");
  });
});

describe("demo shop pricing", () => {
  it("applies a whole-number discount in cents", () => {
    expect(discountedPrice(1000, 10)).toBe(900);
    expect(discountedPrice(4999, 10)).toBe(4499);
    expect(discountedPrice(1000, 0)).toBe(1000);
  });
  it("clamps nonsense percentages", () => {
    expect(discountedPrice(1000, -5)).toBe(1000);
    expect(discountedPrice(1000, 400)).toBe(0);
  });
  it("only discounts the cart when eligible", () => {
    const lines = [
      { priceCents: 1200, quantity: 2 },
      { priceCents: 2900, quantity: 1 },
    ];
    expect(cartTotals(lines, 10, false)).toEqual({
      subtotalCents: 5300,
      discountCents: 0,
      totalCents: 5300,
    });
    const eligible = cartTotals(lines, 10, true);
    expect(eligible.subtotalCents).toBe(5300);
    expect(eligible.totalCents).toBe(1080 * 2 + 2610);
    expect(eligible.discountCents).toBe(5300 - eligible.totalCents);
  });
  it("formats prices and has a usable catalogue", () => {
    expect(formatPrice(1250)).toBe("$12.50");
    expect(PRODUCTS.length).toBeGreaterThan(2);
    expect(new Set(PRODUCTS.map((p) => p.id)).size).toBe(PRODUCTS.length);
    expect(PRODUCTS.every((p) => Number.isInteger(p.priceCents) && p.priceCents > 0)).toBe(true);
  });
});
