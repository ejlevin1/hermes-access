import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  makeChangesPreviewResponse,
  makeChangesResponse,
  makeGroupBody,
  makeGroupsResponse,
  makeRoleBody,
  makeRolesResponse,
  ZERO_UUID,
} from "../../../test/fixtures";
import { mockApi, networkError, reply } from "../../../test/mockApi";
import { renderWithProviders } from "../../../test/render";
import GroupsPage from "./index";

const PREVIEW = "POST /admin/api/changes:preview";
const APPLY = "POST /admin/api/changes";
const LOCAL = makeGroupBody({
  id: "local:kitchen",
  kind: "local",
  name: "kitchen",
  owner: "admin",
  parents: [],
});

function routes(extra = {}) {
  return {
    "GET /admin/api/groups": makeGroupsResponse({
      groups: [makeGroupBody({ parents: ["household"] }), LOCAL],
    }),
    "GET /admin/api/roles": makeRolesResponse({
      roles: [makeRoleBody({ id: "admin" }), makeRoleBody({ id: "household" })],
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

describe("GroupsPage", () => {
  it("shows loading then the stacked table", async () => {
    mockApi(routes());
    renderWithProviders(<GroupsPage />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Groups" });
    expect(table).toHaveAttribute("data-hx-stack");
    const rows = within(table).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Household");
    expect(rows[1]).toHaveTextContent("entra");
    expect(rows[1]).toHaveTextContent(ZERO_UUID);
    expect(rows[1]).toHaveTextContent("household");
    expect(rows[1]).toHaveTextContent("entra sync");
    expect(rows[2]).toHaveTextContent("local");
    expect(rows[2]).toHaveTextContent("—");
    expect(within(rows[1] as HTMLElement).getAllByRole("cell")[0]).toHaveAttribute("data-label", "Name");
  });

  it("shows the empty state", async () => {
    mockApi(routes({ "GET /admin/api/groups": makeGroupsResponse({ groups: [] }) }));
    renderWithProviders(<GroupsPage />);
    expect(await screen.findByText("No groups yet")).toBeVisible();
  });

  it("shows the error state for the failing kind", async () => {
    mockApi(
      routes({ "GET /admin/api/groups": reply(401, { error: { code: "unauthorized", message: "x" } }) }),
    );
    renderWithProviders(<GroupsPage />);
    expect(await screen.findByText("Your sign-in expired")).toBeVisible();
  });

  it("shows the gateway banner on a network error", async () => {
    mockApi(routes({ "GET /admin/api/groups": networkError() }));
    renderWithProviders(<GroupsPage />);
    expect(await screen.findByRole("button", { name: /Try again/ })).toBeVisible();
  });

  it("maps a group to a role through ChangeFlow and reloads", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<GroupsPage />);
    await user.click(await screen.findByRole("button", { name: "Map kitchen to a role" }));
    await user.click(screen.getByRole("combobox", { name: /Role/ }));
    await user.click(await screen.findByRole("option", { name: /admin/ }));
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await finish(user);
    const ops = [
      {
        op: "assign_membership",
        member: { type: "Hermes::Group", id: "local:kitchen" },
        parent: { type: "Hermes::Role", id: "admin" },
      },
    ];
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({ ops });
    await waitFor(() => {
      expect(api.callsTo("GET /admin/api/groups")).toHaveLength(2);
    });
  });

  it("unmaps a role with remove_membership", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<GroupsPage />);
    await user.click(await screen.findByRole("button", { name: "Unmap household from Household" }));
    await finish(user);
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "remove_membership",
          member: { type: "Hermes::Group", id: ZERO_UUID },
          parent: { type: "Hermes::Role", id: "household" },
        },
      ],
    });
  });

  it("creates a local group, typing and submitting with the keyboard", async () => {
    const api = mockApi(routes());
    const { user } = renderWithProviders(<GroupsPage />);
    await user.click(await screen.findByRole("button", { name: "New local group" }));
    await user.type(screen.getByRole("textbox", { name: /Group name/ }), "pantry{Enter}");
    await finish(user);
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "upsert_entity",
          entity: { type: "Hermes::Group", id: "local:pantry" },
          attrs: { kind: "local", name: "pantry" },
        },
      ],
    });
  });

  it("still allows mapping an app-owned group, and shows its owner", async () => {
    mockApi(
      routes({
        "GET /admin/api/groups": makeGroupsResponse({
          groups: [makeGroupBody({ owner: "app:example-app" })],
        }),
      }),
    );
    renderWithProviders(<GroupsPage />);
    expect(await screen.findByText("owned by example-app")).toBeVisible();
    expect(screen.getByRole("button", { name: "Map Household to a role" })).toBeEnabled();
  });
});
