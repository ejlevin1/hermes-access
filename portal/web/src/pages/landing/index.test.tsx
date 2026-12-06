import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AppShell } from "../../components/AppShell";
import {
  makeAppLinkBody,
  makeMeResponse,
  makePortalAppsResponse,
  mockApi,
  networkError,
  renderWithProviders,
  reply,
} from "../../test";
import LandingPage from "./index";

const show = () =>
  renderWithProviders(
    <AppShell>
      <LandingPage />
    </AppShell>,
  );
const ME = makeMeResponse();
const two = [
  makeAppLinkBody({ id: "a", title: "Alpha", url: "https://example.com/a", description: "First." }),
  makeAppLinkBody({
    id: "b",
    title: "Beta",
    url: "http://example.com/b",
    description: "Second.",
    icon: "https://example.com/b.png",
  }),
];

describe("landing page", () => {
  it("greets the person and renders each app as one link, in API order", async () => {
    mockApi({ "GET /api/me": ME, "GET /api/me/apps": makePortalAppsResponse({ apps: two }) });
    show();
    expect(await screen.findByRole("link", { name: "Alpha" })).toHaveAttribute(
      "href",
      "https://example.com/a",
    );
    expect(screen.getByRole("link", { name: "Beta" })).toHaveAttribute("href", "http://example.com/b");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(await screen.findByText(/Welcome, Alice Example/)).toBeInTheDocument();
    const cards = screen.getAllByTestId("app-card");
    expect(cards[0]?.textContent).toContain("Alpha");
    expect(cards[1]?.textContent).toContain("Beta");
    expect(screen.getByRole("link", { name: "Alpha" })).not.toHaveAttribute("target");
  });

  it("falls back to the email when there is no name", async () => {
    mockApi({
      "GET /api/me": makeMeResponse({ name: null }),
      "GET /api/me/apps": makePortalAppsResponse({ apps: two }),
    });
    show();
    expect(await screen.findByText(/Welcome, alice@example\.com/)).toBeInTheDocument();
  });

  it("shows a letter avatar without an icon and when the icon is broken or not https", async () => {
    mockApi({
      "GET /api/me": ME,
      "GET /api/me/apps": makePortalAppsResponse({
        apps: [...two, makeAppLinkBody({ id: "c", title: "Gamma", icon: "javascript:alert(1)" })],
      }),
    });
    const { container } = show();
    const alpha = await screen.findByRole("link", { name: "Alpha" });
    expect(within(alpha).getByText("A")).toBeInTheDocument();
    expect(within(screen.getByRole("link", { name: "Gamma" })).getByText("G")).toBeInTheDocument();
    const beta = screen.getByRole("link", { name: "Beta" });
    const img = beta.querySelector("img");
    expect(img).toHaveAttribute("src", "https://example.com/b.png");
    img?.dispatchEvent(new Event("error"));
    await waitFor(() => {
      expect(within(beta).getByText("B")).toBeInTheDocument();
    });
    expect(container.querySelectorAll("img")).toHaveLength(0);
  });

  it("shows the empty state", async () => {
    mockApi({ "GET /api/me": ME, "GET /api/me/apps": makePortalAppsResponse({ apps: [] }) });
    show();
    expect(await screen.findByText("No apps yet")).toBeInTheDocument();
    expect(screen.getByText("Ask an admin to give you access.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /admin/i })).toBeNull();
  });

  it("shows the loading state first", () => {
    mockApi({ "GET /api/me": ME, "GET /api/me/apps": makePortalAppsResponse() });
    show();
    expect(screen.getAllByRole("status").length).toBeGreaterThan(0);
  });

  it("keeps stale cards clickable under a banner with the cached time", async () => {
    mockApi({
      "GET /api/me": ME,
      "GET /api/me/apps": makePortalAppsResponse({
        apps: two,
        stale: true,
        cached_at: "2026-01-02T03:04:05Z",
      }),
    });
    show();
    expect(
      await screen.findByText(/Showing your last known apps; the access service is restarting\./),
    ).toBeInTheDocument();
    expect(screen.getByTestId("stale-time")).toHaveAttribute("datetime", "2026-01-02T03:04:05Z");
    expect(screen.getByRole("link", { name: "Alpha" })).toHaveAttribute("href", "https://example.com/a");
  });

  it("offers Retry on 502 and recovers", async () => {
    const api = mockApi({
      "GET /api/me": ME,
      "GET /api/me/apps": [
        reply(502, { error: { code: "gateway_unreachable", message: "down" } }),
        makePortalAppsResponse({ apps: two }),
      ],
    });
    const { user } = show();
    await user.click(await screen.findByRole("button", { name: /try again|retry/i }));
    expect(await screen.findByRole("link", { name: "Alpha" })).toBeInTheDocument();
    expect(api.callsTo("GET /api/me/apps")).toHaveLength(2);
  });

  it("shows the gateway banner with a retry button on a network error", async () => {
    mockApi({ "GET /api/me": ME, "GET /api/me/apps": networkError() });
    show();
    expect(await screen.findByRole("button", { name: /try again|retry/i })).toBeInTheDocument();
  });

  it("renders the sign-in page once on 401, not twice", async () => {
    const body = { error: { code: "unauthorized", message: "no" } };
    mockApi({ "GET /api/me": reply(401, body), "GET /api/me/apps": reply(401, body) });
    show();
    expect(await screen.findAllByText("Your sign-in expired")).toHaveLength(1);
  });

  it("shows the disabled page once on 403 user_disabled", async () => {
    const body = { error: { code: "user_disabled", message: "off" } };
    mockApi({ "GET /api/me": reply(403, body), "GET /api/me/apps": reply(403, body) });
    show();
    expect(await screen.findAllByText("Your access is disabled")).toHaveLength(1);
  });

  it("shows the disabled state when only the apps call is refused", async () => {
    mockApi({
      "GET /api/me": ME,
      "GET /api/me/apps": reply(403, { error: { code: "user_disabled", message: "off" } }),
    });
    show();
    expect(await screen.findByText("Your access is disabled")).toBeInTheDocument();
  });

  it("refuses non-http(s) urls: disabled card, no link", async () => {
    mockApi({
      "GET /api/me": ME,
      "GET /api/me/apps": makePortalAppsResponse({
        apps: [makeAppLinkBody({ id: "x", title: "Evil", url: "javascript:alert(1)" }), ...two],
      }),
    });
    const { container } = show();
    await screen.findByRole("link", { name: "Alpha" });
    expect(screen.queryByRole("link", { name: "Evil" })).toBeNull();
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
    const card = screen.getAllByTestId("app-card")[0];
    expect(card).toHaveAttribute("aria-disabled", "true");
    expect(within(card as HTMLElement).getByText("unsupported link")).toBeInTheDocument();
  });

  it("Tab reaches every card in order", async () => {
    mockApi({ "GET /api/me": ME, "GET /api/me/apps": makePortalAppsResponse({ apps: two }) });
    const { user } = show();
    const alpha = await screen.findByRole("link", { name: "Alpha" });
    const beta = screen.getByRole("link", { name: "Beta" });
    alpha.focus();
    expect(alpha).toHaveFocus();
    await user.tab();
    expect(beta).toHaveFocus();
  });

  it("uses one column by default and more on wider screens", async () => {
    mockApi({ "GET /api/me": ME, "GET /api/me/apps": makePortalAppsResponse({ apps: two }) });
    show();
    const grid = await screen.findByTestId("apps-grid");
    const css = Array.from(document.querySelectorAll("style"))
      .map((s) => s.textContent)
      .join("");
    const rules = css.split("}").filter((r) => r.includes(`.${grid.className.split(" ").pop() ?? "?"}`));
    const text = rules.join("}");
    expect(text).toContain("grid-template-columns:minmax(0, 1fr)");
    for (const n of [2, 3, 4]) expect(text).toContain(`repeat(${String(n)}, minmax(0, 1fr))`);
  });
});
