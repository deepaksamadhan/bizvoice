import { api, ApiError } from "@/lib/api/client";

/**
 * Exact shape returned by FastAPI `GET /health`
 * (backend/app/api/health.py).
 */
export type HealthResponse = {
  status: string;
  service: string;
  version: string;
  env: string;
};

function isHealthResponse(value: unknown): value is HealthResponse {
  if (!value || typeof value !== "object") return false;
  const row = value as Record<string, unknown>;
  return (
    typeof row.status === "string" &&
    typeof row.service === "string" &&
    typeof row.version === "string" &&
    typeof row.env === "string"
  );
}

/** Fetch live backend health. Throws `ApiError` on failure or unexpected shape. */
export async function getHealth(
  options?: { signal?: AbortSignal; timeoutMs?: number },
): Promise<HealthResponse> {
  const data = await api.get<unknown>("/health", {
    signal: options?.signal,
    timeoutMs: options?.timeoutMs ?? 10_000,
  });

  if (!isHealthResponse(data)) {
    throw new ApiError({
      message: "Health endpoint returned an unexpected response shape.",
      status: 200,
      code: "invalid_response",
      body: data,
      path: "/health",
    });
  }

  return data;
}
