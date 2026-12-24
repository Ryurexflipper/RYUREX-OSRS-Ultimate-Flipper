import { useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "@/lib/api/client";
import { DumpsResponseSchema, type DumpsResponse } from "@/lib/schemas/dumps";
import { useWorld, withWorld, type World } from "@/lib/world";

export interface DumpsParams {
  alpha?: number;
  min_roi?: number;
  min_daily_vol?: number;
  limit?: number;
}

async function fetchDumps(params: DumpsParams, world: World = "main"): Promise<DumpsResponse> {
  const qs = new URLSearchParams();
  if (params.alpha != null) qs.set("alpha", String(params.alpha));
  if (params.min_roi != null) qs.set("min_roi", String(params.min_roi));
  if (params.min_daily_vol != null) qs.set("min_daily_vol", String(params.min_daily_vol));
  if (params.limit != null) qs.set("limit", String(params.limit));
  try {
    const data = await apiFetch<unknown>(withWorld(`/api/dumps?${qs.toString()}`, world));
    return DumpsResponseSchema.parse(data);
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      return {
        status: "forbidden",
        summary: {
          count: 0,
          alpha: params.alpha ?? 1.03,
          min_roi: params.min_roi ?? 1,
          min_daily_vol: params.min_daily_vol ?? 20_000,
          max_age_hours: 0,
          source: "forbidden",
        },
        rows: [],
      };
    }
    throw error;
  }
}

export function useDumps(params: DumpsParams = {}) {
  const world = useWorld();
  return useQuery<DumpsResponse>({
    queryKey: world === "main" ? ["dumps", params] : ["dumps", params, world],
    queryFn: () => fetchDumps(params, world),
    refetchInterval: 300_000,
    staleTime: 60_000,
  });
}
