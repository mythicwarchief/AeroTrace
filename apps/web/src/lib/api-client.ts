export type ApiMode = "demo" | "live";

export class ApiError extends Error {
  readonly status: number | null;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | null;
  readonly url: string;
  readonly isNetworkError: boolean;

  constructor(args: {
    message: string;
    status: number | null;
    code: string;
    details?: Record<string, unknown>;
    requestId?: string | null;
    url: string;
    isNetworkError?: boolean;
    cause?: unknown;
  }) {
    super(args.message);
    this.name = "ApiError";
    this.status = args.status;
    this.code = args.code;
    this.details = args.details ?? {};
    this.requestId = args.requestId ?? null;
    this.url = args.url;
    this.isNetworkError = args.isNetworkError ?? false;
    if (args.cause !== undefined) {
      (this as Error & { cause?: unknown }).cause = args.cause;
    }
  }
}

export interface RequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
}

interface RequestConfig extends RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
}

const DEFAULT_TIMEOUT_MS = 15000;

function trimTrailingSlash(value: string): string {
  return value.replace(/\/+$/, "");
}

export function getApiOrigin(): string {
  const configured = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();
  if (configured) return trimTrailingSlash(configured);
  return "http://127.0.0.1:8000";
}

function buildUrl(path: string): string {
  const origin = getApiOrigin();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${origin}${normalizedPath}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function truncate(text: string, max = 240): string {
  return text.length > max ? `${text.slice(0, max)}...` : text;
}

async function parseJsonSafe(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

function extractApiError(payload: unknown, status: number, url: string): ApiError {
  if (isRecord(payload) && isRecord(payload.error)) {
    const err = payload.error;
    const code = typeof err.code === "string" ? err.code : `HTTP_${status}`;
    const message =
      typeof err.message === "string" && err.message.trim()
        ? err.message
        : `Request failed with status ${status}.`;
    const details = isRecord(err.details) ? err.details : {};
    const requestId = typeof err.request_id === "string" ? err.request_id : null;
    return new ApiError({ message, status, code, details, requestId, url });
  }

  if (isRecord(payload) && Array.isArray(payload.detail)) {
    // FastAPI validation error shape (422) - preserve details without fabricating values.
    return new ApiError({
      message: "Request validation failed.",
      status,
      code: "VALIDATION_ERROR",
      details: { issues: payload.detail },
      url,
    });
  }

  if (isRecord(payload) && typeof payload.detail === "string") {
    return new ApiError({
      message: payload.detail,
      status,
      code: `HTTP_${status}`,
      details: {},
      url,
    });
  }

  if (typeof payload === "string" && payload.trim()) {
    return new ApiError({
      message: `Request failed with status ${status}: ${truncate(payload.trim())}`,
      status,
      code: `HTTP_${status}`,
      details: {},
      url,
    });
  }

  return new ApiError({
    message: `Request failed with status ${status}.`,
    status,
    code: `HTTP_${status}`,
    details: {},
    url,
  });
}

function isTimeoutReason(reason: unknown): boolean {
  return reason instanceof DOMException && reason.name === "TimeoutError";
}

function isAbortReason(reason: unknown): boolean {
  return reason instanceof DOMException && reason.name === "AbortError";
}

function validateExpectedShape(path: string, payload: unknown, method: "GET" | "POST"): payload is Record<string, unknown> {
  if (!isRecord(payload)) return false;
  path = path.split("?")[0] ?? path;
  switch (path) {
    case "/health":
      return payload.status === "ok" && typeof payload.service === "string" && typeof payload.version === "string";
    case "/api/v1/version":
      return (
        typeof payload.service === "string" &&
        typeof payload.api_version === "string" &&
        typeof payload.contract_version === "string" &&
        typeof payload.version === "string"
      );
    case "/api/v1/environmental/coverage":
      return (
        typeof payload.region === "string" &&
        Array.isArray(payload.bbox) &&
        isRecord(payload.sources) &&
        isRecord(payload.data_coverage) &&
        isRecord(payload.data_freshness)
      );
    case "/api/v1/analysis/runs":
      if (method === "GET") return Array.isArray(payload.items) && isRecord(payload.pagination);
      return (
        typeof payload.analysis_id === "string" &&
        typeof payload.dataset_id === "string" &&
        Array.isArray(payload.episodes) &&
        Array.isArray(payload.metrics) &&
        Array.isArray(payload.evidence)
      );
    default:
      if ((path === "/api/v1/investigations" || path.startsWith("/api/v1/investigations/")) &&
          !path.endsWith("/results") && !path.endsWith("/report")) {
        return (
          typeof payload.investigation_id === "string" &&
          typeof payload.analysis_id === "string" &&
          typeof payload.episode_id === "string" &&
          ["queued", "running", "completed", "failed"].includes(String(payload.status))
        );
      }
      if (path.startsWith("/api/v1/analysis/runs/")) {
        return typeof payload.analysis_id === "string" && typeof payload.dataset_id === "string" &&
          Array.isArray(payload.episodes) && Array.isArray(payload.metrics) && Array.isArray(payload.evidence);
      }
      if (path.startsWith("/api/v1/stations")) {
        return Array.isArray(payload.items) && isRecord(payload.pagination);
      }
      return true;
  }
}

async function requestJson<T>(path: string, options: RequestConfig = {}): Promise<T> {
  const url = buildUrl(path);

  if (options.signal?.aborted) {
    const reason = options.signal.reason;
    const cancelledByCaller = isAbortReason(reason) || !isTimeoutReason(reason);
    throw new ApiError({
      message: cancelledByCaller ? "The request was cancelled." : "The request timed out.",
      status: null,
      code: cancelledByCaller ? "CANCELLED" : "TIMEOUT",
      details: {},
      url,
      isNetworkError: !cancelledByCaller,
      cause: reason instanceof Error ? reason : undefined,
    });
  }

  const controller = new AbortController();
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  let timedOut = false;
  const timeout = window.setTimeout(() => {
    timedOut = true;
    controller.abort(new DOMException("Request timed out", "TimeoutError"));
  }, timeoutMs);

  const onAbort = () => {
    if (!timedOut) controller.abort(options.signal?.reason);
  };
  if (options.signal) {
    options.signal.addEventListener("abort", onAbort, { once: true });
  }

  try {
    const headers: Record<string, string> = {
      Accept: "application/json",
    };

    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }

    const response = await fetch(url, {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    });
    const payload = await parseJsonSafe(response);
    if (!response.ok) {
      throw extractApiError(payload, response.status, url);
    }
    if (!validateExpectedShape(path, payload, options.method ?? "GET")) {
      const preview = typeof payload === "string" ? truncate(payload.trim()) : null;
      throw new ApiError({
        message: preview
          ? `API returned an invalid response payload: ${preview}`
          : "API returned an invalid or non-JSON response payload.",
        status: response.status,
        code: "INVALID_RESPONSE",
        details: { path },
        url,
      });
    }
    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      const reason = controller.signal.reason;
      const isTimeout = timedOut || isTimeoutReason(reason);
      throw new ApiError({
        message: isTimeout ? "The request timed out." : "The request was cancelled.",
        status: null,
        code: isTimeout ? "TIMEOUT" : "CANCELLED",
        details: {},
        url,
        isNetworkError: !isTimeout ? false : false,
        cause: error,
      });
    }
    throw new ApiError({
      message: "Unable to reach the AeroTrace API.",
      status: null,
      code: "NETWORK_ERROR",
      details: {},
      url,
      isNetworkError: true,
      cause: error,
    });
  } finally {
    window.clearTimeout(timeout);
    options.signal?.removeEventListener("abort", onAbort);
  }
}

