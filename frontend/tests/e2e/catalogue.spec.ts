import { expect, test } from "@playwright/test";
import { createProduct, signIn, stockOf, unique } from "./helpers";

test("a sales officer adds a customer", async ({ page }) => {
  const id = unique();
  await signIn(page, "sales");
  await page.goto("/customers");
  await page.getByRole("button", { name: "Add customer" }).click();
  const form = page.getByRole("dialog");
  await form.getByLabel("Company name").fill(`Test Bistro ${id}`);
  await form.getByLabel("Contact person").fill("Robin Vale");
  await form.getByLabel("Email").fill("not-an-email");
  await form.getByLabel("Phone").fill("+1 555 0142");
  await form.getByLabel("Street").fill("12 Harbour Road");
  await form.getByLabel("City").fill("Ashcombe");
  await form.getByLabel("Postal code").fill("AS7 2QT");
  await form.getByRole("button", { name: "Add customer" }).click();
  await expect(form.getByText("Enter a valid email address.")).toBeVisible();

  await form.getByLabel("Email").fill(`${id.toLowerCase()}@bistro.example`);
  await form.getByRole("button", { name: "Add customer" }).click();
  await expect(page.getByRole("heading", { name: `Test Bistro ${id}` })).toBeVisible();

  await page.goto("/customers");
  await page.getByRole("searchbox").fill(id);
  await expect(page.getByRole("link", { name: `Test Bistro ${id}` })).toBeVisible();
});

test("an administrator adds a product, and a taken SKU is explained", async ({ page }) => {
  const sku = `E2E-${unique()}`;
  await signIn(page, "admin");
  for (const attempt of [1, 2]) {
    await page.goto("/products");
    await page.getByRole("button", { name: "Add product" }).click();
    const form = page.getByRole("dialog");
    await form.getByLabel("Product name").fill(`Test Honey ${sku}`);
    await form.getByLabel("SKU").fill(sku);
    await form.getByLabel("Category").selectOption({ label: "Dry Goods" });
    await form.getByLabel("Unit price (USD)").fill("18.75");
    await form.getByLabel("Sold per").fill("case of 12");
    await form.getByLabel("Opening stock").fill("40");
    await form.getByRole("button", { name: "Add product" }).click();
    if (attempt === 1) await expect(page.getByRole("heading", { name: `Test Honey ${sku}` })).toBeVisible();
    else await expect(page.getByText(`SKU ${sku} is already in use.`)).toBeVisible();
  }
});

test("a warehouse officer receives stock", async ({ page, browser }) => {
  await signIn(page, "admin");
  const product = await createProduct(page.request, 5);
  const context = await browser.newContext();
  const warehouse = await context.newPage();
  await signIn(warehouse, "warehouse");
  await warehouse.goto(`/products/${product.id}`);
  await warehouse.getByRole("button", { name: "Update stock" }).click();
  await warehouse.getByLabel("Units").fill("20");
  await warehouse.getByRole("button", { name: "Receive stock" }).click();
  await expect(warehouse.getByRole("table", { name: "Stock ledger" }).getByText("+20")).toBeVisible();
  expect(await stockOf(warehouse.request, product.id)).toEqual({ available: 25, reserved: 0 });
  await context.close();
});
