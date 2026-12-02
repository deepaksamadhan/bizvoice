/**
 * Public frontend environment.
 * Only NEXT_PUBLIC_* values belong here — never backend secrets.
 */

export class EnvConfigError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EnvConfigError";
  }
}

/** Local development default when the env var is unset. */
export const DEFAULT_API_BASE_URL = "http://localhost:8000";

function normalizeBaseUrl(raw: string): string {
  return raw.trim().replace(/\/+$/, "");
}

function assertHttpUrl(value: string): URL {
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    throw new EnvConfigError(
      `NEXT_PUBLIC_API_BASE_URL is not a valid URL: "${value}". ` +
        `Expected an absolute http(s) URL such as ${DEFAULT_API_BASE_URL}.`,
    );
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new EnvConfigError(
      `NEXT_PUBLIC_API_BASE_URL must use http or https (got "${parsed.protocol}").`,
    );
  }

  if (!parsed.hostname) {
    throw new EnvConfigError(
      `NEXT_PUBLIC_API_BASE_URL is missing a hostname: "${value}".`,
    );
  }

  return parsed;
}

/**
 * Returns the normalized API base URL (no trailing slash).
 * Uses `http://localhost:8000` when the env var is unset.
 * Throws `EnvConfigError` when the value is empty or invalid.
 */
export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL;

  if (raw === undefined) {
    return normalizeBaseUrl(DEFAULT_API_BASE_URL);
  }

  const trimmed = raw.trim();
  if (!trimmed) {
    throw new EnvConfigError(
      "NEXT_PUBLIC_API_BASE_URL is empty. " +
        "Set it in web/.env.local (see web/.env.local.example) " +
        `or omit it to use the local default ${DEFAULT_API_BASE_URL}.`,
    );
  }

  const normalized = normalizeBaseUrl(trimmed);
  assertHttpUrl(normalized);
  return normalized;
}

/** Safe read for UI: returns `{ ok, baseUrl }` or `{ ok: false, error }`. */
export function resolveApiBaseUrl():
  | { ok: true; baseUrl: string; usingDefault: boolean }
  | { ok: false; error: string } {
  try {
    const usingDefault = process.env.NEXT_PUBLIC_API_BASE_URL === undefined;
    return { ok: true, baseUrl: getApiBaseUrl(), usingDefault };
  } catch (err) {
    const message =
      err instanceof EnvConfigError
        ? err.message
        : err instanceof Error
          ? err.message
          : "Invalid API base URL configuration.";
    return { ok: false, error: message };
  }
}
