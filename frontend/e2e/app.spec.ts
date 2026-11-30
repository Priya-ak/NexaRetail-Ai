import { expect, test, type Page } from "@playwright/test";

const API = "http://localhost:8100";
const PW = "Demo@12345";

/** Log in through the API and seed the token, so each test starts authenticated (the UI login is tested separately). */
async function loginAs(page: Page, email: string, branch?: number) {
  const r = await page.request.post(`${API}/auth/login`, { data: { email, password: PW } });
  const { access_token } = await r.json();
  await page.addInitScript(([t, b]) => {
    localStorage.setItem("nexa_token", t as string);
    if (b) localStorage.setItem("nexa_branch", String(b));
  }, [access_token, branch]);
  return access_token as string;
}
const apiGet = async (page: Page, token: string, path: string) =>
  (await page.request.get(`${API}${path}`, { headers: { Authorization: `Bearer ${token}` } })).json();

test("public site renders and registration creates a workspace", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Manage Your Entire Retail Business/ })).toBeVisible();
  await page.goto("/pricing");
  await expect(page.getByText("Illustrative only - not a real offer.")).toBeVisible();
  await page.goto("/register");
  const email = `e2e${Date.now()}@mailtest.dev`;
  await page.getByLabel("Business name").fill("E2E Traders");
  await page.getByLabel("Your name").fill("Eve Owner");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Password123!");
  await page.getByRole("button", { name: "Create business" }).click();
  // email verification gate: no session yet, the demo-mode code is shown because no SMTP server is configured
  await expect(page).toHaveURL(/verify-email/);
  const code = await page.getByTestId("demo-code").innerText();
  await page.getByLabel("Verification code").fill("000000" === code ? "111111" : "000000");
  await page.getByRole("button", { name: "Verify", exact: true }).click();
  await expect(page.locator("p[role=alert]")).toContainText("Invalid or expired code");
  await page.getByLabel("Verification code").fill(code);
  await page.getByRole("button", { name: "Verify", exact: true }).click();
  await expect(page).toHaveURL(/dashboard/);
  await expect(page.getByText("E2E Traders").first()).toBeVisible();
});

test("unverified account is sent to the verification page when logging in", async ({ page }) => {
  const email = `unv${Date.now()}@mailtest.dev`;
  await page.request.post(`${API}/auth/register`, { data: { business_name: "Unverified Co", owner_name: "Una Owner", email, password: "Password123!" } });
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Password123!");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/verify-email/);
});

test("login form validates and signs in", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("owner@urbanstyle.demo");
  await page.getByLabel("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.locator("form p[role=alert]")).toContainText("Invalid email or password");
  await page.getByLabel("Password").fill(PW);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/dashboard/);
});

test("owner dashboard shows database-backed numbers and filters", async ({ page }) => {
  const token = await loginAs(page, "owner@urbanstyle.demo");
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Business dashboard" })).toBeVisible();
  const kpis = await apiGet(page, token, "/analytics/overview?rng=last30");
  await expect(page.getByText(`${kpis.kpis.transactions} transactions`)).toBeVisible();
  await page.locator("select").filter({ hasText: "Last 30 days" }).selectOption("today");
  const today = await apiGet(page, token, "/analytics/overview?rng=today");
  await expect(page.getByText(`${today.kpis.transactions} transactions`)).toBeVisible();
  await expect(page.getByText("Branch comparison")).toBeVisible();
});

test("role-based navigation hides pages the role cannot use", async ({ page }) => {
  await loginAs(page, "cashier@urbanstyle.demo");
  await page.goto("/dashboard");
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "POS Billing" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Suppliers" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Reports" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Settings" })).toHaveCount(0);
});

test("product CRUD", async ({ page }) => {
  await loginAs(page, "inventory@urbanstyle.demo");
  await page.goto("/products");
  await page.getByRole("button", { name: "New" }).click();
  await page.getByLabel("Name *").fill("E2E Test Cap");
  await page.getByLabel("SKU *").fill("E2E-001");
  await page.getByLabel("Barcode").fill("E2E-BARCODE-1");
  await page.getByLabel("Selling price *").fill("349");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved")).toBeVisible();
  await page.getByPlaceholder("Search...").fill("E2E-001");
  const row = page.getByRole("row", { name: /E2E Test Cap/ });
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Name *").fill("E2E Test Cap v2");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("row", { name: /E2E Test Cap v2/ })).toBeVisible();
  page.once("dialog", (d) => d.accept());
  await page.getByRole("row", { name: /E2E Test Cap v2/ }).getByRole("button", { name: "Archive" }).click();
  await expect(page.getByRole("row", { name: /E2E Test Cap v2/ })).toHaveCount(0);
});

test("POS: barcode scan, cart, checkout, receipt and print", async ({ page }) => {
  const token = await loginAs(page, "cashier@urbanstyle.demo");
  const prods = await apiGet(page, token, "/products?branch_id=1&in_stock=true&page_size=1");
  const p = prods.items[0];
  await page.addInitScript(() => { (window as unknown as { __printed: number }).__printed = 0; window.print = () => { (window as unknown as { __printed: number }).__printed++; }; });
  await page.goto("/pos");
  const scan = page.getByPlaceholder(/Scan or type barcode/);
  await scan.fill(p.barcode);
  await scan.press("Enter");
  await expect(page.getByText("Cart (1 items)")).toBeVisible();
  await page.getByRole("button", { name: "Complete sale" }).click();
  await page.getByRole("button", { name: /Confirm/ }).click();
  await expect(page.getByRole("heading", { name: "Sale complete" })).toBeVisible();
  await expect(page.getByText(/INV-CHC-/)).toBeVisible();
  await expect(page.getByText("Grand total")).toBeVisible();
  await page.getByRole("button", { name: "Print", exact: true }).click();
  expect(await page.evaluate(() => (window as unknown as { __printed: number }).__printed)).toBe(1);
  // stock was deducted by the backend
  const after = await apiGet(page, token, `/products/barcode/${p.barcode}?branch_id=1`);
  expect(after.available).toBe(p.available - 1);
});

