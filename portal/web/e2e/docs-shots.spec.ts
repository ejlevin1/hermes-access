// The three committed documentation screenshots (1440x900, light + dark): E2E_DOCS_SHOTS=1 npm run browser-suite
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { ALICE, DOCS_SHOTS, changeDialog, expect, test } from "./fixtures";

test.skip(!process.env["E2E_DOCS_SHOTS"], "set E2E_DOCS_SHOTS=1 to refresh docs/portal/screenshots");

test("docs screenshots: landing, users, change preview", async ({ page, signIn }, info) => {
  test.skip(!info.project.name.startsWith("1440-"), "docs screenshots are 1440 px only");
  const scheme = info.project.name.replace("1440-", "");
  const out = (name: string) => resolve(DOCS_SHOTS, `${name}-${scheme}-1440.png`);
  mkdirSync(DOCS_SHOTS, { recursive: true });
  await signIn({ email: ALICE });
  await page.goto("/");
  await expect(page.getByRole("link", { name: /Ops board/ })).toBeVisible();
  await page.screenshot({ path: out("landing"), animations: "disabled" });
  await page.goto("/admin/users");
  await expect(page.getByRole("button", { name: "Open bob@example.com" })).toBeVisible();
  await page.screenshot({ path: out("users"), animations: "disabled" });
  await page.getByRole("button", { name: "Open bob@example.com" }).click();
  await page.getByRole("button", { name: "Remove role household" }).click();
  const dialog = changeDialog(page);
  await expect(dialog.getByRole("heading", { name: "Loses access (1)" })).toBeVisible();
  await dialog.getByRole("textbox", { name: "Reason" }).fill("Bob left the household");
  await page.screenshot({ path: out("change-preview"), animations: "disabled" });
});
