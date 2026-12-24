import { useQuery } from "@tanstack/react-query";
import { ApiError, apiFetch } from "@/lib/api/client";
import { PaperTraderPayloadSchema, type PaperTraderPayload } from "@/lib/schemas/paperTrader";

/** Local engine rows have no client_id: name runs by their label, and trades by their run's label (via run_id). */
function withPresetNames(payload: PaperTraderPayload): PaperTraderPayload {
  const labelByRun = new Map<number, string>();
  const runs = payload.runs.map((run) => {
    const name = run.client_id || run.label || `run ${run.id}`;
    labelByRun.set(run.id, name);
    return { ...run, client_id: name };
  });
  const trades = payload.trades.map((trade) => {
    if (trade.client_id) return trade;
    const runId = typeof trade.run_id === "number" ? trade.run_id : Number(trade.run_id);
    return { ...trade, client_id: labelByRun.get(runId) ?? (trade.run_client_id || "") };
  });
  return { ...payload, runs, trades };
}

async function fetchPaperTrader(): Promise<PaperTraderPayload> {
  try {
    const data = await apiFetch<unknown>("/api/paper-trader");
    return withPresetNames(PaperTraderPayloadSchema.parse(data));
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) {
      return {
        status: "forbidden",
        runs: [],
        trades: [],
        runs_columns: [],
        trades_columns: [],
        max_run_id: 0,
        max_trade_id: 0,
        generated_at: 0,
      };
    }
    throw error;
  }
}

export function usePaperTrader(initialData?: PaperTraderPayload) {
  return useQuery<PaperTraderPayload>({
    queryKey: ["paper-trader"],
    queryFn: fetchPaperTrader,
    refetchInterval: 30_000,
    staleTime: 15_000,
    initialData,
  });
}
export const fetchPaperTraderForTest = fetchPaperTrader;
