import type { Drawing, DrawingType } from "@/lib/schemas/chartLayouts";
import { geTax } from "@/lib/geTax";

export type DrawingPoint = Drawing["points"][number];
export type DrawingStyle = Drawing["style"];

/** Tools the toolbar offers. "measure" is session-only (backend has no type for it). */
export type ToolId = "select" | "hline" | "vline" | "trendline" | "ray" | "rect" | "fib-lite" | "hband" | "text" | "pin" | "measure";

export const DEFAULT_STYLE: DrawingStyle = { color: "#4da3ff", width: 2, dash: "solid", fill: "transparent", label: "" };

/** Standard retracement levels used by the fib tool. */
export const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1] as const;

const POINTS_REQUIRED: Record<DrawingType, number> = {
  trendline: 2,
  ray: 2,
  rect: 2,
  "fib-lite": 2,
  hband: 2,
  hline: 1,
  vline: 1,
  text: 1,
  pin: 1,
  "vwap-anchor": 1,
};

export function pointsRequired(type: DrawingType): number {
  return POINTS_REQUIRED[type];
}

let idCounter = 0;
export function newDrawingId(): string {
  idCounter += 1;
  return `d-${Date.now().toString(36)}-${idCounter.toString(36)}`;
}

const MAX_UNIX = 4_102_444_800;
const MAX_PRICE = 1_000_000_000_000;

/** Clamp into the ranges the backend accepts (time 1..4102444800, price > 0). */
export function sanitizePoint(point: DrawingPoint): DrawingPoint {
  const time = Math.min(MAX_UNIX, Math.max(1, Math.round(point.time)));
  const price = Math.min(MAX_PRICE, Math.max(0.01, point.price));
  return { time, price };
}

export function createDrawing(
  type: DrawingType,
  points: DrawingPoint[],
  scope: { symbol: string; timeframe: string },
  style: Partial<DrawingStyle> = {},
): Drawing {
  if (points.length < pointsRequired(type)) {
    throw new Error(`${type} needs ${pointsRequired(type)} point(s)`);
  }
  return {
    id: newDrawingId(),
    type,
    points: points.slice(0, pointsRequired(type)).map(sanitizePoint),
    style: { ...DEFAULT_STYLE, ...style },
    locked: false,
    visible: true,
    symbol: scope.symbol,
    timeframe: scope.timeframe,
  };
}

export function movePoint(drawing: Drawing, index: number, to: DrawingPoint): Drawing {
  if (drawing.locked || index < 0 || index >= drawing.points.length) return drawing;
  const points = drawing.points.map((p, i) => (i === index ? sanitizePoint(to) : p));
  return { ...drawing, points };
}

export function translate(drawing: Drawing, deltaTime: number, deltaPrice: number): Drawing {
  if (drawing.locked) return drawing;
  return { ...drawing, points: drawing.points.map((p) => sanitizePoint({ time: p.time + deltaTime, price: p.price + deltaPrice })) };
}

export function fibPrices(a: DrawingPoint, b: DrawingPoint): Array<{ level: number; price: number }> {
  const range = b.price - a.price;
  return FIB_LEVELS.map((level) => ({ level, price: b.price - range * level }));
}

export function measure(a: DrawingPoint, b: DrawingPoint) {
  const deltaPrice = b.price - a.price;
  return {
    deltaPrice,
    percent: a.price > 0 ? (deltaPrice / a.price) * 100 : 0,
    seconds: b.time - a.time,
  };
}

export { geTax };

/** Net profit per unit of buying at `buy` and selling at `sell` after tax. */
export function netMargin(buy: number, sell: number): number {
  return sell - geTax(sell) - buy;
}

// ---------------------------------------------------------------- undo/redo

export interface DrawingState {
  items: Drawing[];
  past: Drawing[][];
  future: Drawing[][];
}

export type DrawingAction =
  | { type: "load"; items: Drawing[] }
  | { type: "add"; item: Drawing }
  | { type: "update"; item: Drawing }
  /** Like update but without pushing history (used while dragging; commit with "checkpoint"). */
  | { type: "preview"; item: Drawing }
  | { type: "checkpoint"; before: Drawing[] }
  | { type: "remove"; id: string }
  /** Add/replace many drawings as ONE undo step; `removePrefix` first drops every drawing whose id starts with it. */
  | { type: "upsertMany"; items: Drawing[]; removePrefix?: string }
  | { type: "removePrefix"; prefix: string }
  | { type: "clear" }
  | { type: "undo" }
  | { type: "redo" };

const HISTORY_LIMIT = 100;

export const initialDrawingState: DrawingState = { items: [], past: [], future: [] };

function push(state: DrawingState, items: Drawing[]): DrawingState {
  return { items, past: [...state.past, state.items].slice(-HISTORY_LIMIT), future: [] };
}

export function drawingReducer(state: DrawingState, action: DrawingAction): DrawingState {
  switch (action.type) {
    case "load":
      return { items: action.items, past: [], future: [] };
    case "add":
      return push(state, [...state.items, action.item]);
    case "update":
      return push(state, state.items.map((d) => (d.id === action.item.id ? action.item : d)));
    case "preview":
      return { ...state, items: state.items.map((d) => (d.id === action.item.id ? action.item : d)) };
    case "checkpoint":
      return { items: state.items, past: [...state.past, action.before].slice(-HISTORY_LIMIT), future: [] };
    case "remove":
      return state.items.some((d) => d.id === action.id) ? push(state, state.items.filter((d) => d.id !== action.id)) : state;
    case "upsertMany": {
      let items = action.removePrefix ? state.items.filter((d) => !d.id.startsWith(action.removePrefix!)) : [...state.items];
      for (const item of action.items) {
        const at = items.findIndex((d) => d.id === item.id);
        if (at >= 0) items = items.map((d, i) => (i === at ? item : d));
        else items = [...items, item];
      }
      return push(state, items);
    }
    case "removePrefix": {
      const items = state.items.filter((d) => !d.id.startsWith(action.prefix));
      return items.length === state.items.length ? state : push(state, items);
    }
    case "clear":
      return state.items.length ? push(state, []) : state;
    case "undo": {
      if (!state.past.length) return state;
      const previous = state.past[state.past.length - 1];
      return { items: previous, past: state.past.slice(0, -1), future: [state.items, ...state.future] };
    }
    case "redo": {
      if (!state.future.length) return state;
      const [next, ...rest] = state.future;
      return { items: next, past: [...state.past, state.items], future: rest };
    }
    default:
      return state;
  }
}
