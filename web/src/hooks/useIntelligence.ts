import { useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "@/lib/api/client";
import { IntelligenceResponseSchema, type IntelligenceResponse } from "@/lib/schemas/intelligence";
import { useWorld, withWorld, type World } from "@/lib/world";

export const POTION_SHARE_OPTIONS = [5, 10, 20, 30, 50] as const;
export const DEFAULT_POTION_SHARE = 10;

async function fetchIntelligence(world: World = "main", share: number = DEFAULT_POTION_SHARE): Promise<IntelligenceResponse> {
  try {
    // the potion estimates plan to take this percent of the market's traded volume; the default needs no parameter
    const base = share === DEFAULT_POTION_SHARE ? "/api/intelligence" : `/api/intelligence?share=${share}`;
    const data = await apiFetch<unknown>(withWorld(base, world));
    return IntelligenceResponseSchema.parse(data);
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) {
      return { status: "forbidden", generated_at: 0 };
    }
    throw error;
  }
}

export function useIntelligence(share: number = DEFAULT_POTION_SHARE) {
  const world = useWorld();
  const key: unknown[] = world === "main" ? ["intelligence"] : ["intelligence", world];
  if (share !== DEFAULT_POTION_SHARE) key.push({ share });
  return useQuery<IntelligenceResponse>({
    queryKey: key,
    queryFn: () => fetchIntelligence(world, share),
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
}
