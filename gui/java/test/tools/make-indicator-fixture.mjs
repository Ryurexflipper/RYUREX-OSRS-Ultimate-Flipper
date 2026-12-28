// Writes test/indicators-fixture.json by running the website's own TypeScript on sample data.
// Usage (Node 23+, type stripping): node make-indicator-fixture.mjs <web/src folder> <empty work folder> <output file>
import { copyFileSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [web, work, out] = process.argv.slice(2);
const chart = join(web, "features/items/chart");
mkdirSync(work, { recursive: true });
const read = (f) => readFileSync(join(chart, f), "utf8");
const save = (name, text) => writeFileSync(join(work, name), text);
const cut = (text, from, to) => {
  const a = text.indexOf(from), b = to ? text.indexOf(to, a) : text.indexOf("\n}\n", a) + 3;
  if (a < 0 || b < a) throw new Error("not found: " + from);
  return text.slice(a, b);
};

copyFileSync(join(web, "lib/geTax.ts"), join(work, "geTax.ts"));
save("model.ts", 'import { geTax } from "./geTax.ts";\n' + cut(read("drawings/model.ts"), "export function netMargin("));
save("toSeriesData.ts", read("toSeriesData.ts"));
save("indicators.ts", read("indicators.ts"));
save("overlays.ts", read("overlays.ts").replace('"./drawings/model"', '"./model.ts"'));
save("trend.ts", cut(read("seriesPlan.ts"), "export function trendSeries(", "export function buildPlan("));

const load = (f) => import(pathToFileURL(join(work, f)).href);
const { cleanPoints, midLine } = await load("toSeriesData.ts");
const ind = await load("indicators.ts");
const over = await load("overlays.ts");
const { trendSeries } = await load("trend.ts");

// A seeded random walk with gaps in time, one-sided and empty points, flat stretches and a volatile part.
let seed = 20261228;
const random = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
const points = [];
let time = 1_760_000_000, price = 3_000_000;
for (let i = 0; i < 640; i += 1) {
  time += 300;
  if (i === 130 || i === 410) time += 6 * 3600;
  const flat = (i >= 200 && i < 235) || (i >= 500 && i < 512);
  const wild = i >= 300 && i < 380 ? 5 : 1;
  if (!flat) price = Math.max(1000, Math.round(price * (1 + (random() - 0.5) * 0.008 * wild)));
  const spread = flat ? 30_000 : Math.round(price * (random() * 0.03 - 0.004));
  let lo = price, hi = price + spread, lv = Math.floor(random() * 90), hv = Math.floor(random() * 70);
  const r = random();
  if (r < 0.05) { lo = 0; lv = 0; } else if (r < 0.1) { hi = 0; hv = 0; } else if (r < 0.125 || (i >= 260 && i < 272)) { lo = hi = lv = hv = 0; }
  if (i % 97 === 0) lv = hv = 0;
  points.push({ timestamp: time, avg_low: lo, avg_high: hi, low_vol: lv, high_vol: hv });
}
const data = cleanPoints(points);
const at = new Map(data.map((p, i) => [p.timestamp, i]));
const aligned = (series) => {
  const values = new Array(data.length).fill(null);
  for (const p of series) if (typeof p.value === "number") values[at.get(p.time)] = p.value;
  return values;
};

const series = { average: aligned(midLine(data)), spread: aligned(over.spreadPct(data)), net: aligned(over.netMarginSeries(data)) };
for (const n of [2, 20, 57, 500]) {
  series["sma" + n] = aligned(over.sma(data, n));
  series["ema" + n] = aligned(over.ema(data, n));
  const b = over.bollinger(data, n, 2);
  Object.assign(series, { ["bbUp" + n]: aligned(b.upper), ["bbMid" + n]: aligned(b.middle), ["bbLow" + n]: aligned(b.lower) });
  series["vwap" + n] = aligned(over.vwap(data, n));
}
for (const n of [2, 14, 40]) series["rsi" + n] = aligned(over.rsi(data, n));
const d = ind.donchian(data, 20);
series.donchianUp = aligned(d.upper);
series.donchianLow = aligned(d.lower);
series.trendSell = aligned(trendSeries(data, (p) => Number(p.avg_high || 0), null));
series.trendBuy = aligned(trendSeries(data, (p) => Number(p.avg_low || 0), null));
const st = ind.adaptiveSupertrend(data);
series.stUp = aligned(st.up.flat());
series.stDown = aligned(st.down.flat());
const stStarts = [...st.up, ...st.down].map((run) => at.get(run[0].time)).sort((a, b) => a - b);
const zones = {};
for (const k of [2, 6, 15]) zones[k] = over.supportResistance(data, k);

writeFileSync(out, JSON.stringify({
  points: data.map((p) => [p.timestamp, p.avg_high, p.avg_low, p.high_vol, p.low_vol]),
  series, stStarts, zones,
}) + "\n");
const count = (name) => series[name].filter((v) => v !== null).length;
console.log("points", data.length, "series", Object.keys(series).length, "up", count("stUp"), "down", count("stDown"),
  "runs", stStarts.length, "zones", Object.values(zones).map((z) => z.length).join("/"));
