import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  makeChangesPreviewResponse,
  makeChangesResponse,
  makeDefaultRolesResponse,
  makePortalSyncResult,
  makePortalSyncStatus,
  makeRoleBody,
  makeRolesResponse,
  makeUserBody,
  makeUsersResponse,
} from "../../../test/fixtures";
import { mockApi, networkError, reply } from "../../../test/mockApi";
import { renderWithProviders } from "../../../test/render";
import UsersPage from "./index";

const PREVIEW = "POST /admin/api/changes:preview";
const APPLY = "POST /admin/api/changes";
const SYNC = "POST /admin/api/sync/entra";

function routes(extra = {}) {
  return {
    "GET /admin/api/users": makeUsersResponse({
      users: [
        makeUserBody({ groups: ["Household"] }),
        makeUserBody({ email: "bob@example.com", name: "Bob Example", roles: [], state: "disabled" }),
      ],
    }),
    "GET /admin/api/roles": makeRolesResponse({
      roles: [makeRoleBody({ id: "admin" }), makeRoleBody({ id: "household" })],
    }),
    "GET /admin/api/default-roles": makeDefaultRolesResponse(),
    "GET /admin/api/sync/status": makePortalSyncStatus(),
    [PREVIEW]: makeChangesPreviewResponse(),
    [APPLY]: makeChangesResponse(),
    [SYNC]: makePortalSyncResult({ synced: 2, skipped: [], failed: [] }),
    ...extra,
  };
}

type User = ReturnType<typeof renderWithProviders>["user"];
async function finish(user: User) {
  await user.type(await screen.findByRole("textbox", { name: /Reason/ }), "because");
  await user.click(screen.getByRole("button", { name: "Apply" }));
  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "Apply" })).toBeNull();
  });
}