test("POS rejects an unknown barcode and keeps the cart", async ({ page }) => {
  await loginAs(page, "cashier@urbanstyle.demo");
  await page.goto("/pos");
  await page.getByPlaceholder("Search name, SKU, barcode...").fill("Oxford");
  await page.locator("button", { hasText: "Classic Oxford Shirt" }).first().click();
  await expect(page.getByText("Cart (1 items)")).toBeVisible();
  await page.getByPlaceholder("Search name, SKU, barcode...").fill("");
  // an unknown barcode shows an error toast and adds nothing
  const scan = page.getByPlaceholder(/Scan or type barcode/);
  await scan.fill("does-not-exist");
  await scan.press("Enter");
  await expect(page.getByText("No product with that barcode")).toBeVisible();
  await expect(page.getByText("Cart (1 items)")).toBeVisible();
});

test("inventory page: stock levels, adjustment writes a ledger movement", async ({ page }) => {
  const token = await loginAs(page, "owner@urbanstyle.demo");
  await page.goto("/inventory");
  await expect(page.getByText("Units on hand")).toBeVisible();
  const row = page.getByRole("row").nth(1);
  await row.getByRole("button", { name: "Adjust" }).click();
  const current = Number(await page.locator("p", { hasText: "System quantity:" }).locator("b").innerText());
  await page.getByLabel("Counted quantity").fill(String(current + 3));
  await page.getByRole("button", { name: "Post adjustment" }).click();
  await expect(page.getByText("Adjustment posted to the ledger")).toBeVisible();
  const mv = await apiGet(page, token, "/inventory/movements?page_size=1");
  expect(mv.items[0].movement_type).toBe("adjustment_increase");
  expect((await apiGet(page, token, "/inventory/reconcile")).consistent).toBe(true);
});

test("purchases: create, submit, approve and receive a PO", async ({ page }) => {
  const token = await loginAs(page, "owner@urbanstyle.demo");
  await page.goto("/purchases");
  await page.getByRole("button", { name: "New PO" }).click();
  const dlg = page.getByRole("dialog");
  await dlg.getByLabel("Supplier").selectOption({ index: 1 });
  await dlg.getByLabel("Receiving branch").selectOption({ index: 1 });
  await dlg.locator("select").nth(2).selectOption({ index: 1 });
  await dlg.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Draft purchase order created")).toBeVisible();
  const list = await apiGet(page, token, "/purchase-orders?status=draft");
  const po = list.items[0];
  await page.getByRole("row", { name: new RegExp(po.po_number) }).click();
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("PO submit done")).toBeVisible();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText("PO approve done")).toBeVisible();
  const before = (await apiGet(page, token, `/purchase-orders/${po.id}`)).items[0];
  await page.locator("input[type=number]").first().fill(String(before.quantity));
  await page.getByRole("button", { name: "Confirm receipt" }).click();
  await expect(page.getByText("Goods received - stock updated")).toBeVisible();
  expect((await apiGet(page, token, `/purchase-orders/${po.id}`)).status).toBe("received");
});

test("stock transfer: request, approve, dispatch, receive", async ({ page }) => {
  const token = await loginAs(page, "owner@urbanstyle.demo");
  const t = await (await page.request.post(`${API}/stock/transfers`, {
    headers: { Authorization: `Bearer ${token}` }, data: { from_branch_id: 1, to_branch_id: 2, items: [{ product_id: 1, quantity: 1 }] },
  })).json();
  await page.goto("/transfers");
  const card = page.locator("section", { hasText: t.transfer_no });
  await card.getByRole("button", { name: "Approve" }).click();
  await expect(card.locator("header span", { hasText: /^approved$/ })).toBeVisible();
  await card.getByRole("button", { name: "Dispatch" }).click();
  await expect(card.locator("header span", { hasText: /^dispatched$/ })).toBeVisible();
  await card.getByRole("button", { name: "Confirm receipt" }).click();
  await expect(card.locator("header span", { hasText: /^received$/ })).toBeVisible();
  expect((await apiGet(page, token, `/stock/transfers/${t.id}`)).status).toBe("received");
});

test("reports: filters and Excel download", async ({ page }) => {
  await loginAs(page, "accountant@urbanstyle.demo");
  await page.goto("/reports");
  await expect(page.getByRole("heading", { name: "Sales Report" })).toBeVisible();
  const dl = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export Excel" }).click();
  const file = await dl;
  expect(file.suggestedFilename()).toMatch(/^sales_.*\.xlsx$/);
});

test("insights page shows insights and answers a predefined question", async ({ page }) => {
  await loginAs(page, "owner@urbanstyle.demo");
  await page.goto("/insights");
  await expect(page.getByText("Business insights")).toBeVisible();
  await page.getByRole("button", { name: "What were today's sales?" }).click();
  await expect(page.getByText(/transactions/).first()).toBeVisible();
});