export const api = {
  getAnalysisRuns: (cursor?: string, options?: RequestOptions) =>
    requestJson<import("@/types/api").AnalysisRunListResponseDTO>(
      `/api/v1/analysis/runs?limit=100${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`, options),
  getAnalysis: (analysisId: string, options?: RequestOptions) =>
    requestJson<import("@/types/api").AnalysisResultDTO>(
      `/api/v1/analysis/runs/${encodeURIComponent(analysisId)}`, options),
  getHealth: (options?: RequestOptions) =>
    requestJson<import("@/types/api").HealthResponse>("/health", options),
  getVersion: (options?: RequestOptions) =>
    requestJson<import("@/types/api").VersionResponse>("/api/v1/version", options),
  getEnvironmentalCoverage: (
    params: { start_time?: string; end_time?: string; bbox?: string } = {},
    options?: RequestOptions,
  ) => {
    const search = new URLSearchParams();
    if (params.start_time) search.set("start_time", params.start_time);
    if (params.end_time) search.set("end_time", params.end_time);
    if (params.bbox) search.set("bbox", params.bbox);
    const qs = search.toString();
    return requestJson<import("@/types/api").EnvironmentalCoverageResponse>(
      `/api/v1/environmental/coverage${qs ? `?${qs}` : ""}`,
      options,
    );
  },
  getStations: (
    params: { region?: string; station_id?: string; limit?: number; cursor?: string } = {},
    options?: RequestOptions,
  ) => {
    const search = new URLSearchParams();
    if (params.region) search.set("region", params.region);
    if (params.station_id) search.set("station_id", params.station_id);
    if (typeof params.limit === "number") search.set("limit", String(params.limit));
    if (params.cursor) search.set("cursor", params.cursor);
    const qs = search.toString();
    return requestJson<import("@/types/api").StationListResponse>(
      `/api/v1/stations${qs ? `?${qs}` : ""}`,
      options,
    );
  },

  createAnalysis: (
    body: import("@/types/api").AnalysisRunCreateDTO,
    options?: RequestOptions,
  ) =>
    requestJson<import("@/types/api").AnalysisResultDTO>(
      "/api/v1/analysis/runs",
      { ...options, method: "POST", body },
    ),

  createInvestigation: (
    body: import("@/types/api").InvestigationCreateDTO,
    options?: RequestOptions,
  ) =>
    requestJson<import("@/types/api").InvestigationJobDTO>(
      "/api/v1/investigations",
      { ...options, method: "POST", body },
    ),

  getInvestigation: (
    investigationId: string,
    options?: RequestOptions,
  ) =>
    requestJson<import("@/types/api").InvestigationJobDTO>(
      `/api/v1/investigations/${encodeURIComponent(investigationId)}`,
      options,
    ),

  getInvestigationReport: (
    investigationId: string,
    options?: RequestOptions,
  ) =>
    requestJson<Record<string, unknown>>(
      `/api/v1/investigations/${encodeURIComponent(investigationId)}/results`,
      options,
    ),
};

export function formatApiError(error: unknown): string {
  if (error instanceof ApiError) {
    const parts = [error.message];
    if (error.status !== null) parts.push(`[HTTP ${error.status}]`);
    if (error.code && !["NETWORK_ERROR", "TIMEOUT", "CANCELLED"].includes(error.code)) {
      parts.push(`(${error.code})`);
    }
    if (error.requestId) parts.push(`Request ID: ${error.requestId}`);
    return parts.join(" ");
  }
  if (error instanceof Error) return error.message;
  return "An unexpected error occurred.";
}
