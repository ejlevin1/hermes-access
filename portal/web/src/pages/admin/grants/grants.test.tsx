import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  makeChangesPreviewResponse,
  makeChangesResponse,
  makeGroupsResponse,
  makePoliciesResponse,
  makePolicyBody,
  makeRolesResponse,
  makeUsersResponse,
} from "../../../test/fixtures";
import { mockApi, networkError, reply } from "../../../test/mockApi";
import { renderWithProviders } from "../../../test/render";
import GrantsPage from "./index";

const POLICIES = "GET /admin/api/policies";
const PREVIEW = "POST /admin/api/changes:preview";
const APPLY = "POST /admin/api/changes";

const adminPolicy = makePolicyBody();
const appPolicy = makePolicyBody({
  id: "example-app-chat",
  owner: "app:example-app",
  text: 'permit (principal, action == Hermes::Action::"example-chat", resource);',
});

function routes(over: Record<string, unknown> = {}) {
  return {
    [POLICIES]: makePoliciesResponse({ policies: [adminPolicy, appPolicy] }),
    "GET /admin/api/users": makeUsersResponse(),
    "GET /admin/api/groups": makeGroupsResponse(),
    "GET /admin/api/roles": makeRolesResponse(),
    [PREVIEW]: makeChangesPreviewResponse(),
    [APPLY]: makeChangesResponse(),
    ...over,
  };
}

async function show(over: Record<string, unknown> = {}) {
  const api = mockApi(routes(over) as Parameters<typeof mockApi>[0]);
  const view = renderWithProviders(<GrantsPage />, { path: "/admin/grants" });
  return { api, ...view };
}

async function applyWithReason(user: ReturnType<typeof renderWithProviders>["user"], reason: string) {
  await user.type(await screen.findByRole("textbox", { name: /Reason/ }), reason);
  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Apply" })).toBeEnabled();
  });
  await user.click(screen.getByRole("button", { name: "Apply" }));
}

describe("Grants page states", () => {
  it("shows a loading state first", async () => {
    await show();
    expect(screen.getByText("Loading")).toBeInTheDocument();
    await screen.findByRole("table");
  });

  it("has exactly one h1", async () => {
    await show();
    await screen.findByRole("table");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("shows an empty state without policies", async () => {
    await show({ [POLICIES]: makePoliciesResponse({ policies: [] }) });
    expect(await screen.findByText("No grants yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New grant" })).toBeInTheDocument();
  });

  it("shows the admin-only page on 403 admin_required", async () => {
    await show({ [POLICIES]: reply(403, { error: { code: "admin_required", message: "no" } }) });
    expect(await screen.findByText("Admins only")).toBeInTheDocument();
  });

  it("shows the sign-in page on 401", async () => {
    await show({ [POLICIES]: reply(401, { error: { code: "unauthorized", message: "no" } }) });
    expect(await screen.findByText("Your sign-in expired")).toBeInTheDocument();
  });

  it("shows the gateway banner on a network error", async () => {
    await show({ [POLICIES]: networkError() });
    expect(await screen.findByText(/gateway/i)).toBeInTheDocument();
  });
});

describe("Grants table", () => {
  it("lists id, owner and an enabled switch per policy", async () => {
    await show();
    const table = await screen.findByRole("table");
    const row = within(table).getByRole("row", { name: /household-assistant/ });
    expect(within(row).getByText("admin")).toBeInTheDocument();
    expect(within(row).getByRole("switch", { name: "Enabled household-assistant" })).toBeChecked();
    const appRow = within(table).getByRole("row", { name: /example-app-chat/ });
    expect(within(appRow).getByText("owned by example-app")).toBeInTheDocument();
  });

  it("stacks on phones: the table opts in and every cell is labelled", async () => {
    await show();
    const table = await screen.findByRole("table");
    expect(table).toHaveAttribute("data-hx-stack");
    const row = within(table).getByRole("row", { name: /household-assistant/ });
    const labels = within(row)
      .getAllByRole("cell")
      .map((c) => c.getAttribute("data-label"));
    expect(labels).toEqual(["Id", "Owner", "Enabled", "Policy", "Actions"]);
  });

  it("shows the Cedar text in a monospace collapsible cell", async () => {
    const { user } = await show();
    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(screen.queryByText(adminPolicy.text)).not.toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: "Show Cedar household-assistant" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    const code = await screen.findByText(adminPolicy.text);
    expect(code.tagName).toBe("PRE");
    expect(screen.getByRole("button", { name: "Hide Cedar household-assistant" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("makes app-owned policies read-only except for the enabled switch", async () => {
    await show();
    const table = await screen.findByRole("table");
    const appRow = within(table).getByRole("row", { name: /example-app-chat/ });
    expect(within(appRow).getByRole("switch", { name: "Enabled example-app-chat" })).toBeEnabled();
    expect(within(appRow).getByRole("button", { name: "Delete example-app-chat" })).toBeDisabled();
  });
});

describe("Grants writes go through ChangeFlow", () => {
  it("toggles an app-owned policy with SetPolicyEnabledOp and reloads", async () => {
    const { api, user } = await show();
    await user.click(await screen.findByRole("switch", { name: "Enabled example-app-chat" }));
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [{ op: "set_policy_enabled", id: "example-app-chat", enabled: false }],
    });
    await applyWithReason(user, "Pause the app");
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
    expect(api.callsTo(APPLY)[0]?.body).toMatchObject({
      ops: [{ op: "set_policy_enabled", id: "example-app-chat", enabled: false }],
      reason: "Pause the app",
      expected_generation: 7,
    });
    await waitFor(() => {
      expect(api.callsTo(POLICIES).length).toBeGreaterThan(1);
    });
  });

  it("can be driven from the keyboard", async () => {
    const { api, user } = await show();
    const sw = await screen.findByRole("switch", { name: "Enabled household-assistant" });
    sw.focus();
    await user.keyboard(" ");
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [{ op: "set_policy_enabled", id: "household-assistant", enabled: false }],
    });
  });

  it("removes an admin policy with RemovePolicyOp", async () => {
    const { api, user } = await show();
    await user.click(await screen.findByRole("button", { name: "Delete household-assistant" }));
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [{ op: "remove_policy", id: "household-assistant" }],
    });
    await applyWithReason(user, "No longer needed");
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
  });
});

