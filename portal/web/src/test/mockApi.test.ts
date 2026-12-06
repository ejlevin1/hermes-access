import { describe, expect, it } from "vitest";
import { mockApi, networkError, reply } from "./mockApi";

async function getJson(path: string, init?: RequestInit) {
  const res = await fetch(path, init);
  return { status: res.status, body: (await res.json()) as unknown };
}

describe("mockApi", () => {
  it("answers a plain body with 200 JSON", async () => {
    mockApi({ "GET /api/me": { email: "alice@example.com" } });
    expect(await getJson("/api/me")).toEqual({ status: 200, body: { email: "alice@example.com" } });
  });

  it("answers reply() with its status", async () => {
    mockApi({ "GET /api/me": reply(401, { error: { code: "jwt_invalid", message: "expired" } }) });
    expect((await getJson("/api/me")).status).toBe(401);
  });

  it("walks an array of replies in order and repeats the last one", async () => {
    mockApi({ "GET /api/me": [reply(503, { error: { code: "x", message: "y" } }), { ok: 1 }] });
    expect((await getJson("/api/me")).status).toBe(503);
    expect((await getJson("/api/me")).status).toBe(200);
    expect((await getJson("/api/me")).status).toBe(200);
  });

  it("calls a handler with the parsed request body", async () => {
    mockApi({ "POST /admin/api/check": (req) => ({ echoed: req.body }) });
    const res = await getJson("/admin/api/check", { method: "POST", body: JSON.stringify({ a: 1 }) });
    expect(res.body).toEqual({ echoed: { a: 1 } });
  });

  it("prefers an exact path-with-query match and falls back to the bare path", async () => {
    mockApi({
      "GET /admin/api/audit?limit=5": { entries: ["five"] },
      "GET /admin/api/audit": { entries: [] },
    });
    expect((await getJson("/admin/api/audit?limit=5")).body).toEqual({ entries: ["five"] });
    expect((await getJson("/admin/api/audit?limit=9")).body).toEqual({ entries: [] });
  });

  it("answers unmatched routes 404 not_found and records them", async () => {
    const api = mockApi({});
    const res = await getJson("/admin/api/nope");
    expect(res).toEqual({
      status: 404,
      body: { error: { code: "not_found", message: "mockApi: no route GET /admin/api/nope" } },
    });
    expect(api.unmatched).toEqual(["GET /admin/api/nope"]);
  });

  it("rejects like fetch on networkError()", async () => {
    mockApi({ "GET /api/me": networkError() });
    await expect(fetch("/api/me")).rejects.toThrow(TypeError);
  });

  it("records calls with method, path, query and body", async () => {
    const api = mockApi({ "POST /admin/api/changes": { applied: true } });
    await fetch("/admin/api/changes?x=1", { method: "POST", body: JSON.stringify({ reason: "r" }) });
    expect(api.calls).toHaveLength(1);
    expect(api.calls[0]).toMatchObject({
      method: "POST",
      path: "/admin/api/changes",
      query: "?x=1",
      body: { reason: "r" },
    });
    expect(api.callsTo("POST /admin/api/changes")).toHaveLength(1);
  });
});
