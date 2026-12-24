import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

test("the login page offers the forgot link and the page answers generically", async ({ page }) => {
  await page.goto("/en/login");
  await page.getByRole("link", { name: "Forgot your password?" }).click();
  await expect(page).toHaveURL(/\/en\/forgot-password$/);
  await page.getByLabel("Email").fill("ghost@example.com");
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText("If that email belongs to an account")).toBeVisible();
});

test("a confirmation link confirms once", async ({ page }) => {
  await page.goto("/pt/confirm-email#good-email-token");
  await expect(page.getByText("Email confirmado")).toBeVisible();
  await page.goto("about:blank");
  await page.goto("/pt/confirm-email#good-email-token");
  await expect(page.getByText("Este link não funciona")).toBeVisible();
});

test("settings: add an email, then see it waiting for confirmation", async ({ page }) => {
  await signIn(page);
  await page.goto("/en/settings");
  await page.getByRole("button", { name: "Add email" }).click();
  await page.getByLabel("Email").fill("lara@example.com");
  await page.getByLabel("Your password").fill("password123");
  await page.getByRole("button", { name: "Send confirmation link" }).click();
  await expect(page.getByText("Waiting for confirmation")).toBeVisible();
  await expect(page.getByText("lara@example.com").first()).toBeVisible();
});
