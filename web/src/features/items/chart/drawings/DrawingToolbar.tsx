"use client";

import {
  AlignJustify,
  Eraser,
  Eye,
  EyeOff,
  Magnet,
  MapPin,
  Minus,
  MousePointer2,
  MoveUpRight,
  Redo2,
  Ruler,
  SeparatorVertical,
  Square,
  StretchHorizontal,
  Trash2,
  TrendingUp,
  Type,
  Undo2,
} from "lucide-react";
import type { ComponentType } from "react";

import type { ToolId } from "./model";

const TOOLS: Array<{ id: ToolId; label: string; Icon: ComponentType<{ size?: number }> }> = [
  { id: "select", label: "Select / move (Esc)", Icon: MousePointer2 },
  { id: "hline", label: "Horizontal line", Icon: Minus },
  { id: "vline", label: "Vertical line", Icon: SeparatorVertical },
  { id: "trendline", label: "Trendline", Icon: TrendingUp },
  { id: "ray", label: "Ray", Icon: MoveUpRight },
  { id: "rect", label: "Rectangle", Icon: Square },
  { id: "hband", label: "Price band", Icon: StretchHorizontal },
  { id: "fib-lite", label: "Fib retracement", Icon: AlignJustify },
  { id: "text", label: "Text note", Icon: Type },
  { id: "pin", label: "Pin", Icon: MapPin },
  { id: "measure", label: "Measure (gp / % / time)", Icon: Ruler },
];

export interface DrawingToolbarProps {
  tool: ToolId;
  onTool: (tool: ToolId) => void;
  magnet: boolean;
  onMagnet: () => void;
  hidden: boolean;
  onHidden: () => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  hasSelection: boolean;
  onDeleteSelected: () => void;
  hasDrawings: boolean;
  onClear: () => void;
}

const base = "flex h-10 w-10 items-center justify-center sm:h-8 sm:w-8 rounded-md border transition disabled:cursor-not-allowed disabled:opacity-40";
const cls = (active: boolean) =>
  `${base} ${active ? "border-accent bg-accent/15 text-rytext" : "border-border text-muted hover:text-rytext"}`;

export function DrawingToolbar(props: DrawingToolbarProps) {
  return (
    <div role="toolbar" aria-label="Drawing tools" aria-orientation="vertical" className="grid grid-cols-6 gap-1 sm:w-[72px] sm:shrink-0 sm:grid-cols-2 sm:content-start">
      {TOOLS.map(({ id, label, Icon }) => (
        <button key={id} type="button" title={label} aria-label={label} aria-pressed={props.tool === id} className={cls(props.tool === id)} onClick={() => props.onTool(id)}>
          <Icon size={16} />
        </button>
      ))}
      <span className="col-span-full my-0.5 hidden h-px bg-border sm:block" aria-hidden />
      <button type="button" title="Magnet: snap to buy / sell / mid" aria-label="Magnet" aria-pressed={props.magnet} className={cls(props.magnet)} onClick={props.onMagnet}>
        <Magnet size={16} />
      </button>
      <button type="button" title={props.hidden ? "Show drawings" : "Hide drawings"} aria-label={props.hidden ? "Show drawings" : "Hide drawings"} aria-pressed={props.hidden} className={cls(props.hidden)} onClick={props.onHidden}>
        {props.hidden ? <EyeOff size={16} /> : <Eye size={16} />}
      </button>
      <button type="button" title="Undo (Ctrl+Z)" aria-label="Undo" disabled={!props.canUndo} className={cls(false)} onClick={props.onUndo}>
        <Undo2 size={16} />
      </button>
      <button type="button" title="Redo (Ctrl+Y)" aria-label="Redo" disabled={!props.canRedo} className={cls(false)} onClick={props.onRedo}>
        <Redo2 size={16} />
      </button>
      <button type="button" title="Delete selected (Del)" aria-label="Delete selected" disabled={!props.hasSelection} className={cls(false)} onClick={props.onDeleteSelected}>
        <Trash2 size={16} />
      </button>
      <button type="button" title="Remove all drawings" aria-label="Remove all drawings" disabled={!props.hasDrawings} className={cls(false)} onClick={props.onClear}>
        <Eraser size={16} />
      </button>
    </div>
  );
}
