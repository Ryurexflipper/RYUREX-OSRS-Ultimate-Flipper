import type { Drawing } from "@/lib/schemas/chartLayouts";
import type { ItemChartPoint } from "@/lib/schemas/items";
import type { DrawingsPrimitive } from "./DrawingsPrimitive";
import { hitTest } from "./hitTest";
import {
  createDrawing,
  movePoint,
  pointsRequired,
  translate,
  type DrawingAction,
  type DrawingPoint,
  type ToolId,
} from "./model";
import type { TimeAxis } from "./timeAxis";

/** The slice of the lightweight-charts API the controller needs (keeps it unit-testable). */
export interface ControllerChart {
  applyOptions(options: {
    handleScroll: boolean | { mouseWheel: boolean; pressedMouseMove: boolean; horzTouchDrag: boolean; vertTouchDrag: boolean };
    handleScale: boolean;
  }): void;
}
export interface ControllerSeries {
  coordinateToPrice(y: number): number | null;
}

export interface ControllerDeps {
  chart: ControllerChart;
  getSeries: () => ControllerSeries | null;
  primitive: DrawingsPrimitive;
  getAxis: () => TimeAxis;
  getBars: () => ItemChartPoint[];
  getDrawings: () => Drawing[];
  getTool: () => ToolId;
  getScope: () => { symbol: string; timeframe: string };
  getMagnet: () => boolean;
  getSize: () => { width: number; height: number };
  dispatch: (action: DrawingAction) => void;
  setTool: (tool: ToolId) => void;
  setSelected: (id: string | null) => void;
  getSelected: () => string | null;
  /** Ask the user for a label (text/pin tools). Returns null to cancel. */
  askLabel: (fallback: string) => string | null;
}

type Gesture =
  | { kind: "none" }
  | { kind: "draw"; tool: Exclude<ToolId, "select">; anchor: DrawingPoint; moved: boolean }
  | { kind: "drag"; id: string; handle: number | null; start: DrawingPoint; before: Drawing[]; original: Drawing; moved: boolean };

const DRAG_THRESHOLD_PX = 4;
const MAGNET_PX = 14;

export class DrawingController {
  private gesture: Gesture = { kind: "none" };
  private startPx = { x: 0, y: 0 };
  private measureDone = false;

  constructor(private readonly deps: ControllerDeps) {}

  /** Chart pan/zoom is only enabled when no tool/gesture needs the mouse. */
  syncChartInteraction(): void {
    const free = this.deps.getTool() === "select" && this.gesture.kind !== "drag";
    // Free: wheel / mouse-drag / horizontal swipe pan the chart, but a VERTICAL swipe is left to the page so
    // scrolling past the chart on a phone still works. Drawing or dragging a shape locks everything.
    this.deps.chart.applyOptions({
      handleScroll: free ? { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false } : false,
      handleScale: free,
    });
  }

  private toPoint(x: number, y: number): DrawingPoint | null {
    const logical = this.deps.primitive.coordinateToLogical(x);
    const series = this.deps.getSeries();
    if (logical === null || !series) return null;
    let price = series.coordinateToPrice(y);
    if (price === null || !(price > 0)) return null;
    const axis = this.deps.getAxis();
    let time = axis.logicalToUnix(logical);

    if (this.deps.getMagnet()) {
      const bars = this.deps.getBars();
      const bar = bars[Math.max(0, Math.min(bars.length - 1, Math.round(logical)))];
      const proj = this.deps.primitive.projector(this.deps.getSize().width, this.deps.getSize().height);
      if (bar && proj && logical >= -0.5 && logical <= bars.length - 0.5) {
        const lo = Number(bar.avg_low || 0);
        const hi = Number(bar.avg_high || 0);
        const candidates = [lo, hi, lo > 0 && hi > 0 ? (lo + hi) / 2 : 0].filter((v) => v > 0);
        let best: number | null = null;
        let bestDist = MAGNET_PX;
        for (const candidate of candidates) {
          const cy = proj.y(candidate);
          if (cy !== null && Math.abs(cy - y) < bestDist) {
            bestDist = Math.abs(cy - y);
            best = candidate;
          }
        }
        if (best !== null) price = best;
        time = bar.timestamp;
      }
    }
    return { time: Math.max(1, Math.round(time)), price };
  }

