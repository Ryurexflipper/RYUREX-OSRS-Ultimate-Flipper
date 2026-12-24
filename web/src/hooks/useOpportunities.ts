import { useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "@/lib/api/client";
import { OpportunitiesPayloadSchema, type OpportunitiesPayload } from "@/lib/schemas/opportunities";

async function fetchOpportunities(): Promise<OpportunitiesPayload> {
  try {
    return OpportunitiesPayloadSchema.parse(await apiFetch<unknown>("/api/opportunities"));
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      return { status: "forbidden", items: [], count: 0, generatedAt: 0 };
    }
    throw error;
  }
}

export function useOpportunities(enabled = true) {
  return useQuery<OpportunitiesPayload>({
    queryKey: ["opportunities"],
    queryFn: fetchOpportunities,
    enabled,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
}
