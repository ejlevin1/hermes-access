// Entra sync through the BFF: Graph token + groups from the fake, result to the fake gateway.
import { ALICE, expect, test } from "./fixtures";

test("sync: 'Sync all from Entra' reports the result", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/users");
  await page.getByRole("button", { name: "Sync all from Entra" }).click();
  await expect(page.getByText(/Entra sync: \d+ synced, \d+ skipped, \d+ failed\./)).toBeVisible();
  // Without the Cloudflare header the BFF answers 401 jwt_invalid itself, never calling the gateway.
  const anonymous = await page.request.get("/admin/api/users");
  expect(anonymous.status()).toBe(401);
  expect(await anonymous.json()).toMatchObject({ error: { code: "jwt_invalid" } });
});
