import { EnvConfigError, getApiBaseUrl } from "@/lib/env";
import {
  clearAuthSession,
  getAccessToken,
  getRefreshToken,
  getTenantId,
  setAccessToken,
  setRefreshToken,
} from "@/lib/auth/session";

let refreshInFlight: Promise<boolean> | null = null;

async function tryRefreshAccessToken(): Promise<boolean> {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  if (refreshInFlight) return refreshInFlight;

  refreshInFlight = (async () => {
    try {
      const base = getApiBaseUrl();
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 10_000);
      let response: Response;
      try {
        response = await fetch(`${base}/v1/auth/refresh`, {
          method: "POST",
          headers: {
            Accept: "application/json",
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ refresh_token: refresh }),
          cache: "no-store",
          signal: controller.signal,
        });
      } finally {
        clearTimeout(timeoutId);
      }
      if (!response.ok) return false;
      const body = (await response.json()) as {
        access_token?: string;
        refresh_token?: string;
      };
      if (!body.access_token) return false;
      setAccessToken(body.access_token);
      if (body.refresh_token) setRefreshToken(body.refresh_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export type ApiErrorCode =
  | "unauthorized"
  | "forbidden"
  | "not_found"
  | "validation"
  | "server"
  | "network"
  | "timeout"
  | "invalid_response"
  | "config"
  | "unknown";

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;
  readonly body: unknown;
  readonly path: string;

  constructor(opts: {
    message: string;
    status: number;
    code: ApiErrorCode;
    body?: unknown;
    path: string;
  }) {
    super(opts.message);
    this.name = "ApiError";
    this.status = opts.status;
    this.code = opts.code;
    this.body = opts.body ?? null;
    this.path = opts.path;
  }
}

export type ApiRequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  /** JSON-serializable body (sent as application/json). */
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
  headers?: Record<string, string>;
  /** Abort after this many ms. Default 15_000. */
  timeoutMs?: number;
  signal?: AbortSignal;
  /** Internal: skip refresh retry after one attempt. */
  _authRetried?: boolean;
};

const DEFAULT_TIMEOUT_MS = 15_000;

function statusToCode(status: number): ApiErrorCode {
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 422) return "validation";
  if (status >= 500) return "server";
  return "unknown";
}

function detailMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    if (typeof record.message === "string") return record.message;
    if (Array.isArray(record.detail)) {
      return record.detail
        .map((item) => {
          if (item && typeof item === "object" && "msg" in item) {
            return String((item as { msg: unknown }).msg);
          }
          return JSON.stringify(item);
        })
        .join("; ");
    }
  }
  if (typeof body === "string" && body.trim()) return body.trim().slice(0, 400);
  return fallback;
}