  onPointerDown(x: number, y: number): boolean {
    const tool = this.deps.getTool();
    const point = this.toPoint(x, y);
    this.startPx = { x, y };

    if (tool === "select") {
      const { width, height } = this.deps.getSize();
      const proj = this.deps.primitive.projector(width, height);
      const drawings = this.deps.getDrawings();
      const hit = proj ? hitTest(drawings, proj, x, y, this.deps.getSelected()) : null;
      if (!hit || !point) {
        this.deps.setSelected(null);
        this.deps.primitive.setSelected(null);
        return false;
      }
      this.deps.setSelected(hit.id);
      this.deps.primitive.setSelected(hit.id);
      const original = drawings.find((d) => d.id === hit.id)!;
      if (original.locked) return true;
      this.gesture = { kind: "drag", id: hit.id, handle: hit.handle, start: point, before: drawings, original, moved: false };
      this.syncChartInteraction();
      return true;
    }

    if (!point) return true;

    if (this.gesture.kind === "draw") {
      // Second click of a click-click draw.
      this.finishDraw(point);
      return true;
    }

    if (tool === "measure") {
      this.measureDone = false;
      this.deps.primitive.setMeasure(point, point);
      this.gesture = { kind: "draw", tool, anchor: point, moved: false };
      return true;
    }

    const type = tool;
    if (pointsRequired(type) === 1) {
      const needsLabel = type === "text" || type === "pin";
      const label = needsLabel ? this.deps.askLabel(type === "pin" ? "pin" : "Note") : "";
      if (needsLabel && label === null) return true;
      const drawing = createDrawing(type, [point], this.deps.getScope(), label ? { label } : {});
      this.deps.dispatch({ type: "add", item: drawing });
      this.deps.setSelected(drawing.id);
      this.deps.primitive.setSelected(drawing.id);
      this.deps.setTool("select");
      return true;
    }

    this.gesture = { kind: "draw", tool: type, anchor: point, moved: false };
    this.deps.primitive.setDraft(createDrawing(type, [point, point], this.deps.getScope()));
    return true;
  }

  onPointerMove(x: number, y: number): void {
    const g = this.gesture;
    if (g.kind === "none") return;
    const point = this.toPoint(x, y);
    if (!point) return;
    const moved = Math.hypot(x - this.startPx.x, y - this.startPx.y) > DRAG_THRESHOLD_PX;

    if (g.kind === "draw") {
      this.gesture = { ...g, moved: g.moved || moved };
      if (g.tool === "measure") this.deps.primitive.setMeasure(g.anchor, point);
      else this.deps.primitive.setDraft(createDrawing(g.tool, [g.anchor, point], this.deps.getScope()));
      return;
    }

    if (!moved && !g.moved) return;
    const next =
      g.handle !== null
        ? movePoint(g.original, g.handle, point)
        : translate(g.original, point.time - g.start.time, point.price - g.start.price);
    this.gesture = { ...g, moved: true };
    this.deps.dispatch({ type: "preview", item: next });
  }

  onPointerUp(x: number, y: number): void {
    const g = this.gesture;
    if (g.kind === "drag") {
      if (g.moved) this.deps.dispatch({ type: "checkpoint", before: g.before });
      this.gesture = { kind: "none" };
      this.syncChartInteraction();
      return;
    }
    if (g.kind === "draw" && g.moved) {
      const point = this.toPoint(x, y);
      if (point) this.finishDraw(point);
    }
  }

  private finishDraw(end: DrawingPoint): void {
    const g = this.gesture;
    if (g.kind !== "draw") return;
    this.gesture = { kind: "none" };
    if (g.tool === "measure") {
      this.measureDone = true;
      this.deps.primitive.setMeasure(g.anchor, end);
      return;
    }
    this.deps.primitive.setDraft(null);
    if (end.time === g.anchor.time && end.price === g.anchor.price) return;
    const drawing = createDrawing(g.tool, [g.anchor, end], this.deps.getScope());
    this.deps.dispatch({ type: "add", item: drawing });
    this.deps.setSelected(drawing.id);
    this.deps.primitive.setSelected(drawing.id);
    this.deps.setTool("select");
  }

  /** Returns true when the key was handled (so the page should preventDefault). */
  onKeyDown(event: { key: string; ctrlKey?: boolean; metaKey?: boolean; shiftKey?: boolean }): boolean {
    const mod = Boolean(event.ctrlKey || event.metaKey);
    const key = event.key.toLowerCase();
    if (key === "escape") {
      this.cancel();
      return true;
    }
    if ((key === "delete" || key === "backspace") && this.deps.getSelected()) {
      this.deps.dispatch({ type: "remove", id: this.deps.getSelected()! });
      this.deps.setSelected(null);
      this.deps.primitive.setSelected(null);
      return true;
    }
    if (mod && key === "z") {
      this.deps.dispatch({ type: event.shiftKey ? "redo" : "undo" });
      return true;
    }
    if (mod && key === "y") {
      this.deps.dispatch({ type: "redo" });
      return true;
    }
    return false;
  }

  /** Abort any in-progress gesture, clear the measure readout and return to the select tool. */
  cancel(): void {
    this.gesture = { kind: "none" };
    this.measureDone = false;
    this.deps.primitive.setDraft(null);
    this.deps.primitive.setMeasure(null, null);
    this.deps.setSelected(null);
    this.deps.primitive.setSelected(null);
    this.deps.setTool("select");
    this.syncChartInteraction();
  }

  /** True once a measure has been completed and is still showing. */
  get hasFinishedMeasure(): boolean {
    return this.measureDone;
  }
}
