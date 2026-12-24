import type { Drawing } from "@/lib/schemas/chartLayouts";
import { formatGpPlain } from "../format";
import { fibPrices, measure } from "./model";

/** Screen-space projection supplied by the chart (media pixels). Null = not drawable right now. */
export interface Projector {
  x(unix: number): number | null;
  y(price: number): number | null;
  width: number;
  height: number;
}

export type Shape =
  | { kind: "line"; x1: number; y1: number; x2: number; y2: number; color: string; width: number; dash: number[] }
  | { kind: "rect"; x: number; y: number; w: number; h: number; stroke: string; fill: string; width: number; dash: number[] }
  | { kind: "text"; x: number; y: number; text: string; color: string; align: "left" | "right"; background?: string }
  | { kind: "handle"; x: number; y: number };

export const DASHES: Record<string, number[]> = { solid: [], dash: [6, 4], dot: [2, 3] };

type Style = Drawing["style"];
const dashOf = (s: Style) => DASHES[s.dash] ?? [];

/** Extends the segment a->b to the right edge (or left edge when b is left of a). */
export function extendRay(x1: number, y1: number, x2: number, y2: number, width: number) {
  if (x1 === x2) return { x: x2, y: y2 };
  const targetX = x2 > x1 ? width : 0;
  const slope = (y2 - y1) / (x2 - x1);
  return { x: targetX, y: y1 + slope * (targetX - x1) };
}

function priceTag(y: number, price: number, color: string, width: number): Shape {
  return { kind: "text", x: width - 4, y, text: formatGpPlain(price), color: "#0b1220", align: "right", background: color };
}

export function buildShapes(drawing: Drawing, proj: Projector, selected: boolean): Shape[] {
  if (!drawing.visible) return [];
  const { style } = drawing;
  const dash = dashOf(style);
  const shapes: Shape[] = [];
  const pts = drawing.points.map((p) => ({ x: proj.x(p.time), y: proj.y(p.price), raw: p }));
  const handle = (i: number) => {
    const p = pts[i];
    if (selected && p && p.x !== null && p.y !== null) shapes.push({ kind: "handle", x: p.x, y: p.y });
  };

  switch (drawing.type) {
    case "hline": {
      const y = pts[0]?.y;
      if (y == null) return [];
      shapes.push({ kind: "line", x1: 0, y1: y, x2: proj.width, y2: y, color: style.color, width: style.width, dash });
      shapes.push(priceTag(y, pts[0].raw.price, style.color, proj.width));
      if (style.label) shapes.push({ kind: "text", x: 6, y: y - 6, text: style.label, color: style.color, align: "left" });
      if (pts[0].x !== null) handle(0);
      return shapes;
    }
    case "vline": {
      const x = pts[0]?.x;
      if (x == null) return [];
      shapes.push({ kind: "line", x1: x, y1: 0, x2: x, y2: proj.height, color: style.color, width: style.width, dash });
      if (style.label) shapes.push({ kind: "text", x: x + 4, y: 12, text: style.label, color: style.color, align: "left" });
      if (pts[0].y !== null) handle(0);
      return shapes;
    }
    case "trendline":
    case "ray": {
      const [a, b] = pts;
      if (!a || !b || a.x === null || a.y === null || b.x === null || b.y === null) return [];
      let end = { x: b.x, y: b.y };
      if (drawing.type === "ray") end = extendRay(a.x, a.y, b.x, b.y, proj.width);
      shapes.push({ kind: "line", x1: a.x, y1: a.y, x2: end.x, y2: end.y, color: style.color, width: style.width, dash });
      if (style.label) shapes.push({ kind: "text", x: b.x - 4, y: b.y - 6, text: style.label, color: style.color, align: "right" });
      handle(0);
      handle(1);
      return shapes;
    }
    case "rect":
    case "hband": {
      const [a, b] = pts;
      if (!a || !b || a.y === null || b.y === null) return [];
      const full = drawing.type === "hband";
      if (!full && (a.x === null || b.x === null)) return [];
      const x1 = full ? 0 : Math.min(a.x as number, b.x as number);
      const x2 = full ? proj.width : Math.max(a.x as number, b.x as number);
      shapes.push({
        kind: "rect",
        x: x1,
        y: Math.min(a.y, b.y),
        w: x2 - x1,
        h: Math.abs(b.y - a.y),
        stroke: style.color,
        fill: style.fill === "transparent" ? `${style.color}22` : style.fill,
        width: style.width,
        dash,
      });
      if (style.label) shapes.push({ kind: "text", x: x1 + 6, y: Math.min(a.y, b.y) + 14, text: style.label, color: style.color, align: "left" });
      handle(0);
      handle(1);
      return shapes;
    }
    case "fib-lite": {
      const [a, b] = pts;
      if (!a || !b || a.x === null || b.x === null) return [];
      const left = Math.min(a.x, b.x);
      const right = proj.width; // levels extend to the right edge like TradingView
      for (const { level, price } of fibPrices(drawing.points[0], drawing.points[1])) {
        const y = proj.y(price);
        if (y === null) continue;
        shapes.push({ kind: "line", x1: left, y1: y, x2: right, y2: y, color: style.color, width: level === 0 || level === 1 ? style.width : 1, dash: level === 0 || level === 1 ? dash : [4, 3] });
        shapes.push({ kind: "text", x: left + 4, y: y - 4, text: `${level} (${formatGpPlain(price)})`, color: style.color, align: "left" });
      }
      handle(0);
      handle(1);
      return shapes;
    }
    case "text":
    case "pin": {
      const a = pts[0];
      if (!a || a.x === null || a.y === null) return [];
      shapes.push({ kind: "text", x: a.x + 6, y: a.y - 6, text: style.label || (drawing.type === "pin" ? "pin" : "text"), color: style.color, align: "left" });
      shapes.push({ kind: "handle", x: a.x, y: a.y });
      return shapes;
    }
    default:
      return [];
  }
}

