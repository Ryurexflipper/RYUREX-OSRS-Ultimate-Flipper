import { useQuery } from "@tanstack/react-query";
import { getMyLimits, type MyLimits } from "@/lib/api/dashboard";

export function useMyLimits() {
  return useQuery<MyLimits | null>({
    queryKey: ["my-limits"],
    queryFn: getMyLimits,
    staleTime: 30_000,
  });
}
