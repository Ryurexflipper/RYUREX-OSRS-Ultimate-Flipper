import stats from "@/lib/backtest/marketToolStats.json";

type Tool = "dump" | "dip";
type Hold = "1h" | "4h" | "24h";
interface Cell { picks: number; moments: number; avgReturnPct: number; ciPct: number; medianPct: number; winPct: number }
type Holds = Record<Hold, Record<Tool, { top: Cell; random: Cell; all: Cell }>>;

const HOLDS: Hold[] = ["1h", "4h", "24h"];
const signed = (n: number) => `${n >= 0 ? "+" : "-"}${Math.abs(n).toFixed(1)}%`;

/**
 * What this tool's picks actually earned when replayed over a week of 1-minute prices
 * (gui/tools/backtest_dump_dip.py writes marketToolStats.json): the top picks at every moment, bought the way a
 * trader really could, sold at the tool's predicted price (or instantly when the hold ends), 2% tax on the sale.
 * Shown beside the list so a score reads as "ranked higher", and the table says how long to hold.
 */
export function BacktestNote({ tool }: { tool: Tool }) {
  const holds = stats.holds as unknown as Holds;
  const best = HOLDS.reduce((a, b) => (holds[b][tool].top.avgReturnPct > holds[a][tool].top.avgReturnPct ? b : a), HOLDS[0]);
  const label = tool === "dump" ? "dump" : "dip";
  return (
    <div className="mt-4 rounded-xl border border-border bg-panel2/50 p-3 text-xs" data-testid="backtest-note">
      <p className="text-text">
        <b>Backtest:</b> the top {stats.top} {label} picks at each moment, replayed over {stats.days} days of 1-minute prices, returned per trade after the 2% tax:
      </p>
      <div className="mono mt-1 grid max-w-xl grid-cols-[auto_1fr_1fr_1fr] gap-x-4 gap-y-0.5">
        <span className="text-muted">Hold</span>
        <span className="text-muted">Top picks</span>
        <span className="text-muted">Random from list</span>
        <span className="text-muted">Profitable</span>
        {HOLDS.map((h) => {
          const row = holds[h][tool];
          return (
            <div key={h} className="contents" data-testid={`backtest-row-${h}`}>
              <span className={h === best ? "font-semibold text-text" : "text-text"}>{h}</span>
              <span className={row.top.avgReturnPct - row.top.ciPct > 0 ? "text-ok" : "text-text"}>{signed(row.top.avgReturnPct)} <span className="text-muted">±{row.top.ciPct.toFixed(1)}</span></span>
              <span className="text-muted">{signed(row.random.avgReturnPct)}</span>
              <span className="text-muted">{row.top.winPct}%</span>
            </div>
          );
        })}
      </div>
      <p className="mt-1 text-muted">
        Best hold in the replay: <b className="text-text">{best}</b>. The list is ranked, so top picks beat random ones; a longer hold means your gp is tied up that long and the GE buy limit caps how much you can buy.
        Past results do not guarantee future ones: {stats.snapshots} snapshots, {stats.generated}.
      </p>
    </div>
  );
}
