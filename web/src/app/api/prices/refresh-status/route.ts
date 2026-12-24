import { NextResponse } from "next/server";
import { fetchWithTimeout } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";
const ENGINE_TIMEOUT_MS = 2000;

export const dynamic = "force-dynamic";

// Public: when the 1-minute collector last refreshed every item price, and when the next refresh is due.
// Aggregate timestamps only; no per-user data.
export async function GET() {
  try {
    const response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/prices/refresh-status`, {
      cache: "no-store",
      timeoutMs: ENGINE_TIMEOUT_MS,
    });
    if (!response.ok) throw new Error(String(response.status));
    const raw = (await response.json()) as Record<string, unknown>;
    const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : null);
    return NextResponse.json(
      {
        lastTs: num(raw.lastTs),
        intervalSec: num(raw.intervalSec) ?? 60,
        nextTs: num(raw.nextTs),
        written: num(raw.written) ?? 0,
        ok: raw.ok === true,
      },
      { headers: { "cache-control": "no-store" } },
    );
  } catch {
    return NextResponse.json(
      { lastTs: null, intervalSec: 60, nextTs: null, written: 0, ok: false },
      { status: 503, headers: { "cache-control": "no-store" } },
    );
  }
}
