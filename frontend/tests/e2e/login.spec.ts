import { expect, test } from "@playwright/test";
import { PASSWORD, signIn } from "./helpers";

test("a visitor signs in and lands on the page they asked for", async ({ page }) => {
  await page.goto("/orders?status=shipped");
  await expect(page).toHaveURL(/\/login\?next=/);

  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Enter your work email.")).toBeVisible();

  await page.getByRole("button", { name: "Sales" }).click();
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Email or password is incorrect.")).toBeVisible();

  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/orders\?status=shipped/);
  await expect(page.getByRole("heading", { name: "Orders" })).toBeVisible();
});

test("signing out ends the session", async ({ page }) => {
  await signIn(page, "sales");
  await page.goto("/");
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);
  expect((await page.request.get("/api/v1/auth/me")).status()).toBe(401);
});

test("each role sees its own part of the application", async ({ page }) => {
  await signIn(page, "warehouse");
  await page.goto("/");
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Inventory" })).toBeVisible();
  await expect(menu.getByRole("link", { name: "Customers" })).toHaveCount(0);
  await expect(page.getByText("Units available")).toBeVisible();
  // Hiding a link is not security: the API refuses as well.
  expect((await page.request.get("/api/v1/customers")).status()).toBe(403);
});

test("internal endpoints are not reachable from outside", async ({ page }) => {
  await signIn(page, "admin");
  for (const path of ["/internal/v1/products/lookup", "/api/v1/internal/products/lookup", "/api/v1/../../internal/v1/products/lookup"]) {
    expect((await page.request.post(path, { data: { product_ids: [] } })).status()).toBeGreaterThanOrEqual(400);
  }
});
