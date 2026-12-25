import { type APIRequestContext, expect, type Page } from "@playwright/test";

export const PASSWORD = process.env.DEMO_PASSWORD ?? "SupplyFlow!2026";
export type Role = "admin" | "sales" | "warehouse";

/** Unique per run, so the tests can be repeated against the same database. */
export const unique = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`.toUpperCase();

/** Signs in through the API. The login form itself is covered by login.spec.ts. */
export async function signIn(page: Page, role: Role) {
  const response = await page.request.post("/api/v1/auth/login", { data: { email: `${role}@supplyflow.example`, password: PASSWORD } });
  expect(response.ok()).toBeTruthy();
}

const HEADERS = { "X-SupplyFlow-Client": "e2e" };

export async function createProduct(request: APIRequestContext, stock: number) {
  const categories = await (await request.get("/api/v1/categories")).json();
  const sku = `E2E-${unique()}`;
  const response = await request.post("/api/v1/products", {
    headers: HEADERS,
    data: { sku, name: `Test Crate ${sku}`, category_id: categories[0].id, unit_price: "12.50", unit: "crate", opening_stock: stock, reorder_level: 2 },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as { id: string; name: string; sku: string };
}

export async function stockOf(request: APIRequestContext, productId: string) {
  const stock = await (await request.get(`/api/v1/inventory/${productId}`)).json();
  return { available: stock.available_quantity as number, reserved: stock.reserved_quantity as number };
}
