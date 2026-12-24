import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { ApiError, apiFetch } from "@/lib/api/client";

const WatchRow = z.object({
  id: z.number(),
  name: z.string().default(""),
  buy: z.number().default(0),
  sell: z.number().default(0),
  added: z.number().default(0),
});
const AlertRow = z.object({
  id: z.number(),
  name: z.string().default(""),
  kind: z.string().default(""),
  value: z.number().default(0),
  updated: z.number().default(0),
});

export const PluginListsSchema = z.object({
  status: z.string().default("ok"),
  watch: z.array(WatchRow).default([]),
  alerts: z.array(AlertRow).default([]),
});

export type PluginLists = z.infer<typeof PluginListsSchema>;
export type PluginWatchRow = z.infer<typeof WatchRow>;
export type PluginAlertRow = z.infer<typeof AlertRow>;

async function fetchPluginLists(): Promise<PluginLists> {
  try {
    return PluginListsSchema.parse(await apiFetch<unknown>("/api/plugin-lists"));
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      return { status: "forbidden", watch: [], alerts: [] };
    }
    throw error;
  }
}

export function usePluginLists() {
  return useQuery<PluginLists>({
    queryKey: ["plugin-lists"],
    queryFn: fetchPluginLists,
    refetchInterval: 30_000,
    staleTime: 15_000,
  });
}
