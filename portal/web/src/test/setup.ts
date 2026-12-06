// Vitest setup: jest-dom matchers, a CSP nonce meta (as the BFF serves it) and DOM cleanup between tests.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeAll } from "vitest";

beforeAll(() => {
  if (!document.querySelector('meta[name="csp-nonce"]')) {
    const meta = document.createElement("meta");
    meta.name = "csp-nonce";
    meta.content = "test-nonce";
    document.head.append(meta);
  }
});

afterEach(() => {
  cleanup();
  localStorage.clear();
});