function buildUrl(path: string, query?: ApiRequestOptions["query"]): string {
  const base = getApiBaseUrl();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${base}${normalizedPath}`);

  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null) continue;
      url.searchParams.set(key, String(value));
    }
  }

  return url.toString();
}

async function parseBody(response: Response): Promise<unknown> {
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    try {
      return await response.json();
    } catch {
      throw new ApiError({
        message: "Response claimed JSON but could not be parsed.",
        status: response.status,
        code: "invalid_response",
        path: response.url,
      });
    }
  }

  const text = await response.text();
  return text.length ? text : null;
}

/**
 * Centralized fetch wrapper for the BizVoice FastAPI backend.
 * Attaches Bearer token + X-BizVoice-Tenant from session when present (C2).
 */
export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const {
    method = "GET",
    body,
    query,
    headers = {},
    timeoutMs = DEFAULT_TIMEOUT_MS,
    signal,
    _authRetried = false,
  } = options;

  const skipAuthRedirect =
    path.startsWith("/v1/auth/login") ||
    path.startsWith("/v1/auth/refresh") ||
    path.startsWith("/v1/auth/logout") ||
    path === "/health" ||
    path.startsWith("/health");

  let url: string;
  try {
    url = buildUrl(path, query);
  } catch (err) {
    if (err instanceof EnvConfigError) {
      throw new ApiError({
        message: err.message,
        status: 0,
        code: "config",
        path,
      });
    }
    throw err;
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", onExternalAbort, { once: true });
  }

  const requestHeaders: Record<string, string> = {
    Accept: "application/json",
    ...headers,
  };

  const token = getAccessToken();
  if (token && !requestHeaders.Authorization) {
    requestHeaders.Authorization = `Bearer ${token}`;
  }
  const tenantId = getTenantId();
  if (tenantId && !requestHeaders["X-BizVoice-Tenant"]) {
    requestHeaders["X-BizVoice-Tenant"] = tenantId;
  }

  let requestBody: string | undefined;
  if (body !== undefined) {
    requestHeaders["Content-Type"] = "application/json";
    requestBody = JSON.stringify(body);
  }

  try {
    const response = await fetch(url, {
      method,
      headers: requestHeaders,
      body: requestBody,
      signal: controller.signal,
      cache: "no-store",
    });

    const parsed = await parseBody(response);

    if (!response.ok) {
      if (response.status === 401 && !skipAuthRedirect) {
        if (!_authRetried) {
          const refreshed = await tryRefreshAccessToken();
          if (refreshed) {
            return apiRequest<T>(path, { ...options, _authRetried: true });
          }
        }
        clearAuthSession();
        if (typeof window !== "undefined") {
          const next = encodeURIComponent(
            `${window.location.pathname}${window.location.search}`,
          );
          window.location.assign(`/login?next=${next}`);
        }
      }
      throw new ApiError({
        message: detailMessage(
          parsed,
          `Request failed with status ${response.status}`,
        ),
        status: response.status,
        code: statusToCode(response.status),
        body: parsed,
        path,
      });
    }

    return parsed as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;

    if (err instanceof DOMException && err.name === "AbortError") {
      const timedOut = !signal?.aborted;
      throw new ApiError({
        message: timedOut
          ? `Request timed out after ${timeoutMs}ms`
          : "Request was aborted",
        status: 0,
        code: timedOut ? "timeout" : "network",
        path,
      });
    }

    throw new ApiError({
      message:
        err instanceof Error
          ? err.message || "Network request failed"
          : "Network request failed",
      status: 0,
      code: "network",
      path,
    });
  } finally {
    clearTimeout(timeoutId);
    if (signal) signal.removeEventListener("abort", onExternalAbort);
  }
}

function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const tenantId = getTenantId();
  if (tenantId) headers["X-BizVoice-Tenant"] = tenantId;
  return headers;
}

async function rawAuthedFetch(
  path: string,
  init: RequestInit,
  retried = false,
): Promise<Response> {
  const response = await fetch(buildUrl(path), {
    ...init,
    headers: { ...authHeaders(), ...(init.headers as Record<string, string>) },
    cache: "no-store",
  });
  if (response.status === 401 && !retried && (await tryRefreshAccessToken())) {
    return rawAuthedFetch(path, init, true);
  }
  if (!response.ok) {
    const parsed = await parseBody(response).catch(() => null);
    throw new ApiError({
      message: detailMessage(parsed, `Request failed with status ${response.status}`),
      status: response.status,
      code: statusToCode(response.status),
      body: parsed,
      path,
    });
  }
  return response;
}

/** Multipart upload (FormData) with the same auth headers as `apiRequest`. */
export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  const response = await rawAuthedFetch(path, {
    method: "POST",
    body: form,
    headers: { Accept: "application/json" },
  });
  return (await parseBody(response)) as T;
}

/** Authenticated binary download (attachments, recordings). */
export async function apiBlob(path: string): Promise<Blob> {
  const response = await rawAuthedFetch(path, { method: "GET" });
  return response.blob();
}

export const api = {
  get: <T>(path: string, options?: Omit<ApiRequestOptions, "method" | "body">) =>
    apiRequest<T>(path, { ...options, method: "GET" }),

  post: <T>(
    path: string,
    body?: unknown,
    options?: Omit<ApiRequestOptions, "method" | "body">,
  ) => apiRequest<T>(path, { ...options, method: "POST", body }),

  patch: <T>(
    path: string,
    body?: unknown,
    options?: Omit<ApiRequestOptions, "method" | "body">,
  ) => apiRequest<T>(path, { ...options, method: "PATCH", body }),

  put: <T>(
    path: string,
    body?: unknown,
    options?: Omit<ApiRequestOptions, "method" | "body">,
  ) => apiRequest<T>(path, { ...options, method: "PUT", body }),

  delete: <T>(path: string, options?: Omit<ApiRequestOptions, "method" | "body">) =>
    apiRequest<T>(path, { ...options, method: "DELETE" }),
};
