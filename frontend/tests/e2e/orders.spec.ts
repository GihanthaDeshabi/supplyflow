import { expect, type Page, test } from "@playwright/test";
import { createProduct, signIn, stockOf } from "./helpers";

async function placeOrder(page: Page, product: { name: string; sku: string }, quantity: number) {
  await page.goto("/orders/new");
  await page.getByRole("button", { name: /Harbour & Vine|Blue Lantern Bistro/ }).first().click();
  await page.getByRole("searchbox", { name: "Search products by name or SKU" }).fill(product.sku);
  await page.getByRole("button", { name: `Add ${product.name}` }).click();
  await page.getByLabel(`Quantity of ${product.name}`).fill(String(quantity));
  await page.getByRole("button", { name: "Place order" }).click();
}

test("placing an order reserves stock, cancelling gives it back", async ({ page }) => {
  await signIn(page, "admin");
  const product = await createProduct(page.request, 10);

  await placeOrder(page, product, 4);
  await expect(page.getByRole("heading", { name: /^SF-\d+$/ })).toBeVisible();
  await expect(page.getByText("$54.00").first()).toBeVisible(); // 4 x 12.50 plus 8% tax
  expect(await stockOf(page.request, product.id)).toEqual({ available: 6, reserved: 4 });

  await page.getByRole("button", { name: "Cancel order" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Cancel order" })).toBeDisabled();
  await dialog.getByLabel("Reason").fill("Customer closed for renovation");
  await dialog.getByRole("button", { name: "Cancel order" }).click();
  await expect(page.getByText("Reason: Customer closed for renovation")).toBeVisible();
  expect(await stockOf(page.request, product.id)).toEqual({ available: 10, reserved: 0 });
});

test("an order travels from pending to delivered", async ({ page }) => {
  await signIn(page, "admin");
  const product = await createProduct(page.request, 10);
  await placeOrder(page, product, 3);
  const progress = page.getByRole("list", { name: "Order progress" });
  for (const [button, label] of [["Confirm order", "Confirmed"], ["Start processing", "Processing"], ["Mark as shipped", "Shipped"], ["Mark as delivered", "Delivered"]] as const) {
    await page.getByRole("button", { name: button }).click();
    await expect(progress.locator('[aria-current="step"]')).toContainText(label);
  }
  await expect(page.getByRole("button", { name: "Cancel order" })).toHaveCount(0);
  expect(await stockOf(page.request, product.id)).toEqual({ available: 7, reserved: 0 });
});

test("stock that sells out while an order is being written is reported", async ({ page }) => {
  await signIn(page, "admin");
  const product = await createProduct(page.request, 5);
  await page.goto("/orders/new");
  await page.getByRole("button", { name: /Harbour & Vine|Blue Lantern Bistro/ }).first().click();
  await page.getByRole("searchbox", { name: "Search products by name or SKU" }).fill(product.sku);
  await page.getByRole("button", { name: `Add ${product.name}` }).click();
  await page.getByLabel(`Quantity of ${product.name}`).fill("5");
  // Meanwhile, someone else takes three units.
  await page.request.post("/api/v1/inventory/adjustments", {
    headers: { "X-SupplyFlow-Client": "e2e" },
    data: { product_id: product.id, kind: "adjustment", quantity: -3, reason: "Damaged in storage" },
  });
  await page.getByRole("button", { name: "Place order" }).click();
  await expect(page.getByText("There is not enough stock for this order.")).toBeVisible();
  await expect(page.getByText("Only 2 available")).toBeVisible();
  await page.getByLabel(`Quantity of ${product.name}`).fill("2");
  await page.getByRole("button", { name: "Place order" }).click();
  await expect(page.getByRole("heading", { name: /^SF-\d+$/ })).toBeVisible();
});

test("search finds an order from anywhere", async ({ page }) => {
  await signIn(page, "admin");
  await page.goto("/settings");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByPlaceholder("Order number, customer, product or SKU").fill("SF-10042");
  await page.getByRole("option", { name: /SF-10042/ }).click();
  await expect(page.getByRole("heading", { name: "SF-10042" })).toBeVisible();
});
