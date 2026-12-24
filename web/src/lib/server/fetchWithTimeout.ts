import { NextResponse } from "next/server";

/** Default time an upstream call may take before it is cut off. */
export const DEFAULT_FETCH_TIMEOUT_MS = 8000;
/** Chart, candle, timeseries and history calls read a lot of rows and get longer. */
export const CHART_FETCH_TIMEOUT_MS = 25000;

export type FetchWithTimeoutInit = RequestInit & { timeoutMs?: number };

/**
 * fetch with a deadline. The request is aborted after `timeoutMs` (default 8000 ms) and rejects with a
 * DOMException named "TimeoutError" (check with isTimeoutError). A caller `signal` is still respected: if it
 * aborts first, the request rejects with that signal's own reason (usually "AbortError").
 */
export function fetchWithTimeout(input: string | URL | Request, init: FetchWithTimeoutInit = {}): Promise<Response> {
  const { timeoutMs = DEFAULT_FETCH_TIMEOUT_MS, signal, ...rest } = init;
  const timeout = AbortSignal.timeout(timeoutMs);
  return fetch(input, { ...rest, signal: signal ? AbortSignal.any([signal, timeout]) : timeout });
}

/** True when the error came from the timeout of fetchWithTimeout (not from the caller aborting). */
export function isTimeoutError(error: unknown): boolean {
  return typeof error === "object" && error !== null && (error as { name?: unknown }).name === "TimeoutError";
}

/** The JSON 504 a route answers with when the upstream did not reply in time. */
export function timeoutResponse(label: string): NextResponse {
  return NextResponse.json({ status: "error", detail: `${label} request timed out` }, { status: 504 });
}
