import { useQuery } from "@tanstack/react-query";
import { getItemAlerts } from "@/lib/api/dashboard";
import type { AlertsResponse } from "@/lib/schemas/alerts";

async function fetchAlerts(): Promise<AlertsResponse> {
  return getItemAlerts();
}

export function useAlerts() {
  return useQuery<AlertsResponse>({
    queryKey: ["alerts"],
    queryFn: fetchAlerts,
    refetchInterval: 30_000,
    staleTime: 15_000,
  });
}
