import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "./App";
import { makeMeResponse } from "./test/fixtures";
import { mockApi } from "./test/mockApi";
import { renderWithProviders } from "./test/render";

const ROUTES: [string, string][] = [
  ["/", "Your apps"],
  ["/admin/users", "Users"],
  ["/admin/roles", "Roles"],
  ["/admin/groups", "Groups"],
  ["/admin/default-roles", "Default roles"],
  ["/admin/grants", "Grants"],
  ["/admin/links", "Links"],
  ["/admin/apps", "Apps"],
  ["/admin/check", "Check access"],
  ["/admin/audit", "Audit"],
  ["/nope", "Page not found"],
  ["/admin/nope", "Page not found"],
];

describe("AppRoutes", () => {
  it.each(ROUTES)("%s renders exactly one h1: %s", async (path, title) => {
    mockApi({ "GET /api/me": makeMeResponse() });
    renderWithProviders(<AppRoutes />, { path });
    expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("redirects /admin to /admin/users", async () => {
    mockApi({ "GET /api/me": makeMeResponse() });
    renderWithProviders(<AppRoutes />, { path: "/admin" });
    expect(await screen.findByRole("heading", { level: 1, name: "Users" })).toBeInTheDocument();
  });

  it.each(ROUTES)("%s renders its page inside the shell main landmark", async (path, title) => {
    mockApi({ "GET /api/me": makeMeResponse() });
    renderWithProviders(<AppRoutes />, { path });
    const h1 = await screen.findByRole("heading", { level: 1, name: title });
    expect(within(screen.getByRole("main")).getByRole("heading", { level: 1 })).toBe(h1);
  });
});