describe("New grant builder", () => {
  it("builds a GrantPolicyOp with a live plain-words summary", async () => {
    const { api, user } = await show();
    await user.click(await screen.findByRole("button", { name: "New grant" }));
    expect(screen.getByText("Choose who the grant is for.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Role" }));
    await user.click(screen.getByRole("combobox", { name: "Principal" }));
    await user.click(await screen.findByRole("option", { name: /household/ }));
    await user.type(screen.getByRole("combobox", { name: "Action" }), "chat");
    await user.click(screen.getByRole("button", { name: "Board" }));
    expect(screen.getByText("Allow role household to chat on any board")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Review grant" }));
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "grant_policy",
          effect: "permit",
          principal: { type: "Hermes::Role", id: "household" },
          action: "chat",
          resource_type: "Hermes::Board",
          resource: null,
        },
      ],
    });
  });

  it("supports forbid on a named profile with a policy id", async () => {
    const { api, user } = await show();
    await user.click(await screen.findByRole("button", { name: "New grant" }));
    await user.click(screen.getByRole("button", { name: "Forbid" }));
    await user.click(screen.getByRole("button", { name: "User" }));
    await user.click(screen.getByRole("combobox", { name: "Principal" }));
    await user.click(await screen.findByRole("option", { name: /bob@example.com/ }));
    await user.type(screen.getByRole("combobox", { name: "Action" }), "chat");
    await user.type(screen.getByRole("textbox", { name: /Resource id/ }), "assistant");
    await user.type(screen.getByRole("textbox", { name: /Policy id/ }), "no-bob");
    expect(screen.getByText("Deny user bob@example.com to chat on profile assistant")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Review grant" }));
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "grant_policy",
          effect: "forbid",
          principal: { type: "Hermes::User", id: "bob@example.com" },
          action: "chat",
          resource_type: "Hermes::Profile",
          resource: { type: "Hermes::Profile", id: "assistant" },
          id: "no-bob",
        },
      ],
    });
  });

  it("suggests the actions found in existing policy texts", async () => {
    const { user } = await show();
    await user.click(await screen.findByRole("button", { name: "New grant" }));
    await user.click(screen.getByRole("combobox", { name: "Action" }));
    expect(await screen.findByRole("option", { name: "example-chat" })).toBeInTheDocument();
  });

  it("keeps Review disabled until the grant is complete", async () => {
    const { user } = await show();
    await user.click(await screen.findByRole("button", { name: "New grant" }));
    expect(screen.getByRole("button", { name: "Review grant" })).toBeDisabled();
  });
});
