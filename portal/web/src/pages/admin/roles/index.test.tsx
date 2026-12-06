import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  makeChangesPreviewResponse,
  makeChangesResponse,
  makeGroupBody,
  makeGroupsResponse,
  makeRoleBody,
  makeRolesResponse,
  makeUserBody,
  makeUsersResponse,
  ZERO_UUID,
} from "../../../test/fixtures";
import { mockApi, networkError, reply } from "../../../test/mockApi";
import { renderWithProviders } from "../../../test/render";
import RolesPage from "./index";

const PREVIEW = "POST /admin/api/changes:preview";
const APPLY = "POST /admin/api/changes";

function routes(extra = {}) {
  return {
    "GET /admin/api/roles": makeRolesResponse({
      roles: [
        makeRoleBody({ id: "admin", description: "Operators." }),
        makeRoleBody({ id: "household", parents: ["admin"] }),
        makeRoleBody({ id: "example-app-user", description: "App users.", owner: "app:example-app" }),
      ],
    }),
    "GET /admin/api/users": makeUsersResponse({
      users: [
        makeUserBody({ roles: ["household"] }),
        makeUserBody({ email: "bob@example.com", name: "Bob Example", roles: [] }),
      ],
    }),
    "GET /admin/api/groups": makeGroupsResponse({
      groups: [
        makeGroupBody({ parents: ["household"] }),
        makeGroupBody({ id: "local:kitchen", name: "kitchen", kind: "local", parents: [] }),
      ],
    }),
    [PREVIEW]: makeChangesPreviewResponse(),
    [APPLY]: makeChangesResponse(),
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

describe("RolesPage", () => {
  it("shows loading then the stacked table with owners", async () => {
    mockApi(routes());
    renderWithProviders(<RolesPage />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Roles" });
    expect(table).toHaveAttribute("data-hx-stack");
    const rows = within(table).getAllByRole("row");
    expect(rows[2]).toHaveTextContent("household");
    expect(rows[2]).toHaveTextContent("admin");
    expect(rows[3]).toHaveTextContent("owned by example-app");
  });

  it("shows the empty state", async () => {
    mockApi(routes({ "GET /admin/api/roles": makeRolesResponse({ roles: [] }) }));
    renderWithProviders(<RolesPage />);
    expect(await screen.findByText("No roles yet")).toBeVisible();
  });

  it("shows the error state for the failing kind", async () => {
    mockApi(
      routes({ "GET /admin/api/users": reply(403, { error: { code: "user_disabled", message: "x" } }) }),
    );
    renderWithProviders(<RolesPage />);
    expect(await screen.findByText("Your access is disabled")).toBeVisible();
  });

  it("shows the gateway banner on a network error", async () => {
    mockApi(routes({ "GET /admin/api/roles": networkError() }));
    renderWithProviders(<RolesPage />);
    expect(await screen.findByRole("button", { name: /Try again/ })).toBeVisible();
  });

  it("creates a role with the exact upsert op, from the keyboard", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<RolesPage />);
    await user.click(await screen.findByRole("button", { name: "New role" }));
    await user.type(screen.getByRole("textbox", { name: /Role id/ }), "guest");
    await user.type(screen.getByRole("textbox", { name: "Description" }), "Visitors.{Enter}");
    await finish(user);
    const ops = [
      {
        op: "upsert_entity",
        entity: { type: "Hermes::Role", id: "guest" },
        attrs: { description: "Visitors." },
      },
    ];
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({ ops });
    await waitFor(() => {
      expect(api.callsTo("GET /admin/api/roles")).toHaveLength(2);
    });
  });

  it("edits a description", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<RolesPage />);
    await user.click(await screen.findByRole("button", { name: "Edit household" }));
    const box = screen.getByRole("textbox", { name: "Description" });
    await user.clear(box);
    await user.type(box, "Family");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "upsert_entity",
          entity: { type: "Hermes::Role", id: "household" },
          attrs: { description: "Family" },
        },
      ],
    });
  });

  it("deletes a role with remove_entity", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<RolesPage />);
    await user.click(await screen.findByRole("button", { name: "Delete household" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [{ op: "remove_entity", entity: { type: "Hermes::Role", id: "household" } }],
    });
  });

  it("locks edit and delete of an app-owned role", async () => {
    mockApi(routes());
    renderWithProviders(<RolesPage />);
    expect(await screen.findByRole("button", { name: "Edit example-app-user" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete example-app-user" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete household" })).toBeEnabled();
  });

  it("opens the drawer from ?role= and closes it (URL driven)", async () => {
    mockApi(routes());
    const { user } = renderWithProviders(<RolesPage />, { path: "/admin/roles?role=household" });
    const drawer = await screen.findByRole("dialog", { name: "household" });
    const members = within(drawer).getByRole("list", { name: "Members" });
    expect(members).toHaveTextContent("alice@example.com");
    expect(members).toHaveTextContent("Household");
    expect(within(drawer).getByRole("list", { name: "Parent roles" })).toHaveTextContent("admin");
    await user.click(within(drawer).getByRole("button", { name: "Close" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "household" })).toBeNull();
    });
  });

  it("opens the drawer from a row", async () => {
    mockApi(routes());
    const { user } = renderWithProviders(<RolesPage />);
    await user.click(await screen.findByRole("button", { name: "Open admin" }));
    expect(await screen.findByRole("dialog", { name: "admin" })).toBeVisible();
  });

  it("adds a user member and removes a group member", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<RolesPage />, { path: "/admin/roles?role=household" });
    const drawer = await screen.findByRole("dialog", { name: "household" });
    await user.click(within(drawer).getByRole("combobox", { name: "Add member" }));
    await user.click(await screen.findByRole("option", { name: /Bob Example/ }));
    await user.click(within(drawer).getByRole("button", { name: "Add member" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "assign_membership",
          member: { type: "Hermes::User", id: "bob@example.com" },
          parent: { type: "Hermes::Role", id: "household" },
        },
      ],
    });
    await user.click(await screen.findByRole("button", { name: "Remove Household from household" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[1]?.body).toEqual({
      ops: [
        {
          op: "remove_membership",
          member: { type: "Hermes::Group", id: ZERO_UUID },
          parent: { type: "Hermes::Role", id: "household" },
        },
      ],
    });
  });

  it("nests a role under another and removes a parent", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<RolesPage />, { path: "/admin/roles?role=household" });
    const drawer = await screen.findByRole("dialog", { name: "household" });
    await user.click(within(drawer).getByRole("button", { name: "Remove parent admin" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "remove_membership",
          member: { type: "Hermes::Role", id: "household" },
          parent: { type: "Hermes::Role", id: "admin" },
        },
      ],
    });
    const again = await screen.findByRole("dialog", { name: "household" });
    expect(within(again).getByText(/cycle/)).toBeVisible();
    await user.click(within(again).getByRole("combobox", { name: "Add parent role" }));
    await user.click(await screen.findByRole("option", { name: /example-app-user/ }));
    await user.click(within(again).getByRole("button", { name: "Add parent" }));
    await finish(user);
    expect(api.callsTo(PREVIEW)[1]?.body).toEqual({
      ops: [
        {
          op: "assign_membership",
          member: { type: "Hermes::Role", id: "household" },
          parent: { type: "Hermes::Role", id: "example-app-user" },
        },
      ],
    });
  });

  it("lets members of an app-owned role change but locks its parents", async () => {
    mockApi(routes());
    renderWithProviders(<RolesPage />, { path: "/admin/roles?role=example-app-user" });
    const drawer = await screen.findByRole("dialog", { name: "example-app-user" });
    expect(within(drawer).getByRole("button", { name: "Add parent" })).toBeDisabled();
    expect(within(drawer).getByRole("combobox", { name: "Add member" })).toBeEnabled();
  });
});
