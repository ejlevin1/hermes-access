// Shared fixtures: sign-in like Cloudflare Access (a JWT header added per request), the fake's control API,
// theme pref, screenshots into portal/web/shots/ (git-ignored) and the stacked-table check for 390 px.
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test as base, type Locator, type Page } from "@playwright/test";

export type Aud = "portal" | "admin";
export interface Who {
  email: string;
  /** Token AUD used for `/admin/*`; defaults to "admin". The portal AUD is always used for `/`. */
  adminAud?: Aud;
  /** Seconds until the token expires (negative = already expired). */
  ttl?: number;
}

export const ALICE = "alice@example.com";
export const BOB = "bob@example.com";
export const CAROL = "carol@example.com";
export const ERIN = "erin@example.com";

const SHOTS = resolve(import.meta.dirname, "../shots");
export const DOCS_SHOTS = resolve(import.meta.dirname, "../../../docs/portal/screenshots");

const idp = (): string => process.env["E2E_IDP_URL"] ?? "";

interface Fixtures {
  control: Control;
  signIn: (who: Who) => Promise<void>;
  shot: (name: string) => Promise<void>;
}

export class Control {
  constructor(private readonly page: Page) {}

  async token(email: string, aud: Aud, ttl = 3600): Promise<string> {
    const r = await this.page.request.get(`${idp()}/__control/token`, { params: { email, aud, ttl } });
    const body = (await r.json()) as { token: string };
    return body.token;
  }

  async post(path: string, params: Record<string, string> = {}): Promise<void> {
    const r = await this.page.request.post(`${idp()}/__control/${path}`, { params });
    expect(r.ok()).toBe(true);
  }

  gateway(up: boolean): Promise<void> {
    return this.post("gateway", { up: String(up) });
  }

  reset(): Promise<void> {
    return this.post("reset");
  }

  /** Another writer changed the store: the next apply with the old generation answers 409. */
  move(): Promise<void> {
    return this.post("move");
  }
}

export const test = base.extend<Fixtures>({
  control: async ({ page }, provide) => {
    const control = new Control(page);
    await control.gateway(true);
    await control.reset();
    await provide(control);
    await control.gateway(true);
  },
  signIn: async ({ page, control, colorScheme }, provide) => {
    await page.addInitScript((theme) => {
      localStorage.setItem("hx.theme", theme);
    }, colorScheme ?? "light");
    await provide(async (who) => {
      const ttl = who.ttl ?? 3600;
      const portal = await control.token(who.email, "portal", ttl);
      const admin = await control.token(who.email, who.adminAud ?? "admin", ttl);
      // Cloudflare puts the token of the matching Access application on every request: `/admin` has its own.
      await page.route(`${process.env["E2E_BFF_URL"] ?? ""}/**`, async (route) => {
        const { pathname } = new URL(route.request().url());
        const token = pathname === "/admin" || pathname.startsWith("/admin/") ? admin : portal;
        await route.continue({
          headers: { ...route.request().headers(), "cf-access-jwt-assertion": token },
        });
      });
    });
  },
  shot: async ({ page }, provide, info) => {
    mkdirSync(SHOTS, { recursive: true });
    await provide(async (name) => {
      await page.screenshot({ path: resolve(SHOTS, `${info.project.name}-${name}.png`), fullPage: true });
    });
  },
});

export { expect };

/** On the 390 px project: every stacked table shows each cell's label and the page does not scroll sideways. */
export async function expectStacked(page: Page): Promise<void> {
  if ((page.viewportSize()?.width ?? 1440) > 600) return;
  const tables = page.locator("table[data-hx-stack]");
  expect(await tables.count()).toBeGreaterThan(0);
  const report = await tables.evaluateAll((els) =>
    els.map((table) => {
      const cells = Array.from(table.querySelectorAll<HTMLElement>("tbody td[data-label]"));
      const head = table.querySelector("thead");
      const bad = cells.filter((cell) => {
        // Stacked: the header row is hidden and each cell is a block whose ::before shows its own label.
        const before = getComputedStyle(cell, "::before").content;
        const row = cell.getBoundingClientRect();
        return (
          before !== `"${cell.dataset["label"] ?? ""}"` ||
          getComputedStyle(cell).display !== "block" ||
          (head !== null && getComputedStyle(head).display !== "none") ||
          row.right > innerWidth + 1
        );
      });
      return { cells: cells.length, bad: bad.length };
    }),
  );
  for (const t of report) {
    expect(t.cells).toBeGreaterThan(0);
    expect(t.bad).toBe(0);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

/** The ChangeFlow dialog (the one with the Reason field; stable while a drawer stays open behind it). */
export function changeDialog(page: Page) {
  return page.getByRole("dialog").filter({ has: page.getByRole("textbox", { name: "Reason" }) });
}

/** In the open ChangeFlow: waits for the preview, fills the reason, applies, waits for it to close. */
export async function applyChange(page: Page, reason: string): Promise<void> {
  const dialog = changeDialog(page);
  await expect(dialog.getByText("access decisions checked.")).toBeVisible();
  await dialog.getByRole("textbox", { name: "Reason" }).fill(reason);
  await dialog.getByRole("button", { name: "Apply" }).click();
  await expect(dialog).toBeHidden();
}

/** Pick `option` in the MUI autocomplete named `name` inside `scope` (its popup lives outside `scope`). */
export async function pick(page: Page, scope: Page | Locator, name: string, option: string): Promise<void> {
  const box = scope.getByRole("combobox", { name });
  await box.click();
  await box.fill(option);
  // The option's name is the label plus its secondary text ("admin Runs the household").
  await page
    .getByRole("option", { name: new RegExp(`^${option}( |$)`) })
    .first()
    .click();
}

/** The page's single h1. */
export const heading = (page: Page) => page.getByRole("heading", { level: 1 });
