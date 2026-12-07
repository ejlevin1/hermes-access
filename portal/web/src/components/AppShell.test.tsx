import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { makeMeResponse } from "../test/fixtures";
import { mockApi, reply } from "../test/mockApi";
import { renderWithProviders } from "../test/render";
import { AppShell, useMe } from "./AppShell";

const ADMIN_LINKS = [
  "Users",
  "Roles",
  "Groups",
  "Default roles",
  "Grants",
  "Links",
  "Apps",
  "Check access",
  "Audit",
];

function Body() {
  const me = useMe();
  return <p>page body {me?.email ?? "anonymous"}</p>;
}

const err = (status: number, code: string) => reply(status, { error: { code, message: code } });

describe("AppShell", () => {
  it("landing: app bar with Hermes, the caller's email and the display menu; no admin nav", async () => {
    mockApi({ "GET /api/me": makeMeResponse() });
    renderWithProviders(
      <AppShell>
        <Body />
      </AppShell>,
    );
    const banner = screen.getByRole("banner");
    expect(within(banner).getByRole("link", { name: "Hermes" })).toHaveAttribute("href", "/");
    expect(await within(banner).findByText("alice@example.com")).toBeInTheDocument();
    expect(within(banner).getByRole("button", { name: "Display settings" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Admin" })).not.toBeInTheDocument();
    expect(await screen.findByText("page body alice@example.com")).toBeInTheDocument();
  });

  it("admin: left nav with every admin page, the current one marked, and a link back home", async () => {
    mockApi({ "GET /api/me": makeMeResponse() });
    renderWithProviders(
      <AppShell variant="admin">
        <Body />
      </AppShell>,
      { path: "/admin/roles" },
    );
    const nav = screen.getByRole("navigation", { name: "Admin" });
    for (const label of ADMIN_LINKS)
      expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Roles" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Your apps" })).toHaveAttribute("href", "/");
    expect(within(nav).getByRole("link", { name: "Default roles" })).toHaveAttribute(
      "href",
      "/admin/default-roles",
    );
    await screen.findByText("page body alice@example.com");
  });

  it("admin: the narrow-screen drawer opens with the nav and closes on navigation", async () => {
    mockApi({ "GET /api/me": makeMeResponse() });
    const { user } = renderWithProviders(
      <AppShell variant="admin">
        <Body />
      </AppShell>,
      { path: "/admin/users" },
    );
    // jsdom lays out at 1024 px, where the button is CSS-hidden (>= 900 px shows the permanent nav).
    await user.click(screen.getByLabelText("Open navigation"));
    const drawer = await screen.findByRole("presentation");
    await user.click(within(drawer).getByRole("link", { name: "Audit" }));
    await waitFor(() => {
      expect(screen.queryByRole("presentation")).not.toBeInTheDocument();
    });
  });

  it("401 from /api/me: full-page sign-in expired, no page body", async () => {
    mockApi({ "GET /api/me": err(401, "jwt_invalid") });
    renderWithProviders(
      <AppShell>
        <Body />
      </AppShell>,
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: "Your sign-in expired" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in again" })).toBeInTheDocument();
    expect(screen.queryByText(/page body/)).not.toBeInTheDocument();
  });

  it("403 user_disabled from /api/me: full-page access disabled", async () => {
    mockApi({ "GET /api/me": err(403, "user_disabled") });
    renderWithProviders(
      <AppShell variant="admin">
        <Body />
      </AppShell>,
      { path: "/admin/users" },
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: "Your access is disabled" }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/page body/)).not.toBeInTheDocument();
  });

  it("503 from /api/me: the gateway banner above the page, retry reloads me", async () => {
    const api = mockApi({ "GET /api/me": [err(503, "not_configured"), makeMeResponse()] });
    const { user } = renderWithProviders(
      <AppShell>
        <Body />
      </AppShell>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("The access gateway is unreachable");
    expect(screen.getByText("page body anonymous")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("page body alice@example.com")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(api.callsTo("GET /api/me")).toHaveLength(2);
  });

  describe("Log out link", () => {
    const LOGOUT = "https://team.example.com/cdn-cgi/access/logout";
    const withSession = (url: string) => ({
      "GET /api/me": makeMeResponse(),
      "GET /api/me/session": { logout_url: url },
    });
    afterEach(() => {
      vi.unstubAllGlobals();
    });
    const shell = (variant: "landing" | "admin" = "landing") => (
      <AppShell variant={variant}>
        <Body />
      </AppShell>
    );

    it("shows in the app bar with the exact href, plain navigation, on landing and admin", async () => {
      mockApi(withSession(LOGOUT));
      const first = renderWithProviders(shell());
      const link = await within(screen.getByRole("banner")).findByRole("link", { name: "Log out" });
      expect(link).toHaveAttribute("href", LOGOUT);
      first.unmount();
      mockApi(withSession(LOGOUT));
      renderWithProviders(shell("admin"), { path: "/admin/users" });
      expect(
        await within(screen.getByRole("banner")).findByRole("link", { name: "Log out" }),
      ).toHaveAttribute("href", LOGOUT);
    });

    it("is absent when logout_url is empty or the lookup fails", async () => {
      mockApi(withSession(""));
      const first = renderWithProviders(shell());
      await screen.findByText("alice@example.com");
      expect(screen.queryByRole("link", { name: "Log out" })).not.toBeInTheDocument();
      first.unmount();
      mockApi({ "GET /api/me": makeMeResponse() });
      renderWithProviders(shell());
      await screen.findByText("alice@example.com");
      expect(screen.queryByRole("link", { name: "Log out" })).not.toBeInTheDocument();
    });

    it("stays visible at a 390 px viewport", async () => {
      vi.stubGlobal("innerWidth", 390);
      mockApi(withSession(LOGOUT));
      renderWithProviders(shell("admin"), { path: "/admin/users" });
      expect(await screen.findByRole("link", { name: "Log out" })).toBeVisible();
    });

    it("is reachable with the keyboard", async () => {
      mockApi(withSession(LOGOUT));
      const { user } = renderWithProviders(shell());
      const link = await screen.findByRole("link", { name: "Log out" });
      await user.tab();
      expect(screen.getByRole("link", { name: "Hermes" })).toHaveFocus();
      await user.tab();
      expect(link).toHaveFocus();
    });
  });

  it("display menu sets the theme and density with the keyboard", async () => {
    mockApi({ "GET /api/me": makeMeResponse() });
    const { user } = renderWithProviders(
      <AppShell>
        <Body />
      </AppShell>,
    );
    screen.getByRole("button", { name: "Display settings" }).focus();
    await user.keyboard("{Enter}");
    const dark = await screen.findByRole("menuitemradio", { name: "Dark" });
    expect(dark).toHaveAttribute("aria-checked", "false");
    await user.click(dark);
    expect(document.documentElement).toHaveClass("wa-dark");
    expect(localStorage.getItem("hx.theme")).toBe("dark");
    await user.click(screen.getByRole("button", { name: "Display settings" }));
    expect(await screen.findByRole("menuitemradio", { name: "Dark" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    await user.click(screen.getByRole("menuitemradio", { name: "Comfortable" }));
    expect(localStorage.getItem("hx.density")).toBe("comfortable");
  });
});
