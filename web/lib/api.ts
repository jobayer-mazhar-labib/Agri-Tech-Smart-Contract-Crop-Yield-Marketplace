"use client";

/**
 * The only place that talks to the Django API.
 *
 * - adds the JWT "Authorization: Bearer ..." header
 * - when the access token has expired (401), asks for a new one with the
 *   refresh token ONCE and repeats the request
 * - turns every failure into an ApiError with a message that can be shown
 */
import { useCallback, useEffect, useState } from "react";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1").replace(/\/$/, "");

const STORAGE_KEY = "agritech.tokens";
export const LOGOUT_EVENT = "agritech:logout";

interface Tokens {
  access: string;
  refresh: string;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, string[]> | null = null,
  ) {
    super(message);
  }
}

// Tokens live in localStorage so a page reload keeps the user logged in.
// Trade-off: any script running on the page could read them, so this app
// never renders HTML that came from users.
export function getTokens(): Tokens | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Tokens) : null;
  } catch {
    return null;
  }
}

export function setTokens(tokens: Tokens | null) {
  try {
    if (tokens) window.localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens));
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage unavailable (private mode): the session lasts until reload */
  }
}

let refreshInFlight: Promise<boolean> | null = null;

async function refreshAccessToken(): Promise<boolean> {
  const tokens = getTokens();
  if (!tokens?.refresh) return false;
  // Several requests may fail at once; they all wait for the same refresh.
  refreshInFlight ??= (async () => {
    try {
      const response = await fetch(`${API_URL}/auth/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh: tokens.refresh }),
      });
      if (!response.ok) return false;
      const data = (await response.json()) as { access: string };
      setTokens({ access: data.access, refresh: tokens.refresh });
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  auth?: boolean;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, auth = true } = options;

  const send = () => {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const access = auth ? getTokens()?.access : null;
    if (access) headers.Authorization = `Bearer ${access}`;
    return fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  };

  let response: Response;
  try {
    response = await send();
    if (response.status === 401 && auth && getTokens()) {
      if (await refreshAccessToken()) {
        response = await send();
      } else {
        setTokens(null);
        window.dispatchEvent(new Event(LOGOUT_EVENT));
        throw new ApiError(401, "session_expired", "Your session has expired. Please log in again.");
      }
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection and try again.");
  }

  if (response.status === 204) return undefined as T;

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    /* not JSON (for example a proxy error page) */
  }
  if (!response.ok) {
    const error = (data as { error?: { code?: string; message?: string; details?: Record<string, string[]> | null } })?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "error",
      error?.message ?? `The server returned an error (${response.status}).`,
      error?.details ?? null,
    );
  }
  return data as T;
}

/** Load data for a page. `path = null` means "do not load yet". */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ key: string | null; data?: T; error?: ApiError }>({ key: null });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    api<T>(path).then(
      (data) => !cancelled && setState({ key: path, data }),
      (error: ApiError) => !cancelled && setState({ key: path, error }),
    );
    return () => {
      cancelled = true;
    };
  }, [path, version]);

  const current = state.key === path ? state : { key: path };
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return {
    data: current.data as T | undefined,
    error: current.error as ApiError | undefined,
    loading: Boolean(path) && current.data === undefined && current.error === undefined,
    reload,
  };
}

/** Build "?a=1&b=2", skipping empty values. */
export function query(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}
