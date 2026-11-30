import { expect, test } from "@playwright/test";

test("landing page explains the ProofPass flow and exposes sign-in", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /prove it/i })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  await expect(page.getByText("Zero-knowledge credentials")).toBeVisible();
});

test("login page is reachable", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: /welcome back/i })).toBeVisible();
});
