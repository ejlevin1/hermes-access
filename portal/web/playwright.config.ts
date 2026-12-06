// Playwright against the REAL BFF serving the built UI, with a fake gateway / Cloudflare certs / Entra
// (portal/backend/tests/e2e_support). Chromium only; 1440x900 and 390x844, each light and dark.
// Run: npm run browser-suite   (builds the UI first, starts both servers on free ports).
import { createServer } from "node:net";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const REPO = resolve(import.meta.dirname, "../..");
const SUPPORT = "portal/backend/tests/e2e_support";

function freePort(): Promise<number> {
  return new Promise((done, fail) => {
    const probe = createServer();
    probe.once("error", fail);
    probe.listen(0, "127.0.0.1", () => {
      const address = probe.address();
      const port = typeof address === "object" && address ? address.port : 0;
      probe.close(() => {
        done(port);
      });
    });
  });
}

// Workers re-load this file: the first load picks the ports and the cache dir, later loads read them back.
if (!process.env["E2E_PORTS"]) {
  const ports = [await freePort(), await freePort(), await freePort()];
  process.env["E2E_PORTS"] = ports.join(",");
  process.env["E2E_CACHE_DIR"] = mkdtempSync(join(tmpdir(), "portal-e2e-"));
}
const [gatewayPort, idpPort, bffPort] = (process.env["E2E_PORTS"] ?? "").split(",").map(Number);
const cacheDir = process.env["E2E_CACHE_DIR"] ?? "";
const idp = `http://127.0.0.1:${String(idpPort)}`;

process.env["E2E_BFF_URL"] = `http://127.0.0.1:${String(bffPort)}`;
process.env["E2E_IDP_URL"] = idp;

const AUD_PORTAL = "a".repeat(64);
const AUD_ADMIN = "b".repeat(64);

const sizes = {
  "1440": { viewport: { width: 1440, height: 900 } },
  "390": { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true },
} as const;

const projects = (["1440", "390"] as const).flatMap((size) =>
  (["light", "dark"] as const).map((scheme) => ({
    name: `${size}-${scheme}`,
    use: {
      ...devices["Desktop Chrome"],
      ...sizes[size],
      // The fixtures also store it as the theme pref the UI reads (localStorage hx.theme).
      colorScheme: scheme,
    },
  })),
);

export default defineConfig({
  testDir: "./e2e",
  // One shared fake store: tests run one after the other (each one resets it first).
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  expect: { timeout: 7_000 },
  reporter: [["list"]],
  outputDir: "test-results",
  use: { baseURL: process.env["E2E_BFF_URL"], trace: "retain-on-failure" },
  projects,
  webServer: [
    {
      command: `uv run python ${SUPPORT}/fake_gateway.py --gateway-port ${String(gatewayPort)} --idp-port ${String(idpPort)}`,
      cwd: REPO,
      url: `${idp}/ready`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npm --prefix portal/web run build && uv run python ${SUPPORT}/run_bff.py --port ${String(bffPort)}`,
      cwd: REPO,
      url: `http://127.0.0.1:${String(bffPort)}/healthz`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        HERMES_ACCESS_GATEWAY_URL: `http://127.0.0.1:${String(gatewayPort)}`,
        HERMES_ACCESS_PORTAL_TOKEN: "p".repeat(32),
        CF_ACCESS_TEAM_DOMAIN: idp,
        CF_ACCESS_PORTAL_AUD: AUD_PORTAL,
        CF_ACCESS_ADMIN_AUD: AUD_ADMIN,
        ENTRA_TENANT_ID: "00000000-0000-0000-0000-000000000000",
        ENTRA_CLIENT_ID: "00000000-0000-0000-0000-000000000001",
        ENTRA_CLIENT_SECRET: "synthetic-secret",
        PORTAL_GRAPH_BASE_URL: `${idp}/graph`,
        PORTAL_LOGIN_BASE_URL: `${idp}/login`,
        PORTAL_STATIC_DIR: resolve(REPO, "portal/web/dist"),
        PORTAL_CACHE_DIR: cacheDir,
        PORTAL_LOG_LEVEL: "WARNING",
      },
    },
  ],
});