/** Live readout for the session-only measure tool. */
export function buildMeasureShapes(
  a: { time: number; price: number },
  b: { time: number; price: number },
  proj: Projector,
): Shape[] {
  const ax = proj.x(a.time);
  const ay = proj.y(a.price);
  const bx = proj.x(b.time);
  const by = proj.y(b.price);
  if (ax === null || ay === null || bx === null || by === null) return [];
  const m = measure(a, b);
  const up = m.deltaPrice >= 0;
  const color = up ? "#00d68f" : "#ff4d5f";
  const bars = Math.round(Math.abs(m.seconds) / 60);
  const text = `${up ? "+" : ""}${formatGpPlain(m.deltaPrice)} gp (${m.percent.toFixed(2)}%)  ${bars >= 120 ? `${(bars / 60).toFixed(1)}h` : `${bars}m`}`;
  return [
    { kind: "rect", x: Math.min(ax, bx), y: Math.min(ay, by), w: Math.abs(bx - ax), h: Math.abs(by - ay), stroke: color, fill: `${color}22`, width: 1, dash: [4, 3] },
    { kind: "line", x1: ax, y1: ay, x2: bx, y2: by, color, width: 1, dash: [] },
    { kind: "text", x: (ax + bx) / 2, y: Math.min(ay, by) - 6, text, color: "#0b1220", align: "left", background: color },
  ];
}

const textWidth = (text: string) => text.length * 6.6 + 8;
const textExtent = (s: Extract<Shape, { kind: "text" }>) => (s.align === "right" ? [s.x - textWidth(s.text), s.x] : [s.x, s.x + textWidth(s.text)]);

/**
 * Nudges text labels apart vertically so labels of nearby lines (e.g. entry / stop / target a few
 * pixels apart) stay readable. Only text moves; lines and handles are untouched.
 */
export function declutterTexts(shapes: Shape[], minGap = 13): Shape[] {
  const idx = shapes.map((s, i) => ({ s, i })).filter((e): e is { s: Extract<Shape, { kind: "text" }>; i: number } => e.s.kind === "text");
  idx.sort((a, b) => a.s.y - b.s.y);
  const placed: Array<{ lo: number; hi: number; y: number }> = [];
  const out = [...shapes];
  for (const { s, i } of idx) {
    const [lo, hi] = textExtent(s);
    let y = s.y;
    for (let guard = 0; guard < 60; guard += 1) {
      const clash = placed.find((p) => p.lo < hi && lo < p.hi && Math.abs(p.y - y) < minGap);
      if (!clash) break;
      y = clash.y + minGap;
    }
    placed.push({ lo, hi, y });
    if (y !== s.y) out[i] = { ...s, y };
  }
  return out;
}
