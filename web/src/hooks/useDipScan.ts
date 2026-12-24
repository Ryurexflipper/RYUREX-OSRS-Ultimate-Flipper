import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api/client";
import { DipScanResponseSchema, type DipScanResponse } from "@/lib/schemas/dipScan";
import { useWorld, withWorld, type World } from "@/lib/world";

export interface DipScanParams {
  alpha?: number;
  min_roi?: number;
  min_daily_vol?: number;
  limit?: number;
}

async function fetchDipScan(params: DipScanParams, world: World = "main"): Promise<DipScanResponse> {
  const qs = new URLSearchParams();
  if (params.alpha != null) qs.set("alpha", String(params.alpha));
  if (params.min_roi != null) qs.set("min_roi", String(params.min_roi));
  if (params.min_daily_vol != null) qs.set("min_daily_vol", String(params.min_daily_vol));
  if (params.limit != null) qs.set("limit", String(params.limit));
  const suffix = qs.toString();
  const data = await apiFetch<unknown>(withWorld(`/api/dip-scan${suffix ? `?${suffix}` : ""}`, world));
  return DipScanResponseSchema.parse(data);
}

export function useDipScan(params: DipScanParams = {}) {
  const world = useWorld();
  return useQuery<DipScanResponse>({
    queryKey: world === "main" ? ["dip-scan", params] : ["dip-scan", params, world],
    queryFn: () => fetchDipScan(params, world),
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
}
