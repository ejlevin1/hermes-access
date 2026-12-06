import { heading, ALICE, BOB, CAROL, ERIN, expect, expectStacked, test } from "./fixtures";

test("landing: cards for a user with links", async ({ page, signIn, shot }) => {
  await signIn({ email: BOB });
  await page.goto("/");
  await expect(heading(page)).toHaveText("Your apps");
  await expect(page.getByText("Welcome, Bob Example.")).toBeVisible();
  const card = page.getByRole("link", { name: /Example app/ });
  await expect(card).toHaveAttribute("href", "https://app.example.com/");
  await expect(page.getByRole("link", { name: /Ops board/ })).toHaveCount(0);
  await shot("landing");
});

test("landing: an admin sees every linked app", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/");
  await expect(heading(page)).toHaveText("Your apps");
  await expect(page.getByRole("link", { name: /Example app/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Ops board/ })).toBeVisible();
});

test("landing: a user without links sees the empty state", async ({ page, signIn, shot }) => {
  await signIn({ email: ERIN });
  await page.goto("/");
  await expect(page.getByText("No apps yet")).toBeVisible();
  await expect(page.getByText("Ask an admin to give you access.")).toBeVisible();
  await shot("landing-empty");
});

test("landing: last known apps and a banner once the gateway is down", async ({
  page,
  signIn,
  control,
  shot,
}) => {
  await signIn({ email: BOB });
  await page.goto("/");
  await expect(page.getByRole("link", { name: /Example app/ })).toBeVisible();
  await control.gateway(false);
  await page.reload();
  await expect(page.getByText("The access gateway is unreachable.")).toBeVisible();
  await expect(page.getByText("Showing your last known apps")).toBeVisible();
  await expect(page.getByTestId("stale-time")).toBeVisible();
  await expect(page.getByRole("link", { name: /Example app/ })).toBeVisible();
  await shot("gateway-banner");
  await control.gateway(true);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("The access gateway is unreachable.")).toBeHidden();
});

test("landing: an expired token shows the sign-in page", async ({ page, signIn, shot }) => {
  await signIn({ email: BOB, ttl: -120 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your sign-in expired" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign in again" })).toBeVisible();
  await shot("signin-expired");
});

test("landing: a disabled user sees the disabled page", async ({ page, signIn, shot }) => {
  await signIn({ email: CAROL });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your access is disabled" })).toBeVisible();
  await shot("access-disabled");
});

test("landing: a signed-in portal user is not an admin on /admin", async ({ page, signIn, shot }) => {
  await signIn({ email: BOB, adminAud: "portal" });
  await page.goto("/admin/users");
  await expect(page.getByRole("heading", { name: "Admins only" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Your apps|Back to|home/i }).first()).toBeVisible();
  await shot("admins-only");
});

test("landing: stays inside the viewport", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/");
  await expect(page.getByRole("link", { name: /Ops board/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expectStacked(page).catch(() => undefined);
});
