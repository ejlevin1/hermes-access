// The one HTTP client of the portal UI: same-origin JSON calls to the BFF, every failure mapped to a `kind`
// the UI renders (see "UI states by response"). Never throws.
import type { ErrorBody } from "./generated/access";

export type ApiErrorKind =
  | "auth"
  | "disabled"
  | "admin_required"
  | "owned"
  | "generation_moved"
  | "validation"
  | "rate_limited"
  | "unavailable"
  | "not_found"
  | "other";

export interface ApiError {
  ok: false;
  kind: ApiErrorKind;
  /** HTTP status; 0 when the request never got a reply. */
  status: number;
  /** The error code from the body (`ErrorBody.error.code`), `network`, `http_<status>` or `bad_response`. */
  code: string;
  message: string;
}

export type ApiResult<T> = { ok: true; data: T } | ApiError;

/** status + error code -> the UI state to render. */
export function kindOf(status: number, code: string): ApiErrorKind {
  if (status === 0 || status === 502 || status === 503 || status === 504) return "unavailable";
  if (status === 401) return "auth";
  if (status === 403 && code === "user_disabled") return "disabled";
  if (status === 403 && code === "admin_required") return "admin_required";
  if (status === 409 && code === "owned") return "owned";
  if (status === 409 && code === "generation_moved") return "generation_moved";
  if (status === 422) return "validation";
  if (status === 429) return "rate_limited";
  if (status === 404) return "not_found";
  return "other";
}

const MESSAGES: Record<ApiErrorKind, string> = {
  auth: "Your sign-in expired.",
  disabled: "Your access is disabled.",
  admin_required: "Admins only.",
  owned: "This object is managed by another owner.",
  generation_moved: "The data changed since the preview.",
  validation: "The request was rejected.",
  rate_limited: "Too many requests, try again in a minute.",
  unavailable: "The access gateway is unreachable.",
  not_found: "Not found.",
  other: "Something went wrong.",
};

function failure(status: number, code: string, message?: string): ApiError {
  const kind = kindOf(status, code);
  return { ok: false, kind, status, code, message: message ?? MESSAGES[kind] };
}

function isErrorBody(value: unknown): value is ErrorBody {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error: unknown = value.error;
  return (
    typeof error === "object" &&
    error !== null &&
    "code" in error &&
    typeof error.code === "string" &&
    "message" in error &&
    typeof error.message === "string"
  );
}

async function request<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<ApiResult<T>> {
  const headers: Record<string, string> = { accept: "application/json" };
  if (body !== undefined) headers["content-type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    return failure(0, "network");
  }
  let parsed: unknown;
  let parsedOk = true;
  try {
    const text = await res.text();
    parsed = text === "" ? null : (JSON.parse(text) as unknown);
  } catch {
    parsedOk = false;
  }
  if (res.ok) {
    if (!parsedOk) return failure(res.status, "bad_response");
    return { ok: true, data: parsed as T };
  }
  if (parsedOk && isErrorBody(parsed)) return failure(res.status, parsed.error.code, parsed.error.message);
  return failure(res.status, `http_${String(res.status)}`);
}

/** GET a BFF path (`/api/...`, `/admin/api/...`); `T` is a type from `./generated`. */
export function apiGet<T>(path: string): Promise<ApiResult<T>> {
  return request<T>("GET", path);
}

/** POST a JSON body to a BFF path; `T` is a type from `./generated`. */
export function apiPost<T>(path: string, body: unknown): Promise<ApiResult<T>> {
  return request<T>("POST", path, body);
}
