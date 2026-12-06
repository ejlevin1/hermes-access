import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi, reply } from "../test/mockApi";
import { useResource } from "./hooks";

describe("useResource", () => {
  it("starts loading, then is ready with the data", async () => {
    mockApi({ "GET /admin/api/roles": { roles: [{ id: "admin" }] } });
    const { result } = renderHook(() => useResource<{ roles: { id: string }[] }>("/admin/api/roles"));
    expect(result.current.state).toBe("loading");
    expect(result.current.data).toBeUndefined();
    await waitFor(() => {
      expect(result.current.state).toBe("ready");
    });
    expect(result.current.data).toEqual({ roles: [{ id: "admin" }] });
    expect(result.current.error).toBeUndefined();
  });

  it("is error with the mapped ApiError", async () => {
    mockApi({
      "GET /admin/api/roles": reply(429, { error: { code: "rate_limited", message: "slow down" } }),
    });
    const { result } = renderHook(() => useResource("/admin/api/roles"));
    await waitFor(() => {
      expect(result.current.state).toBe("error");
    });
    expect(result.current.error).toMatchObject({ kind: "rate_limited", status: 429, message: "slow down" });
    expect(result.current.data).toBeUndefined();
  });

  it("reload fetches again", async () => {
    const api = mockApi({
      "GET /admin/api/roles": [
        reply(503, { error: { code: "not_configured", message: "x" } }),
        { roles: [] },
      ],
    });
    const { result } = renderHook(() => useResource("/admin/api/roles"));
    await waitFor(() => {
      expect(result.current.state).toBe("error");
    });
    act(() => {
      result.current.reload();
    });
    await waitFor(() => {
      expect(result.current.state).toBe("ready");
    });
    expect(result.current.data).toEqual({ roles: [] });
    expect(api.callsTo("GET /admin/api/roles")).toHaveLength(2);
  });

  it("refetches when the path changes and ignores the stale reply", async () => {
    mockApi({ "GET /a": { v: "a" }, "GET /b": { v: "b" } });
    const { result, rerender } = renderHook(({ path }) => useResource<{ v: string }>(path), {
      initialProps: { path: "/a" },
    });
    rerender({ path: "/b" });
    await waitFor(() => {
      expect(result.current.data).toEqual({ v: "b" });
    });
  });

  it("does nothing for a null path", () => {
    const api = mockApi({});
    const { result } = renderHook(() => useResource(null));
    expect(result.current.state).toBe("loading");
    expect(api.calls).toHaveLength(0);
  });
});
