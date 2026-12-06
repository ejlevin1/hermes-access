// mockApi -- stubs global fetch with a route table, for tests only (no network).
//   mockApi({ "GET /admin/api/users": usersBody, "POST /admin/api/changes": reply(409, errBody) })
// A route value is a JSON body (200), reply(status, body), networkError(), a handler (req) => value, or an
// array of those walked in order (the last one repeats). A key with a query string ("GET /x?a=1") wins over
// the bare path. Unmatched calls answer 404 not_found and are listed in `unmatched`.
// vitest's `unstubGlobals` (vite.config.ts) restores fetch after every test.
import { vi } from "vitest";

const REPLY = Symbol("reply");
const NETWORK = Symbol("network");

export interface MockReply {
  [REPLY]: true;
  status: number;
  body: unknown;
}
export interface MockNetworkError {
  [NETWORK]: true;
}
export interface MockRequest {
  method: string;
  path: string;
  query: string;
  body: unknown;
  headers: Headers;
  credentials: RequestCredentials | undefined;
}
export type MockHandler = (req: MockRequest) => unknown;
type MockBody = object | string | number | boolean | null;
type MockValue = MockHandler | MockReply | MockNetworkError | MockBody;
export type MockRoutes = Record<string, MockValue | MockValue[]>;

export interface MockApi {
  calls: MockRequest[];
  unmatched: string[];
  /** Calls to one route key, e.g. "POST /admin/api/changes" (query ignored). */
  callsTo: (key: string) => MockRequest[];
}

/** A reply with this status; a string body is sent as-is (not JSON). */
export function reply(status: number, body: unknown = null): MockReply {
  return { [REPLY]: true, status, body };
}

/** fetch rejects with a TypeError, as on a dropped connection. */
export function networkError(): MockNetworkError {
  return { [NETWORK]: true };
}

function isReply(v: unknown): v is MockReply {
  return typeof v === "object" && v !== null && REPLY in v;
}
function isNetwork(v: unknown): v is MockNetworkError {
  return typeof v === "object" && v !== null && NETWORK in v;
}

function parseBody(raw: BodyInit | null | undefined): unknown {
  if (typeof raw !== "string") return raw ?? undefined;
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    return raw;
  }
}

function toResponse(status: number, body: unknown): Response {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  const type = typeof body === "string" ? "text/plain" : "application/json";
  return new Response(status === 204 ? null : text, { status, headers: { "content-type": type } });
}

export function mockApi(routes: MockRoutes): MockApi {
  const cursors = new Map<string, number>();
  const api: MockApi = {
    calls: [],
    unmatched: [],
    callsTo: (key) => api.calls.filter((c) => `${c.method} ${c.path}` === key),
  };

  function pick(key: string): MockValue {
    const value = routes[key];
    if (!Array.isArray(value)) return value ?? null;
    const i = cursors.get(key) ?? 0;
    cursors.set(key, i + 1);
    return value[Math.min(i, value.length - 1)] ?? null;
  }

  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url,
      "http://portal.test",
    );
    const method = (init?.method ?? "GET").toUpperCase();
    const req: MockRequest = {
      method,
      path: url.pathname,
      query: url.search,
      body: parseBody(init?.body),
      headers: new Headers(init?.headers),
      credentials: init?.credentials,
    };
    api.calls.push(req);
    const exact = `${method} ${url.pathname}${url.search}`;
    const bare = `${method} ${url.pathname}`;
    const key = url.search && exact in routes ? exact : bare in routes ? bare : null;
    if (key === null) {
      api.unmatched.push(exact);
      const message = `mockApi: no route ${exact}`;
      return Promise.resolve(toResponse(404, { error: { code: "not_found", message } }));
    }
    const value = pick(key);
    let resolved: unknown = value;
    if (typeof value === "function") resolved = value(req);
    if (isNetwork(resolved)) return Promise.reject(new TypeError("Failed to fetch"));
    if (isReply(resolved)) return Promise.resolve(toResponse(resolved.status, resolved.body));
    return Promise.resolve(toResponse(200, resolved));
  });
  vi.stubGlobal("fetch", fetchMock);
  return api;
}
