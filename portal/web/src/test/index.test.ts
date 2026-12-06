import { describe, expect, it } from "vitest";

import * as testkit from "./index";

describe("src/test barrel", () => {
  it("re-exports renderWithProviders, mockApi and the fixtures", () => {
    expect(typeof testkit.renderWithProviders).toBe("function");
    expect(typeof testkit.mockApi).toBe("function");
    expect(typeof testkit.reply).toBe("function");
    expect(typeof testkit.makeUserBody).toBe("function");
    expect(testkit.ALICE).toBe("alice@example.com");
  });
});
