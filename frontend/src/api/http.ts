/**
 * Thin fetch wrapper. Same-origin cookies carry the session; every request sends the
 * CSRF header the backend requires (requirements 12.7).
 */

import type { ErrorBody } from "./types";

export const CSRF_HEADERS = { "X-Requested-With": "pin-collector" } as const;

export class ApiError extends Error {
  readonly status: number;
  readonly body: ErrorBody;

  constructor(status: number, body: Partial<ErrorBody> | undefined) {
    const safe: ErrorBody = {
      detail: body?.detail ?? `Request failed (${status})`,
      code: body?.code ?? `http_${status}`,
      fields: body?.fields ?? {},
      existing: body?.existing,
      retry_after: body?.retry_after,
    };
    super(safe.detail);
    this.status = status;
    this.body = safe;
  }

  get code() {
    return this.body.code;
  }
}

/** Fired when any request (other than /auth/me) comes back 401. */
export const AUTH_EXPIRED_EVENT = "pc:auth-expired";

type Query = Record<string, string | number | boolean | string[] | null | undefined>;

export function toSearchParams(query: Query = {}): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else params.append(key, String(value));
  }
  return params;
}

async function parse(res: Response): Promise<unknown> {
  if (res.status === 204) return undefined;
  const text = await res.text();
  if (!text) return undefined;
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text };
  }
}

export async function request<T>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  options: { query?: Query; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const qs = toSearchParams(options.query).toString();
  const res = await fetch(`/api${path}${qs ? `?${qs}` : ""}`, {
    method,
    credentials: "same-origin",
    signal: options.signal,
    headers: {
      ...CSRF_HEADERS,
      ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  const data = await parse(res);
  if (!res.ok) {
    if (res.status === 401 && path !== "/auth/me" && path !== "/auth/login") {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
    throw new ApiError(res.status, data as Partial<ErrorBody>);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string, query?: Query, signal?: AbortSignal) => request<T>("GET", path, { query, signal }),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, { body }),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, { body }),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, { body }),
  delete: <T = void>(path: string) => request<T>("DELETE", path),
};

/** Multipart upload with progress (fetch can't report upload progress). */
export function upload<T>(
  path: string,
  form: FormData,
  onProgress?: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api${path}`);
    xhr.setRequestHeader("X-Requested-With", CSRF_HEADERS["X-Requested-With"]);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      let data: unknown;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : undefined;
      } catch {
        data = { detail: xhr.responseText };
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T);
      else {
        if (xhr.status === 401) window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
        reject(new ApiError(xhr.status, data as Partial<ErrorBody>));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, { detail: "Network error — check your connection", code: "network" }));
    xhr.onabort = () => reject(new ApiError(0, { detail: "Upload cancelled", code: "aborted" }));
    signal?.addEventListener("abort", () => xhr.abort());
    xhr.send(form);
  });
}

/** Human message for any error thrown by the API layer. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.body.detail;
  if (err instanceof Error) return err.message;
  return "Something went wrong";
}
