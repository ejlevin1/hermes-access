import { describe, expect, it } from "vitest";
import { buildLinkOp, draftFromLink, isHttpUrl, type LinkDraft } from "./link";
import { makeStoredLinkBody } from "../../../test/fixtures";

const draft = (o: Partial<LinkDraft> = {}): LinkDraft => ({
  id: "docs",
  title: "Docs",
  url: "https://example.com/docs",
  description: "",
  icon: "",
  position: "3",
  roles: [],
  ...o,
});

describe("isHttpUrl", () => {
  it.each([
    ["https://example.com/a", true],
    ["http://example.com", true],
    ["javascript:alert(1)", false],
    ["ftp://example.com", false],
    ["//example.com", false],
    ["example.com", false],
    ["", false],
  ])("%s -> %s", (url, ok) => {
    expect(isHttpUrl(url)).toBe(ok);
  });
});

describe("buildLinkOp", () => {
  it("builds an upsert with null icon and numeric position", () => {
    expect(buildLinkOp(draft())).toEqual({
      op: {
        op: "upsert_link",
        link: {
          id: "docs",
          title: "Docs",
          url: "https://example.com/docs",
          description: "",
          icon: null,
          position: 3,
          roles: [],
        },
      },
      errors: {},
    });
  });
  it("keeps icon url and roles", () => {
    const { op } = buildLinkOp(draft({ icon: "https://example.com/i.png", roles: ["household"] }));
    expect(op?.link).toMatchObject({ icon: "https://example.com/i.png", roles: ["household"] });
  });
  it("reports every problem and no op", () => {
    const r = buildLinkOp(
      draft({ id: " ", title: "", url: "javascript:alert(1)", icon: "ftp://x", position: "x" }),
    );
    expect(r.op).toBeNull();
    expect(Object.keys(r.errors).sort()).toEqual(["icon", "id", "position", "title", "url"]);
  });
});

describe("draftFromLink", () => {
  it("turns a stored link into form fields", () => {
    expect(draftFromLink(makeStoredLinkBody({ icon: null, position: 2 }))).toMatchObject({
      id: "example-app",
      icon: "",
      position: "2",
      roles: ["household"],
    });
  });
});
