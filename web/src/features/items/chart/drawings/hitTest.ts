import type { Drawing } from "@/lib/schemas/chartLayouts";
import { buildShapes, type Projector, type Shape } from "./layout";

export interface Hit {
  id: string;
  /** Index of the dragged anchor point, or null when the body was hit (move whole drawing). */
  handle: number | null;
}

export function distanceToSegment(px: number, py: number, x1: number, y1: number, x2: number, y2: number): number {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lengthSq = dx * dx + dy * dy;
  const t = lengthSq === 0 ? 0 : Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lengthSq));
  return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

function hitsShape(shape: Shape, x: number, y: number, tolerance: number): boolean {
  switch (shape.kind) {
    case "line":
      return distanceToSegment(x, y, shape.x1, shape.y1, shape.x2, shape.y2) <= tolerance;
    case "rect":
      return x >= shape.x - tolerance && x <= shape.x + shape.w + tolerance && y >= shape.y - tolerance && y <= shape.y + shape.h + tolerance;
    case "text": {
      const width = shape.text.length * 6.6 + 8;
      const left = shape.align === "right" ? shape.x - width : shape.x;
      return x >= left && x <= left + width && y >= shape.y - 13 && y <= shape.y + 4;
    }
    default:
      return false;
  }
}

/**
 * Finds the drawing under the pointer. The selected drawing's anchor handles win
 * over bodies; later (top-most) drawings win over earlier ones.
 */
export function hitTest(
  drawings: Drawing[],
  proj: Projector,
  x: number,
  y: number,
  selectedId: string | null,
  tolerance = 6,
): Hit | null {
  const selected = selectedId ? drawings.find((d) => d.id === selectedId && !d.locked) : undefined;
  if (selected) {
    const handleRadius = tolerance + 3;
    for (let i = 0; i < selected.points.length; i += 1) {
      const px = proj.x(selected.points[i].time);
      const py = proj.y(selected.points[i].price);
      if (px !== null && py !== null && Math.hypot(px - x, py - y) <= handleRadius) return { id: selected.id, handle: i };
    }
  }
  for (let i = drawings.length - 1; i >= 0; i -= 1) {
    const drawing = drawings[i];
    if (!drawing.visible) continue;
    const shapes = buildShapes(drawing, proj, false);
    if (shapes.some((shape) => hitsShape(shape, x, y, tolerance))) return { id: drawing.id, handle: null };
  }
  return null;
}
