// Every admin page renders its data (desktop and 390 px stacked), is screenshotted and passes axe.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { heading, ALICE, BOB, expect, expectStacked, test } from "./fixtures";

interface Case {
  path: string;
  h1: string;
  /** Visible text proving the page rendered its data. */
  data: (page: Page) => ReturnType<Page["getByText"]>;
  /** Whether the page has a table that stacks at 390 px. */
  table: boolean;
}

/** Defects found by axe in other lanes' files: the test is `test.fail` until the owner fixes them. */
const DARK_BUTTON =
  "OPEN-A11Y-3: dark theme, the contained primary button ('New grant' / 'New link') has near-white text on mid grey (contrast 1.79, needs 4.5)";
const KNOWN_A11Y: Record<string, string> = {
  "/admin/grants|dark": DARK_BUTTON,
  "/admin/links|dark": DARK_BUTTON,
  "/admin/groups":
    "OPEN-A11Y-1: the 'Map <group> to a role' buttons have an aria-label that does not contain their visible text 'Map to role'",
};

async function violations(page: Page): Promise<string[]> {
  const result = await new AxeBuilder({ page }).analyze();
  return result.violations.map(
    (v) => `${v.id}: ${v.nodes.map((n) => `${n.target.join(" ")} (${n.any[0]?.message ?? ""})`).join(", ")}`,
  );
}

const cell = (page: Page, text: string) => page.getByRole("table").getByText(text, { exact: true }).first();

const CASES: Case[] = [
  {
    path: "/admin/users",
    h1: "Users",
    data: (p) => p.getByRole("button", { name: "Open bob@example.com" }),
    table: true,
  },
  { path: "/admin/roles", h1: "Roles", data: (p) => cell(p, "Family members"), table: true },
  { path: "/admin/groups", h1: "Groups", data: (p) => cell(p, "entra-family"), table: true },
  {
    path: "/admin/default-roles",
    h1: "Default roles",
    data: (p) => p.getByRole("list", { name: "Default roles" }).getByText("household", { exact: true }),
    table: false,
  },
  { path: "/admin/grants", h1: "Grants", data: (p) => cell(p, "household-main"), table: true },
  { path: "/admin/links", h1: "Links", data: (p) => cell(p, "https://ops.example.com/"), table: true },
  {
    path: "/admin/apps",
    h1: "Apps",
    data: (p) =>
      p.getByRole("table", { name: "Registered apps" }).getByRole("cell", { name: "example-app" }).first(),
    table: true,
  },
  {
    path: "/admin/check",
    h1: "Check access",
    data: (p) => p.getByRole("button", { name: "Check access" }),
    table: false,
  },
  { path: "/admin/audit", h1: "Audit", data: (p) => cell(p, "initial setup"), table: true },
];

for (const c of CASES) {
  test(`page ${c.path}: renders its data and fits the viewport`, async ({ page, signIn, shot }) => {
    await signIn({ email: ALICE });
    await page.goto(c.path);
    await expect(heading(page)).toHaveText(c.h1);
    await expect(c.data(page)).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (c.table) await expectStacked(page);
    await shot(c.path.replace("/admin/", "admin-"));
  });

  test(`axe ${c.path}`, async ({ page, signIn }, info) => {
    const known =
      KNOWN_A11Y[c.path] ?? KNOWN_A11Y[`${c.path}|${info.project.name.endsWith("dark") ? "dark" : "light"}`];
    if (known) test.fail(true, known);
    await signIn({ email: ALICE });
    await page.goto(c.path);
    await expect(c.data(page)).toBeVisible();
    expect(await violations(page)).toEqual([]);
  });
}

test("/admin goes to /admin/users", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin\/users$/);
});

test("landing passes axe", async ({ page, signIn }) => {
  test.fail(
    true,
    "OPEN-A11Y-2: each app card link is labelled by its title only (aria-labelledby) but also shows the description",
  );
  await signIn({ email: BOB });
  await page.goto("/");
  await expect(page.getByRole("link", { name: /Example app/ })).toBeVisible();
  expect(await violations(page)).toEqual([]);
});

test("admin nav reaches every page", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/users");
  const narrow = (page.viewportSize()?.width ?? 1440) < 600;
  for (const c of CASES.slice(1)) {
    if (narrow) await page.getByRole("button", { name: "Open navigation" }).click();
    await page
      .getByRole("navigation", { name: "Admin" })
      .getByRole("link", { name: c.h1, exact: true })
      .click();
    await expect(heading(page)).toHaveText(c.h1);
  }
});

test("unknown API paths answer 404 not_found and unknown pages render the 404 page", async ({
  page,
  signIn,
  control,
}) => {
  await signIn({ email: ALICE });
  const api = await page.request.get("/api/nope", {
    headers: { "cf-access-jwt-assertion": await control.token(ALICE, "portal") },
  });
  expect(api.status()).toBe(404);
  expect(await api.json()).toMatchObject({ error: { code: "not_found" } });
  await page.goto("/no/such/page");
  await expect(page.getByRole("heading", { name: "Not found" })).toBeVisible();
});
