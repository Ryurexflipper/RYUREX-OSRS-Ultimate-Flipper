import { NextResponse } from "next/server";
import { fetchWithTimeout } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";
const ENGINE_TIMEOUT_MS = 2000;

export const dynamic = "force-dynamic";

// Public uptime probe. Answers 200 when the website and the price engine both respond,
// 503 when the engine does not. Returns only a coarse status: no versions, hosts or timings.
export async function GET() {
  let engineOk = false;
  try {
    const response = await fetchWithTimeout(`${ENGINE_API_BASE}/health`, {
      cache: "no-store",
      timeoutMs: ENGINE_TIMEOUT_MS,
    });
    engineOk = response.ok;
  } catch {
    engineOk = false;
  }

  return NextResponse.json(
    { status: engineOk ? "ok" : "degraded", web: "ok", engine: engineOk ? "ok" : "down" },
    { status: engineOk ? 200 : 503, headers: { "cache-control": "no-store" } },
  );
}