describe("UsersPage", () => {
  it("shows loading, then the stacked table, default roles note and sync line", async () => {
    mockApi(routes());
    renderWithProviders(<UsersPage />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Users" });
    expect(table).toHaveAttribute("data-hx-stack");
    const rows = within(table).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("alice@example.com");
    expect(rows[1]).toHaveTextContent("Alice Example");
    expect(rows[1]).toHaveTextContent("active");
    expect(rows[1]).toHaveTextContent("household");
    expect(rows[1]).toHaveTextContent("Household");
    expect(rows[2]).toHaveTextContent("disabled");
    expect(screen.getByText("Default roles: household")).toBeVisible();
    expect(await screen.findByText(/Last synced/)).toBeVisible();
  });

  it("explains background sync when nothing has synced", async () => {
    mockApi(
      routes({
        "GET /admin/api/sync/status": makePortalSyncStatus({ last_ok_at: null, admin_session: false }),
      }),
    );
    renderWithProviders(<UsersPage />);
    expect(await screen.findByText("Background sync runs while an admin is signed in")).toBeVisible();
  });

  it("shows the empty state", async () => {
    mockApi(routes({ "GET /admin/api/users": makeUsersResponse({ users: [] }) }));
    renderWithProviders(<UsersPage />);
    expect(await screen.findByText("No users yet")).toBeVisible();
  });

  it("shows the error state for the failing kind", async () => {
    mockApi(
      routes({ "GET /admin/api/users": reply(403, { error: { code: "admin_required", message: "x" } }) }),
    );
    renderWithProviders(<UsersPage />);
    expect(await screen.findByText("Admins only")).toBeVisible();
  });

  it("shows the gateway banner on a network error", async () => {
    mockApi(routes({ "GET /admin/api/users": networkError() }));
    renderWithProviders(<UsersPage />);
    expect(await screen.findByRole("button", { name: /Try again/ })).toBeVisible();
  });

  it("filters by search and by state", async () => {
    mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />);
    const table = await screen.findByRole("table", { name: "Users" });
    await user.type(screen.getByRole("searchbox", { name: "Search users" }), "bob");
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    await user.clear(screen.getByRole("searchbox", { name: "Search users" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "State" }), "disabled");
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    expect(within(table).getByText("bob@example.com")).toBeVisible();
    await user.type(screen.getByRole("searchbox", { name: "Search users" }), "zzz");
    expect(screen.getByText("No users match")).toBeVisible();
  });

  it("opens the drawer from the row, and closes it (Back-friendly URL state)", async () => {
    mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: "Open alice@example.com" }));
    const drawer = await screen.findByRole("dialog", { name: "Alice Example" });
    expect(within(drawer).getByRole("list", { name: "Entra groups" })).toHaveTextContent("Household");
    await user.click(within(drawer).getByRole("button", { name: "Close" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Alice Example" })).toBeNull();
    });
  });

  it("opens the drawer from ?user=", async () => {
    mockApi(routes());
    renderWithProviders(<UsersPage />, { path: "/admin/users?user=bob@example.com" });
    expect(await screen.findByRole("dialog", { name: "Bob Example" })).toBeVisible();
  });

  it("adds a role from the keyboard through ChangeFlow", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />, { path: "/admin/users?user=alice@example.com" });
    const drawer = await screen.findByRole("dialog", { name: "Alice Example" });
    within(drawer).getByRole("combobox", { name: "Add role" }).focus();
    await user.keyboard("{ArrowDown}{ArrowDown}{Enter}");
    await user.tab();
    expect(within(drawer).getByRole("button", { name: "Add role" })).toHaveFocus();
    await user.keyboard("{Enter}");
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "assign_membership",
          member: { type: "Hermes::User", id: "alice@example.com" },
          parent: { type: "Hermes::Role", id: "admin" },
        },
      ],
    });
    await waitFor(() => {
      expect(api.callsTo("GET /admin/api/users")).toHaveLength(2);
    });
  });

  it("removes a role", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />, { path: "/admin/users?user=alice@example.com" });
    await user.click(await screen.findByRole("button", { name: "Remove role household" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "remove_membership",
          member: { type: "Hermes::User", id: "alice@example.com" },
          parent: { type: "Hermes::Role", id: "household" },
        },
      ],
    });
  });

  it("disables only after a confirm, and enables directly", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />, { path: "/admin/users?user=alice@example.com" });
    await user.click(await screen.findByRole("button", { name: "Disable" }));
    const confirm = screen.getByRole("dialog", { name: "Disable alice@example.com?" });
    expect(confirm).toHaveTextContent("lose all access");
    expect(api.callsTo(PREVIEW)).toHaveLength(0);
    await user.click(within(confirm).getByRole("button", { name: "Disable" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [{ op: "set_user_state", email: "alice@example.com", state: "disabled" }],
    });
  });

  it("enables a disabled user", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />, { path: "/admin/users?user=bob@example.com" });
    await user.click(await screen.findByRole("button", { name: "Enable" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [{ op: "set_user_state", email: "bob@example.com", state: "active" }],
    });
  });

  it("invites with email and optional name", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: "Invite" }));
    await user.type(screen.getByRole("textbox", { name: /Email/ }), "carol@example.com");
    await user.type(screen.getByRole("textbox", { name: /Name/ }), "Carol Example{Enter}");
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [{ op: "provision_user", email: "carol@example.com", name: "Carol Example" }],
    });
  });

  it("syncs one user's Entra groups and toasts the result", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<UsersPage />, { path: "/admin/users?user=alice@example.com" });
    await user.click(await screen.findByRole("button", { name: "Sync Entra groups" }));
    expect(await screen.findByText("Entra sync: 2 synced, 0 skipped, 0 failed.")).toBeVisible();
    expect(api.callsTo(SYNC)[0]?.body).toEqual({ emails: ["alice@example.com"] });
  });

  it("syncs everyone and shows the counts", async () => {
    const api = mockApi(routes({ [SYNC]: makePortalSyncResult({ synced: 3 }) }));
    const { user } = renderWithProviders(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: "Sync all from Entra" }));
    expect(await screen.findByText("Entra sync: 3 synced, 1 skipped, 0 failed.")).toBeVisible();
    expect(api.callsTo(SYNC)[0]?.body).toEqual({ emails: [] });
  });

  it("reports a failed sync", async () => {
    mockApi(routes({ [SYNC]: reply(502, { error: { code: "unavailable", message: "Entra is down." } }) }));
    const { user } = renderWithProviders(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: "Sync all from Entra" }));
    expect(await screen.findByText("Entra is down.")).toBeVisible();
  });
});
