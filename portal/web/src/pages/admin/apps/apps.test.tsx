import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  makeAppBody,
  makeAppsResponse,
  makeErrorBody,
  mockApi,
  networkError,
  renderWithProviders,
  reply,
} from "../../../test";
import AppsPage from "./index";

const URL = "GET /admin/api/apps";

describe("AppsPage", () => {
  it("shows a loading state, then the table", async () => {
    mockApi({
      [URL]: makeAppsResponse({
        apps: [makeAppBody(), makeAppBody({ name: "other-app", namespace: "Other", manifest_v: 3 })],
      }),
    });
    renderWithProviders(<AppsPage />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading apps");
    const table = await screen.findByRole("table", { name: "Registered apps" });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(within(table).getByRole("columnheader", { name: "Manifest version" })).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: "example-app" })).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: "Other" })).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: "3" })).toBeInTheDocument();
    expect(table).toHaveAttribute("data-hx-stack");
    expect(within(table).getAllByRole("cell")[0]).toHaveAttribute("data-label");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("explains that apps register themselves when empty", async () => {
    mockApi({ [URL]: makeAppsResponse({ apps: [] }) });
    renderWithProviders(<AppsPage />);
    expect(await screen.findByText(/register themselves/i)).toBeInTheDocument();
  });

  it("renders the gateway banner when unreachable", async () => {
    mockApi({ [URL]: networkError() });
    renderWithProviders(<AppsPage />);
    expect(await screen.findByText(/gateway is unreachable/i)).toBeInTheDocument();
  });

  it("renders admin_required", async () => {
    mockApi({ [URL]: reply(403, makeErrorBody({ code: "admin_required", message: "no" })) });
    renderWithProviders(<AppsPage />);
    expect(await screen.findByText("Admins only")).toBeInTheDocument();
  });
});
