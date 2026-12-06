import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { mockApi, networkError, reply } from "../test/mockApi";
import {
  makeAssignMembershipOp,
  makeChangesPreviewResponse,
  makeChangesResponse,
  makeImpactBody,
  makeImpactEntryBody,
  makeIssueBody,
  makePolicyTestBody,
} from "../test/fixtures";
import { Providers, renderWithProviders } from "../test/render";
import { ChangeFlow, type ChangeOps } from "./ChangeFlow";

const PREVIEW = "POST /admin/api/changes:preview";
const APPLY = "POST /admin/api/changes";
const OPS: ChangeOps = [makeAssignMembershipOp()];

function setup(onApplied = vi.fn(), onClose = vi.fn()) {
  const view = renderWithProviders(
    <ChangeFlow title="Add Bob to household" ops={OPS} open onClose={onClose} onApplied={onApplied} />,
  );
  return { ...view, onApplied, onClose };
}

const err = (status: number, code: string, message: string) => reply(status, { error: { code, message } });

describe("ChangeFlow", () => {
  it("previews the ops and shows the impact", async () => {
    const api = mockApi({
      [PREVIEW]: makeChangesPreviewResponse({
        impact: makeImpactBody({
          gained: [makeImpactEntryBody()],
          lost: [
            makeImpactEntryBody({
              principal: "alice@example.com",
              action: "admin",
              before: true,
              after: false,
            }),
          ],
        }),
      }),
    });
    setup();
    expect(screen.getByRole("dialog", { name: "Add Bob to household" })).toBeInTheDocument();
    const gained = await screen.findByRole("list", { name: "Gains access" });
    expect(gained).toHaveTextContent("bob@example.com");
    expect(gained).toHaveTextContent("chat");
    expect(gained).toHaveTextContent("Profile assistant");
    expect(screen.getByRole("list", { name: "Loses access" })).toHaveTextContent("alice@example.com");
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({ ops: OPS });
  });

  it("requires a reason, then applies with the previewed generation", async () => {
    const api = mockApi({
      [PREVIEW]: makeChangesPreviewResponse({ generation: 41 }),
      [APPLY]: makeChangesResponse({ generation: 42 }),
    });
    const { user, onApplied, onClose } = setup();
    const apply = await screen.findByRole("button", { name: "Apply" });
    await user.click(apply);
    expect(screen.getByRole("textbox", { name: /Reason/ })).toHaveAccessibleDescription(
      /A reason is required/,
    );
    expect(api.callsTo(APPLY)).toHaveLength(0);

    await user.type(screen.getByRole("textbox", { name: /Reason/ }), "Bob moved in");
    await user.click(apply);
    await waitFor(() => {
      expect(onApplied).toHaveBeenCalledWith(makeChangesResponse({ generation: 42 }));
    });
    expect(onClose).toHaveBeenCalled();
    expect(api.callsTo(APPLY)[0]?.body).toEqual({
      ops: OPS,
      reason: "Bob moved in",
      expected_generation: 41,
    });
  });

  it("blocks Apply on an ownership issue", async () => {
    mockApi({
      [PREVIEW]: makeChangesPreviewResponse({
        ownership: [makeIssueBody({ code: "owned", message: "Role household is owned by app:example-app." })],
      }),
    });
    setup();
    expect(await screen.findByRole("note", { name: "Locked" })).toHaveTextContent(
      "Role household is owned by app:example-app.",
    );
    expect(screen.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  it("blocks Apply on validation issues and failing tests", async () => {
    mockApi({
      [PREVIEW]: makeChangesPreviewResponse({
        valid: false,
        validation: [makeIssueBody({ message: "Role household does not exist." })],
        tests: [makePolicyTestBody({ name: "household can chat", passed: false })],
      }),
    });
    setup();
    const issues = await screen.findByRole("list", { name: "Problems" });
    expect(issues).toHaveTextContent("Role household does not exist.");
    expect(issues).toHaveTextContent("household can chat");
    expect(screen.getByRole("button", { name: "Apply" })).toBeDisabled();
  });

  it("re-previews on generation_moved and keeps the reason", async () => {
    const api = mockApi({
      [PREVIEW]: [
        makeChangesPreviewResponse({ generation: 41 }),
        makeChangesPreviewResponse({ generation: 43 }),
      ],
      [APPLY]: [err(409, "generation_moved", "Generation moved."), makeChangesResponse()],
    });
    const { user, onApplied } = setup();
    await user.type(await screen.findByRole("textbox", { name: /Reason/ }), "Bob moved in");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByText(/changed since the preview/)).toBeInTheDocument();
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(2);
    });
    expect(screen.getByRole("textbox", { name: /Reason/ })).toHaveValue("Bob moved in");
    expect(onApplied).not.toHaveBeenCalled();

    await user.click(await screen.findByRole("button", { name: "Apply" }));
    await waitFor(() => {
      expect(onApplied).toHaveBeenCalled();
    });
    expect(api.callsTo(APPLY)[1]?.body).toMatchObject({ reason: "Bob moved in", expected_generation: 43 });
  });

  it("shows the LockedNotice on a 409 owned apply", async () => {
    mockApi({
      [PREVIEW]: makeChangesPreviewResponse(),
      [APPLY]: err(409, "owned", "Link example-app is owned by app:example-app."),
    });
    const { user, onApplied } = setup();
    await user.type(await screen.findByRole("textbox", { name: /Reason/ }), "tidy up");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("note", { name: "Locked" })).toHaveTextContent(
      "Link example-app is owned by app:example-app.",
    );
    expect(screen.getByRole("button", { name: "Apply" })).toBeDisabled();
    expect(onApplied).not.toHaveBeenCalled();
  });

  it.each([
    [422, "validation", "Reason must not be empty.", "Reason must not be empty."],
    [429, "rate_limited", "slow", "Too many requests, try again in a minute"],
    [503, "not_configured", "x", "The access gateway is unreachable"],
  ])("shows the %i %s apply error", async (status, code, message, shown) => {
    mockApi({ [PREVIEW]: makeChangesPreviewResponse(), [APPLY]: err(status, code, message) });
    const { user } = setup();
    await user.type(await screen.findByRole("textbox", { name: /Reason/ }), "r");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(shown);
  });

  it("shows a preview failure with a retry", async () => {
    const api = mockApi({ [PREVIEW]: [networkError(), makeChangesPreviewResponse()] });
    const { user } = setup();
    expect(await screen.findByRole("alert")).toHaveTextContent("The access gateway is unreachable");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("list", { name: "Gains access" })).toBeInTheDocument();
    expect(api.callsTo(PREVIEW)).toHaveLength(2);
  });

  it("announces the preview in a live region", async () => {
    mockApi({ [PREVIEW]: makeChangesPreviewResponse() });
    setup();
    await waitFor(() => {
      expect(screen.getByTestId("changeflow-live")).toHaveTextContent(
        "Preview ready: 1 gains access, 0 lose access.",
      );
    });
    expect(screen.getByTestId("changeflow-live")).toHaveAttribute("aria-live", "polite");
  });

  it("works keyboard-only: reason, Apply via Tab + Enter", async () => {
    mockApi({ [PREVIEW]: makeChangesPreviewResponse(), [APPLY]: makeChangesResponse() });
    const { user, onApplied } = setup();
    const reason = await screen.findByRole("textbox", { name: /Reason/ });
    await waitFor(() => {
      expect(reason).toHaveFocus();
    });
    await user.keyboard("Bob moved in");
    await user.tab();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "Apply" })).toHaveFocus();
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(onApplied).toHaveBeenCalled();
    });
  });

  it("Escape and Cancel close without applying", async () => {
    const api = mockApi({ [PREVIEW]: makeChangesPreviewResponse() });
    const { user, onClose } = setup();
    await screen.findByRole("button", { name: "Apply" });
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalledTimes(2);
    expect(api.callsTo(APPLY)).toHaveLength(0);
  });

  it("does not re-preview when the parent re-renders with equal ops", async () => {
    const api = mockApi({ [PREVIEW]: makeChangesPreviewResponse() });
    const props = { title: "t", open: true, onClose: () => undefined, onApplied: () => undefined };
    const { rerender } = renderWithProviders(<ChangeFlow {...props} ops={[makeAssignMembershipOp()]} />);
    await screen.findByRole("list", { name: "Gains access" });
    rerender(
      <Providers>
        <ChangeFlow {...props} ops={[makeAssignMembershipOp()]} />
      </Providers>,
    );
    await screen.findByRole("list", { name: "Gains access" });
    expect(api.callsTo(PREVIEW)).toHaveLength(1);
  });

  it("does not preview while closed", () => {
    const api = mockApi({});
    renderWithProviders(
      <ChangeFlow title="t" ops={OPS} open={false} onClose={() => undefined} onApplied={() => undefined} />,
    );
    expect(api.calls).toHaveLength(0);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
