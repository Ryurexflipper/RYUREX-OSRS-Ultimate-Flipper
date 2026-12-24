import { useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "@/lib/api/client";
import { useWorld, withWorld, type World } from "@/lib/world";
import { SlotAdvisorPayloadSchema, type SlotAdvisorPayload } from "@/lib/schemas/slotAdvisor";

async function fetchSlotAdvisor(world: World = "main"): Promise<SlotAdvisorPayload> {
  try {
    const data = await apiFetch<unknown>(withWorld("/api/slot-advisor", world));
    return SlotAdvisorPayloadSchema.parse(data);
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      return {
        status: "forbidden",
        character: "Unavailable for public cutover",
        offers: [],
        count: 0,
        free_slots: 0,
        generated_at: 0,
      };
    }
    throw error;
  }
}

export function useSlotAdvisor() {
  const world = useWorld();
  return useQuery<SlotAdvisorPayload>({
    queryKey: world === "main" ? ["slot-advisor"] : ["slot-advisor", world],
    queryFn: () => fetchSlotAdvisor(world),
    refetchInterval: 10_000,
    staleTime: 5_000,
  });
}
