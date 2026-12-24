import type {
  IChartApiBase,
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  Logical,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from "lightweight-charts";

import type { Drawing } from "@/lib/schemas/chartLayouts";
import { buildMeasureShapes, buildShapes, declutterTexts, type Projector, type Shape } from "./layout";
import type { DrawingPoint } from "./model";
import type { TimeAxis } from "./timeAxis";

type DrawTarget = Parameters<IPrimitivePaneRenderer["draw"]>[0];

export interface DrawingsPrimitiveOptions {
  getAxis: () => TimeAxis;
}

/**
 * One primitive that renders every drawing for the item chart. Attach it to the
 * primary price series; call setDrawings()/setSelected()/setMeasure() to update.
 */
export class DrawingsPrimitive implements ISeriesPrimitive<Time> {
  private chart: IChartApiBase<Time> | null = null;
  private series: ISeriesApi<SeriesType, Time> | null = null;
  private requestUpdate: (() => void) | null = null;
  private drawings: Drawing[] = [];
  private draft: Drawing | null = null;
  private selectedId: string | null = null;
  private measureA: DrawingPoint | null = null;
  private measureB: DrawingPoint | null = null;
  private readonly view: IPrimitivePaneView;

  constructor(private readonly options: DrawingsPrimitiveOptions) {
    const renderer: IPrimitivePaneRenderer = { draw: (target) => this.draw(target) };
    this.view = { zOrder: () => "top", renderer: () => renderer };
  }

  attached(param: SeriesAttachedParameter<Time>): void {
    this.chart = param.chart;
    this.series = param.series;
    this.requestUpdate = param.requestUpdate;
  }

  detached(): void {
    this.chart = null;
    this.series = null;
    this.requestUpdate = null;
  }

  updateAllViews(): void {
    /* geometry is computed at draw time from the live chart coordinates */
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return [this.view];
  }

  setDrawings(drawings: Drawing[]): void {
    this.drawings = drawings;
    this.requestUpdate?.();
  }

  setDraft(draft: Drawing | null): void {
    this.draft = draft;
    this.requestUpdate?.();
  }

  setSelected(id: string | null): void {
    this.selectedId = id;
    this.requestUpdate?.();
  }

  setMeasure(a: DrawingPoint | null, b: DrawingPoint | null): void {
    this.measureA = a;
    this.measureB = b;
    this.requestUpdate?.();
  }

  /**
   * Linear logical<->pixel mapping. lightweight-charts' own logicalToCoordinate only
   * resolves whole bar indexes (fractional input collapses to 0), but bar spacing is
   * uniform, so two whole-bar anchors give us exact positions between and beyond bars.
   */
  private mapping(): { c0: number; per: number } | null {
    const { chart } = this;
    if (!chart) return null;
    const n = this.options.getAxis().length;
    if (n < 2) return null;
    const scale = chart.timeScale();
    const c0 = scale.logicalToCoordinate(0 as Logical);
    const c1 = scale.logicalToCoordinate((n - 1) as Logical);
    if (c0 === null || c1 === null) return null;
    const per = (Number(c1) - Number(c0)) / (n - 1);
    return per === 0 ? null : { c0: Number(c0), per };
  }

  /** Pixel x -> fractional bar index (null while detached / not laid out). */
  coordinateToLogical(x: number): number | null {
    const m = this.mapping();
    return m ? (x - m.c0) / m.per : null;
  }

  /** Projector for hit-testing / drawing; null while detached. */
  projector(width: number, height: number): Projector | null {
    const { series } = this;
    const m = this.mapping();
    if (!this.chart || !series || !m) return null;
    const axis = this.options.getAxis();
    return {
      width,
      height,
      x: (unix) => m.c0 + axis.unixToLogical(unix) * m.per,
      y: (price) => {
        const coordinate = series.priceToCoordinate(price);
        return coordinate === null ? null : Number(coordinate);
      },
    };
  }

  private draw(target: DrawTarget): void {
    // Media space: the projector works in CSS pixels. Bitmap space would draw at 1/ratio of the real position on any
    // display scaled above 100% (4K), while looking right at 1080p where the ratio is 1.
    target.useMediaCoordinateSpace(({ context, mediaSize }) => {
      const proj = this.projector(mediaSize.width, mediaSize.height);
      if (!proj) return;
      const shapes: Shape[] = [];
      for (const drawing of this.drawings) shapes.push(...buildShapes(drawing, proj, drawing.id === this.selectedId));
      if (this.draft) shapes.push(...buildShapes(this.draft, proj, true));
      if (this.measureA && this.measureB) shapes.push(...buildMeasureShapes(this.measureA, this.measureB, proj));
      paintShapes(context, declutterTexts(shapes));
    });
  }
}

export function paintShapes(ctx: CanvasRenderingContext2D, shapes: Shape[]): void {
  ctx.save();
  ctx.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.textBaseline = "alphabetic";
  for (const shape of shapes) {
    switch (shape.kind) {
      case "line":
        ctx.beginPath();
        ctx.setLineDash(shape.dash);
        ctx.strokeStyle = shape.color;
        ctx.lineWidth = shape.width;
        ctx.moveTo(shape.x1, shape.y1);
        ctx.lineTo(shape.x2, shape.y2);
        ctx.stroke();
        break;
      case "rect":
        ctx.fillStyle = shape.fill;
        ctx.fillRect(shape.x, shape.y, shape.w, shape.h);
        ctx.setLineDash(shape.dash);
        ctx.strokeStyle = shape.stroke;
        ctx.lineWidth = shape.width;
        ctx.strokeRect(shape.x, shape.y, shape.w, shape.h);
        break;
      case "text": {
        ctx.setLineDash([]);
        ctx.textAlign = shape.align;
        if (shape.background) {
          const w = ctx.measureText(shape.text).width + 8;
          const x = shape.align === "right" ? shape.x - w : shape.x;
          ctx.fillStyle = shape.background;
          ctx.fillRect(x, shape.y - 11, w, 15);
          ctx.fillStyle = shape.color;
          ctx.fillText(shape.text, x + 4, shape.y + 1);
        } else {
          ctx.fillStyle = shape.color;
          ctx.fillText(shape.text, shape.x, shape.y);
        }
        break;
      }
      case "handle":
        ctx.setLineDash([]);
        ctx.beginPath();
        ctx.arc(shape.x, shape.y, 4.5, 0, Math.PI * 2);
        ctx.fillStyle = "#ffffff";
        ctx.fill();
        ctx.strokeStyle = "#4da3ff";
        ctx.lineWidth = 2;
        ctx.stroke();
        break;
    }
  }
  ctx.restore();
}
