import { screen, within } from "@testing-library/react";
import { useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import {
  makeAuditEntryBody,
  makeAuditResponse,
  makeErrorBody,
  mockApi,
  networkError,
  renderWithProviders,
  reply,
} from "../../../test";
import AuditPage from "./index";

const URL = "GET /admin/api/audit";

function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.search}</output>;
}

function ui() {
  return (
    <>
      <AuditPage />
      <Where />
    </>
  );
}

describe("AuditPage", () => {
  it("loads, then shows the table with an expandable op list", async () => {
    const api = mockApi({
      [URL]: makeAuditResponse({
        entries: [
          makeAuditEntryBody({ ops: ["assign_membership bob", "remove_link x"] }),
          makeAuditEntryBody({ outcome: "rejected", reason: "Nope", actor_kind: "cli", actor_name: "ops" }),
        ],
      }),
    });
    renderWithProviders(ui());
    expect(screen.getByRole("progressbar", { name: "Loading audit" })).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Audit entries" });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(within(table).getByText("applied")).toBeInTheDocument();
    expect(within(table).getByText("rejected")).toBeInTheDocument();
    expect(within(table).getByText("Give Bob household access")).toBeInTheDocument();
    expect(within(table).getByText("2 ops")).toBeInTheDocument();
    expect(within(table).getByText("assign_membership bob")).toBeInTheDocument();
    expect(table).toHaveAttribute("data-hx-stack");
    expect(api.calls[0]?.query).toBe("?limit=200");
  });

  it("shows the empty state", async () => {
    mockApi({ [URL]: makeAuditResponse({ entries: [] }) });
    renderWithProviders(ui());
    expect(await screen.findByText("No audit entries")).toBeInTheDocument();
  });

  it("renders error kinds", async () => {
    mockApi({ [URL]: networkError() });
    const first = renderWithProviders(ui());
    expect(await screen.findByText(/gateway is unreachable/i)).toBeInTheDocument();
    first.unmount();
    mockApi({ [URL]: reply(403, makeErrorBody({ code: "admin_required", message: "no" })) });
    renderWithProviders(ui());
    expect(await screen.findByText("Admins only")).toBeInTheDocument();
  });

  it("round-trips the filters through the URL and the request", async () => {
    const api = mockApi({ [URL]: makeAuditResponse() });
    const { user } = renderWithProviders(ui(), { path: "/admin/audit?who=bob%40example.com&limit=50" });
    expect(screen.getByRole("textbox", { name: "Who" })).toHaveValue("bob@example.com");
    expect(screen.getByRole("combobox", { name: "Limit" })).toHaveValue("50");
    await screen.findByRole("table");
    expect(api.calls[0]?.query).toBe("?limit=50&who=bob%40example.com");

    await user.selectOptions(screen.getByRole("combobox", { name: "Limit" }), "500");
    await user.clear(screen.getByRole("textbox", { name: "Who" }));
    await user.type(screen.getByLabelText("Since"), "2026-01-02T03:04");
    await screen.findByRole("table");
    expect(screen.getByTestId("where")).toHaveTextContent("limit=500");
    expect(screen.getByTestId("where")).toHaveTextContent("since=2026-01-02T03%3A04");
    expect(screen.getByTestId("where")).not.toHaveTextContent("who=");
    const last = api.calls[api.calls.length - 1];
    expect(last?.query).toContain("limit=500");
    expect(last?.query).toContain("since=2026-01-02T03%3A04");
  });
});
