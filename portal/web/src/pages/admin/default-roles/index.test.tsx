import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  makeChangesPreviewResponse,
  makeChangesResponse,
  makeDefaultRolesResponse,
  makeRoleBody,
  makeRolesResponse,
  makeUserBody,
  makeUsersResponse,
} from "../../../test/fixtures";
import { mockApi, networkError, reply } from "../../../test/mockApi";
import { renderWithProviders } from "../../../test/render";
import DefaultRolesPage from "./index";

const PREVIEW = "POST /admin/api/changes:preview";
const APPLY = "POST /admin/api/changes";

function routes(extra = {}) {
  return {
    "GET /admin/api/default-roles": makeDefaultRolesResponse(),
    "GET /admin/api/roles": makeRolesResponse({
      roles: [makeRoleBody({ id: "admin" }), makeRoleBody({ id: "household" })],
    }),
    "GET /admin/api/users": makeUsersResponse({
      users: [
        makeUserBody(),
        makeUserBody({ email: "bob@example.com" }),
        makeUserBody({ email: "off@example.com", state: "disabled" }),
      ],
    }),
    [PREVIEW]: makeChangesPreviewResponse(),
    [APPLY]: makeChangesResponse(),
    ...extra,
  };
}

async function finish(user: ReturnType<typeof renderWithProviders>["user"]) {
  await user.type(await screen.findByRole("textbox", { name: /Reason/ }), "because");
  await user.click(screen.getByRole("button", { name: "Apply" }));
}

describe("DefaultRolesPage", () => {
  it("shows loading, then the list and the explainer", async () => {
    mockApi(routes());
    renderWithProviders(<DefaultRolesPage />);
    expect(screen.getByRole("heading", { level: 1, name: "Default roles" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(await screen.findByText(/Added once when a person first signs in/)).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Default roles" })).getByText("household")).toBeVisible();
  });

  it("shows the empty list", async () => {
    mockApi(routes({ "GET /admin/api/default-roles": makeDefaultRolesResponse({ roles: [] }) }));
    renderWithProviders(<DefaultRolesPage />);
    expect(await screen.findByText("No default roles.")).toBeVisible();
  });

  it("shows the error state for the failing kind", async () => {
    mockApi(
      routes({ "GET /admin/api/roles": reply(403, { error: { code: "admin_required", message: "no" } }) }),
    );
    renderWithProviders(<DefaultRolesPage />);
    expect(await screen.findByText("Admins only")).toBeVisible();
  });

  it("shows the gateway banner on a network error", async () => {
    mockApi(routes({ "GET /admin/api/roles": networkError() }));
    renderWithProviders(<DefaultRolesPage />);
    expect(await screen.findByRole("button", { name: /Try again/ })).toBeVisible();
  });

  it("saves the edited list as set_default_roles through ChangeFlow, then reloads", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<DefaultRolesPage />);
    expect(await screen.findByRole("button", { name: "Save" })).toBeDisabled();
    await user.click(screen.getByRole("combobox", { name: "Add a role" }));
    await user.click(await screen.findByRole("option", { name: /admin/ }));
    await user.click(screen.getByRole("button", { name: "Remove household" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await finish(user);
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
    const ops = [{ op: "set_default_roles", roles: ["admin"] }];
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({ ops });
    expect(api.callsTo(APPLY)[0]?.body).toMatchObject({ ops, reason: "because" });
    await waitFor(() => {
      expect(api.callsTo("GET /admin/api/default-roles")).toHaveLength(2);
    });
  });

  it("applies to all users behind a confirm that names the non-disabled count", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<DefaultRolesPage />);
    await user.click(await screen.findByRole("button", { name: "Apply to all users" }));
    const confirm = screen.getByRole("dialog", { name: "Apply default roles to all users?" });
    expect(confirm).toHaveTextContent("2 users");
    expect(api.callsTo(PREVIEW)).toHaveLength(0);
    await user.click(within(confirm).getByRole("button", { name: "Continue" }));
    await finish(user);
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({ ops: [{ op: "apply_default_roles_to_all" }] });
  });

  it("adds a role from the keyboard", async () => {
    mockApi(routes());
    const { user } = renderWithProviders(<DefaultRolesPage />);
    await screen.findByText(/Added once/);
    screen.getByRole("combobox", { name: "Add a role" }).focus();
    await user.keyboard("{ArrowDown}{ArrowDown}{Enter}");
    expect(screen.getByRole("button", { name: "Remove admin" })).toBeVisible();
  });
});
