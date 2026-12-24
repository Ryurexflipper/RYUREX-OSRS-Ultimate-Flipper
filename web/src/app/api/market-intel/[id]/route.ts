import { type NextRequest, NextResponse } from "next/server";
import { blockLivePublicAccess, blockLiveWithoutAuth, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const sharedBlock = blockLivePublicAccess(request, "market intel is stored per user in the head profile on live; this shared engine list is operator-only");
  if (sharedBlock) return sharedBlock;
  const blocked = blockLiveWithoutAuth(request, "market-intel requires an API key");
  if (blocked) return blocked;
  const { id } = await params;
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/market-intel/${encodeURIComponent(id)}`, {
      cache: "no-store",
      headers: engineAuthHeaders(request),
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("market-intel");
    throw error;
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    if (response.status === 404) {
      return NextResponse.json({ status: "error", detail: "market-intel not available" }, { status: 404 });
    }
    return NextResponse.json(
      (payload && typeof payload === "object") ? payload : {
        status: "error",
        detail: "market-intel item API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}

export async function DELETE(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const sharedBlock = blockLivePublicAccess(request, "market intel is stored per user in the head profile on live; this shared engine list is operator-only");
  if (sharedBlock) return sharedBlock;
  const blocked = blockLiveWithoutAuth(request, "market-intel writes require an API key");
  if (blocked) return blocked;
  const { id } = await params;
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/market-intel/${encodeURIComponent(id)}`, {
      method: "DELETE",
      cache: "no-store",
      headers: engineAuthHeaders(request),
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("market-intel");
    throw error;
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    return NextResponse.json(
      (payload && typeof payload === "object") ? payload : {
        status: "error",
        detail: "market-intel delete failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}
