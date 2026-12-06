import { describe, expect, it } from "vitest";
import { mockApi, networkError, reply } from "../test/mockApi";
import { apiGet, apiPost, kindOf, type ApiErrorKind } from "./client";

// One row per entry of the "UI states by response" list (+ the fallbacks).
const KIND_TABLE: [number, string, ApiErrorKind][] = [
  [401, "jwt_invalid", "auth"],
  [401, "token_invalid", "auth"],
  [403, "user_disabled", "disabled"],
  [403, "admin_required", "admin_required"],
  [409, "owned", "owned"],
  [409, "generation_moved", "generation_moved"],
  [422, "validation", "validation"],
  [422, "op_not_allowed", "validation"],
  [429, "rate_limited", "rate_limited"],
  [502, "gateway_unreachable", "unavailable"],
  [502, "gateway_error", "unavailable"],
  [503, "not_configured", "unavailable"],
  [503, "auth_unavailable", "unavailable"],
  [0, "network", "unavailable"],
  [404, "not_found", "not_found"],
  [409, "conflict", "other"],
  [403, "forbidden", "other"],
  [400, "bad_request", "other"],
  [500, "internal", "other"],
];

describe("kindOf", () => {
  it.each(KIND_TABLE)("maps %i %s to %s", (status, code, kind) => {
    expect(kindOf(status, code)).toBe(kind);
  });
});

describe("apiGet", () => {
  it("returns the JSON body on 2xx", async () => {
    mockApi({ "GET /api/me": { email: "alice@example.com", state: "active" } });
    const result = await apiGet<{ email: string }>("/api/me");
    expect(result).toEqual({ ok: true, data: { email: "alice@example.com", state: "active" } });
  });

  it.each(KIND_TABLE.filter(([status]) => status > 0))(
    "maps an error reply %i %s to kind %s with its message",
    async (status, code, kind) => {
      mockApi({ "GET /api/me": reply(status, { error: { code, message: `msg ${code}` } }) });
      const result = await apiGet("/api/me");
      expect(result).toEqual({ ok: false, kind, status, code, message: `msg ${code}` });
    },
  );

  it("maps a network failure to unavailable", async () => {
    mockApi({ "GET /api/me": networkError() });
    const result = await apiGet("/api/me");
    expect(result).toMatchObject({ ok: false, kind: "unavailable", status: 0, code: "network" });
  });

  it("maps a non-JSON error body to a generic code by status", async () => {
    mockApi({ "GET /api/me": reply(502, "<html>bad gateway</html>") });
    const result = await apiGet("/api/me");
    expect(result).toMatchObject({ ok: false, kind: "unavailable", status: 502, code: "http_502" });
  });

  it("treats an unparseable 2xx body as an error", async () => {
    mockApi({ "GET /api/me": reply(200, "not json") });
    const result = await apiGet("/api/me");
    expect(result).toMatchObject({ ok: false, kind: "other", status: 200, code: "bad_response" });
  });

  it("sends same-origin credentials and asks for JSON", async () => {
    const api = mockApi({ "GET /admin/api/users": { users: [] } });
    await apiGet("/admin/api/users");
    expect(api.calls[0]).toMatchObject({ method: "GET", path: "/admin/api/users" });
    expect(api.calls[0]?.headers.get("accept")).toBe("application/json");
    expect(api.calls[0]?.credentials).toBe("same-origin");
  });
});

describe("apiPost", () => {
  it("sends the body as JSON and returns the reply", async () => {
    const api = mockApi({ "POST /admin/api/check": { allow: true, generation: 3 } });
    const result = await apiPost<{ allow: boolean }>("/admin/api/check", { email: "alice@example.com" });
    expect(result).toEqual({ ok: true, data: { allow: true, generation: 3 } });
    expect(api.calls[0]?.body).toEqual({ email: "alice@example.com" });
    expect(api.calls[0]?.headers.get("content-type")).toBe("application/json");
  });

  it("maps a 409 owned reply", async () => {
    mockApi({
      "POST /admin/api/changes": reply(409, {
        error: { code: "owned", message: "owned by app:example-app" },
      }),
    });
    const result = await apiPost("/admin/api/changes", { ops: [] });
    expect(result).toMatchObject({
      ok: false,
      kind: "owned",
      status: 409,
      message: "owned by app:example-app",
    });
  });
});
