import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import * as fixtures from "./fixtures";

const ROOTS = new Set(["AccessApiV1", "PortalBffV1"]);

function interfacesOf(file: string): string[] {
  const text = readFileSync(join(__dirname, "../api/generated", file), "utf8");
  return [...text.matchAll(/^export interface (\w+)/gm)]
    .map((m) => m[1] ?? "")
    .filter((name) => !ROOTS.has(name));
}

describe("fixtures", () => {
  const models = [...new Set([...interfacesOf("access.ts"), ...interfacesOf("portal.ts")])];

  it("finds the generated models", () => {
    expect(models).toContain("UserBody");
    expect(models).toContain("PortalSyncStatus");
  });

  it.each(models)("has a factory for %s", (model) => {
    const factory: unknown = (fixtures as Record<string, unknown>)[`make${model}`];
    expect(typeof factory).toBe("function");
    expect((factory as () => unknown)()).toBeTypeOf("object");
  });

  it("applies overrides", () => {
    expect(fixtures.makeUserBody({ email: fixtures.BOB }).email).toBe(fixtures.BOB);
  });

  it("uses only synthetic example.com addresses", () => {
    const text = JSON.stringify(
      Object.values(fixtures as Record<string, unknown>)
        .filter((v): v is () => unknown => typeof v === "function")
        .map((f) => f()),
    );
    for (const email of text.match(/[\w.+-]+@[\w.-]+/g) ?? []) expect(email).toMatch(/@example\.com$/);
  });
});
