/** Sample catalogue for the demonstration shop. Not real products, not real prices. */
export interface Product {
  id: string;
  name: string;
  description: string;
  /** Integer cents, so the discount arithmetic never touches floating point. */
  priceCents: number;
}

export const PRODUCTS: readonly Product[] = [
  {
    id: "notebook",
    name: "Dot-grid notebook",
    description: "A5, 120 pages of acid-free paper. Sample product.",
    priceCents: 1200,
  },
  {
    id: "headphones",
    name: "Study headphones",
    description: "Over-ear, wired, with a soft carry pouch. Sample product.",
    priceCents: 4999,
  },
  {
    id: "lamp",
    name: "Desk lamp",
    description: "Adjustable LED lamp with three brightness levels. Sample product.",
    priceCents: 2900,
  },
  {
    id: "bottle",
    name: "Steel water bottle",
    description: "750 ml, keeps drinks cold for a day. Sample product.",
    priceCents: 1800,
  },
];

/** Price after a whole-number percentage discount, rounded to the nearest cent. */
export function discountedPrice(priceCents: number, percent: number): number {
  const pct = Math.min(100, Math.max(0, Math.trunc(percent)));
  return Math.round((priceCents * (100 - pct)) / 100);
}

export function formatPrice(cents: number): string {
  return `$${(cents / 100).toFixed(2)}`;
}

export interface Totals {
  subtotalCents: number;
  discountCents: number;
  totalCents: number;
}

/** Cart totals; the discount applies only when `eligible` is true. */
export function cartTotals(
  lines: { priceCents: number; quantity: number }[],
  percent: number,
  eligible: boolean,
): Totals {
  const subtotalCents = lines.reduce((sum, l) => sum + l.priceCents * l.quantity, 0);
  const totalCents = eligible
    ? lines.reduce((sum, l) => sum + discountedPrice(l.priceCents, percent) * l.quantity, 0)
    : subtotalCents;
  return { subtotalCents, discountCents: subtotalCents - totalCents, totalCents };
}
