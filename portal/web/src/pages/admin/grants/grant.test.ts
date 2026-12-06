import { describe, expect, it } from "vitest";
import { makeEntityRefBody } from "../../../test/fixtures";
import { actionIds, buildGrantOp, summarize, type GrantDraft } from "./grant";

const draft = (o: Partial<GrantDraft> = {}): GrantDraft => ({
  effect: "permit",
  principal: makeEntityRefBody({ type: "Hermes::Role", id: "household" }),
  action: "chat",
  resourceType: "Hermes::Board",
  resourceId: "",
  policyId: "",
  ...o,
});

describe("actionIds", () => {
  it("collects every distinct action id from policy texts, sorted", () => {
    const texts = [
      'permit (principal, action == Hermes::Action::"chat", resource);',
      'forbid (principal, action in [Hermes::Action::"admin", Hermes::Action::"chat"], resource);',
      "permit (principal, action, resource);",
    ];
    expect(actionIds(texts)).toEqual(["admin", "chat"]);
  });
});

describe("summarize", () => {
  it("says allow ... on any board", () => {
    expect(summarize(draft())).toBe("Allow role household to chat on any board");
  });
  it("says deny ... on a named profile", () => {
    const d = draft({
      effect: "forbid",
      principal: makeEntityRefBody({ type: "Hermes::User", id: "bob@example.com" }),
      resourceType: "Hermes::Profile",
      resourceId: "assistant",
    });
    expect(summarize(d)).toBe("Deny user bob@example.com to chat on profile assistant");
  });
  it("asks for the missing pieces", () => {
    expect(summarize(draft({ principal: null }))).toBe("Choose who the grant is for.");
    expect(summarize(draft({ action: " " }))).toBe("Enter an action.");
  });
});

describe("buildGrantOp", () => {
  it("is null while incomplete", () => {
    expect(buildGrantOp(draft({ principal: null }))).toBeNull();
    expect(buildGrantOp(draft({ action: "" }))).toBeNull();
  });
  it("builds a grant for any resource with resource null and no id", () => {
    expect(buildGrantOp(draft())).toEqual({
      op: "grant_policy",
      effect: "permit",
      principal: { type: "Hermes::Role", id: "household" },
      action: "chat",
      resource_type: "Hermes::Board",
      resource: null,
    });
  });
  it("builds a grant for one resource with an id", () => {
    const op = buildGrantOp(draft({ effect: "forbid", resourceId: "ops", policyId: " no-ops " }));
    expect(op).toEqual({
      op: "grant_policy",
      effect: "forbid",
      principal: { type: "Hermes::Role", id: "household" },
      action: "chat",
      resource_type: "Hermes::Board",
      resource: { type: "Hermes::Board", id: "ops" },
      id: "no-ops",
    });
  });
});
