import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  ALICE,
  BOB,
  makeCheckResponse,
  makeErrorBody,
  makeUsersResponse,
  mockApi,
  renderWithProviders,
  reply,
} from "../../../test";
import CheckPage from "./index";

const CHECK = "POST /admin/api/check";
const USERS = "GET /admin/api/users";

async function fill(user: ReturnType<typeof renderWithProviders>["user"]) {
  await user.type(screen.getByRole("combobox", { name: /email/i }), ALICE);
  await user.type(screen.getByRole("textbox", { name: /^action/i }), "profile.view");
  await user.type(screen.getByRole("textbox", { name: /resource id/i }), "assistant");
}

describe("CheckPage", () => {
  it("has one h1 and a disabled submit until the form is complete", async () => {
    mockApi({ [USERS]: makeUsersResponse() });
    renderWithProviders(<CheckPage />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Check access" })).toBeDisabled();
  });

  it("suggests users", async () => {
    mockApi({ [USERS]: makeUsersResponse() });
    const { user } = renderWithProviders(<CheckPage />);
    await user.click(screen.getByRole("combobox", { name: /email/i }));
    expect(await screen.findByRole("option", { name: BOB })).toBeInTheDocument();
  });

  it("sends the exact body and renders Allowed with policy links", async () => {
    const api = mockApi({
      [USERS]: makeUsersResponse(),
      [CHECK]: makeCheckResponse({ allow: true, policy_ids: ["household-assistant"] }),
    });
    const { user } = renderWithProviders(<CheckPage />);
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Check access" }));
    const region = screen.getByRole("region", { name: "Check result" });
    expect(await within(region).findByRole("heading", { name: "Allowed" })).toBeInTheDocument();
    expect(region).toHaveAttribute("aria-live", "polite");
    expect(within(region).getByRole("link", { name: "household-assistant" })).toHaveAttribute(
      "href",
      "/admin/grants",
    );
    expect(api.callsTo(CHECK)[0]?.body).toEqual({
      email: ALICE,
      action: "profile.view",
      resource: { type: "Hermes::Profile", id: "assistant" },
      context: {},
      groups: null,
    });
  });

  it("sends a Board resource and groups", async () => {
    const api = mockApi({ [USERS]: makeUsersResponse(), [CHECK]: makeCheckResponse() });
    const { user } = renderWithProviders(<CheckPage />);
    await fill(user);
    await user.selectOptions(screen.getByRole("combobox", { name: /resource type/i }), "Board");
    await user.type(screen.getByRole("textbox", { name: /groups/i }), "eng, ops ,");
    await user.click(screen.getByRole("button", { name: "Check access" }));
    await screen.findByRole("heading", { name: "Allowed" });
    expect(api.callsTo(CHECK)[0]?.body).toMatchObject({
      resource: { type: "Hermes::Board", id: "assistant" },
      groups: ["eng", "ops"],
    });
  });

  it("renders Denied with errors", async () => {
    mockApi({
      [USERS]: makeUsersResponse(),
      [CHECK]: makeCheckResponse({ allow: false, policy_ids: [], errors: ["bad context"] }),
    });
    const { user } = renderWithProviders(<CheckPage />);
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Check access" }));
    expect(await screen.findByRole("heading", { name: "Denied" })).toBeInTheDocument();
    expect(screen.getByText("bad context")).toBeInTheDocument();
    expect(screen.getByText(/no policy decided/i)).toBeInTheDocument();
  });

  it("renders the 422 message", async () => {
    mockApi({
      [USERS]: makeUsersResponse(),
      [CHECK]: reply(422, makeErrorBody({ code: "validation", message: "action: unknown action" })),
    });
    const { user } = renderWithProviders(<CheckPage />);
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Check access" }));
    expect(await screen.findByText("action: unknown action")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Allowed" })).toBeNull();
  });

  it("works from the keyboard", async () => {
    const api = mockApi({ [USERS]: makeUsersResponse(), [CHECK]: makeCheckResponse() });
    const { user } = renderWithProviders(<CheckPage />);
    await user.tab();
    expect(screen.getByRole("combobox", { name: /email/i })).toHaveFocus();
    await user.keyboard(ALICE);
    await user.tab();
    expect(screen.getByRole("textbox", { name: /^action/i })).toHaveFocus();
    await user.keyboard("profile.view");
    await user.tab();
    expect(screen.getByRole("combobox", { name: /resource type/i })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("textbox", { name: /resource id/i })).toHaveFocus();
    await user.keyboard("assistant{Enter}");
    expect(await screen.findByRole("heading", { name: "Allowed" })).toBeInTheDocument();
    expect(api.callsTo(CHECK)).toHaveLength(1);
  });
});
