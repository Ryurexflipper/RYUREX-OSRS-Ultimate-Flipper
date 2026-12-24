import { useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "@/lib/api/client";
import { useWorld, withWorld, type World } from "@/lib/world";
import { AnalyticsPayloadSchema, type AnalyticsPayload } from "@/lib/schemas/analytics";

async function fetchAnalytics(world: World = "main"): Promise<AnalyticsPayload> {
  try {
    const data = await apiFetch<unknown>(withWorld("/api/analytics", world));
    return AnalyticsPayloadSchema.parse(data);
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      return { status: "forbidden", items: [], count: 0, generated_at: 0 };
    }
    throw error;
  }
}

export function useAnalytics() {
  const world = useWorld();
  return useQuery<AnalyticsPayload>({
    queryKey: world === "main" ? ["analytics"] : ["analytics", world],
    queryFn: () => fetchAnalytics(world),
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
}
