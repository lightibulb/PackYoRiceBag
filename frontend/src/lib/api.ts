export type QueryValue =
  | string
  | number
  | boolean
  | null
  | undefined
  | Array<string | number | boolean>;

export interface ApiOptions {
  method?: string;
  query?: Record<string, QueryValue>;
  body?: unknown;
  rawBody?: BodyInit;
  headers?: Record<string, string>;
  /** Attach org_id automatically (default true). */
  org?: boolean;
  /** Attach CSRF + Idempotency-Key (default true for non-GET). */
  auth?: boolean;
  signal?: AbortSignal;
  idempotencyKey?: string | null;
}

export interface ProblemFieldError {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
}

const API_BASE = "/api/v1";
const CSRF_KEY = "pyrb.csrf";
const ORG_KEY = "pyrb.org_id";

let activeOrgId: string | null = null;

export class ApiError extends Error {
  status: number;
  code: string;
  title: string;
  detail: string;
  errors: ProblemFieldError[];
  requestId: string | null;

  constructor(init: {
    status: number;
    code: string;
    title: string;
    detail: string;
    errors?: ProblemFieldError[];
    requestId?: string | null;
  }) {
    super(init.detail || init.title);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.title = init.title;
    this.detail = init.detail;
    this.errors = init.errors ?? [];
    this.requestId = init.requestId ?? null;
  }
}

export function readStoredOrgId(): string | null {
  try {
    const fromUrl = new URLSearchParams(window.location.search).get("org_id");
    if (fromUrl && /^[0-9a-f-]{36}$/i.test(fromUrl)) {
      localStorage.setItem(ORG_KEY, fromUrl);
      return fromUrl.toLowerCase();
    }
    return localStorage.getItem(ORG_KEY);
  } catch {
    return null;
  }
}

export function storeOrgId(orgId: string | null): void {
  activeOrgId = orgId;
  try {
    if (orgId) localStorage.setItem(ORG_KEY, orgId);
    else localStorage.removeItem(ORG_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function getStoredCsrf(): string | null {
  try {
    return sessionStorage.getItem(CSRF_KEY);
  } catch {
    return null;
  }
}

export function storeCsrf(token: string | null): void {
  try {
    if (token) sessionStorage.setItem(CSRF_KEY, token);
    else sessionStorage.removeItem(CSRF_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function buildQuery(query?: Record<string, QueryValue>): string {
  if (!query) return "";
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item !== undefined && item !== null && `${item}` !== "") params.append(key, String(item));
      }
    } else {
      params.append(key, String(value));
    }
  }
  const str = params.toString();
  return str ? `?${str}` : "";
}

function randomKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

function isRootPath(path: string): boolean {
  return path.startsWith("/health") || path.startsWith("/ready") || path.startsWith("/openapi");
}

function isAuthPath(path: string): boolean {
  return path.startsWith("/auth/");
}

async function parseProblem(response: Response): Promise<ApiError> {
  const requestId = response.headers.get("x-request-id");
  let doc: Record<string, unknown> | null = null;
  try {
    const text = await response.text();
    if (text) doc = JSON.parse(text) as Record<string, unknown>;
  } catch {
    doc = null;
  }
  const errors = Array.isArray(doc?.errors) ? (doc.errors as ProblemFieldError[]) : [];
  return new ApiError({
    status: response.status,
    code: typeof doc?.code === "string" ? doc.code : "platform.http_error",
    title:
      typeof doc?.title === "string" && doc.title
        ? doc.title
        : response.status === 0
          ? "Network error"
          : `${response.status} ${response.statusText || "Request failed"}`,
    detail:
      typeof doc?.detail === "string" && doc.detail
        ? doc.detail
        : response.status === 401
          ? "Your session has expired. Sign in again to continue."
          : "The request could not be completed.",
    errors,
    requestId,
  });
}

export async function apiFetch<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  const root = isRootPath(path);
  const url = root
    ? path
    : `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;

  const query = { ...(options.query ?? {}) };
  if (options.org !== false && !root && !isAuthPath(path) && activeOrgId) {
    if (!("org_id" in query)) query.org_id = activeOrgId;
  }
  const stateChanging = !["GET", "HEAD", "OPTIONS"].includes(method.toUpperCase());

  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(options.headers ?? {}),
  };
  let body: BodyInit | undefined;
  if (options.rawBody !== undefined) {
    body = options.rawBody;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }

  if (stateChanging && options.auth !== false) {
    const csrf = getStoredCsrf();
    if (csrf) headers["X-CSRF-Token"] = csrf;
    if (options.idempotencyKey !== null) {
      headers["Idempotency-Key"] = options.idempotencyKey ?? randomKey();
    }
  }

  let response: Response;
  try {
    response = await fetch(`${url}${buildQuery(query)}`, {
      method,
      headers,
      body,
      credentials: "same-origin",
      signal: options.signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError({
      status: 0,
      code: "network.unreachable",
      title: "Cannot reach PackYoRiceBag",
      detail:
        "The API did not respond. Check your connection, or confirm the backend is running and reachable from this address.",
    });
  }

  if (!response.ok) {
    const error = await parseProblem(response);
    if (response.status === 401 && !isAuthPath(path)) {
      window.dispatchEvent(new CustomEvent("pyrb:unauthorized"));
    }
    throw error;
  }

  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) return (await response.json()) as T;
  return (await response.text()) as unknown as T;
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

async function withMethod<T>(method: Method, path: string, options: ApiOptions = {}): Promise<T> {
  return apiFetch<T>(path, { ...options, method });
}

export const api = {
  get: <T>(path: string, options: ApiOptions = {}) => withMethod<T>("GET", path, options),
  post: <T>(path: string, options: ApiOptions = {}) => withMethod<T>("POST", path, options),
  put: <T>(path: string, options: ApiOptions = {}) => withMethod<T>("PUT", path, options),
  patch: <T>(path: string, options: ApiOptions = {}) => withMethod<T>("PATCH", path, options),
  delete: <T>(path: string, options: ApiOptions = {}) => withMethod<T>("DELETE", path, options),
  setOrgId: (orgId: string | null) => {
    activeOrgId = orgId;
  },
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail || error.title;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function errorTitle(error: unknown): string {
  if (error instanceof ApiError) return error.title;
  if (error instanceof Error) return error.message;
  return "Something went wrong";
}

export function fieldErrors(error: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (error instanceof ApiError) {
    for (const item of error.errors) {
      const loc = item.loc ?? [];
      const last = [...loc].reverse().find((part) => typeof part === "string" && part !== "body" && part !== "query" && part !== "path");
      if (typeof last === "string" && item.msg) out[last] = item.msg;
    }
  }
  return out;
}

export function triggerDownload(filename: string, content: string, mime = "text/csv;charset=utf-8"): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
