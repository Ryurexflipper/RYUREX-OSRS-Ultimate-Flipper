"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";

/**
 * Mounted once in the root layout. Attaches a drag handle to the right edge of every <th> inside every
 * <table> on the page (including tables added later), so any column can be resized.
 * Widths persist per table in localStorage ("ryurex-colw:<table id>").
 * Table id: data-table-id attribute if present, else "<pathname>#<table index>".
 * Opt out per table with data-no-resize.
 */
export const MIN_COL_WIDTH = 48;
export const KEY_STEP = 16;
export const STORAGE_PREFIX = "ryurex-colw:";
const HANDLE_ATTR = "data-col-resize-handle";

type Widths = Record<string, number>;

function loadWidths(id: string): Widths {
  try {
    const raw = window.localStorage.getItem(STORAGE_PREFIX + id);
    const parsed = raw ? (JSON.parse(raw) as unknown) : null;
    if (parsed && typeof parsed === "object") {
      const out: Widths = {};
      for (const [k, v] of Object.entries(parsed as Record<string, unknown>)) {
        if (typeof v === "number" && Number.isFinite(v) && v >= MIN_COL_WIDTH) out[k] = v;
      }
      return out;
    }
  } catch {
    /* ignore */
  }
  return {};
}

function saveWidths(id: string, widths: Widths) {
  try {
    if (Object.keys(widths).length === 0) window.localStorage.removeItem(STORAGE_PREFIX + id);
    else window.localStorage.setItem(STORAGE_PREFIX + id, JSON.stringify(widths));
  } catch {
    /* ignore */
  }
}

function tableId(table: HTMLTableElement, pathname: string): string {
  const explicit = table.getAttribute("data-table-id");
  if (explicit) return explicit;
  const all = Array.from(document.querySelectorAll("table"));
  return `${pathname}#${Math.max(0, all.indexOf(table))}`;
}

function headerCells(table: HTMLTableElement): HTMLTableCellElement[] {
  const row = table.tHead?.rows[0] ?? table.querySelector("tr");
  if (!row) return [];
  return Array.from(row.children).filter((c): c is HTMLTableCellElement => c.tagName === "TH");
}

/** Apply a width map to the table (fixed layout + explicit widths). */
function applyWidths(table: HTMLTableElement, ths: HTMLTableCellElement[], widths: Widths) {
  const keys = Object.keys(widths);
  if (keys.length === 0) {
    table.style.tableLayout = "";
    table.style.width = "";
    table.style.minWidth = "";
    ths.forEach((th) => {
      th.style.width = "";
      th.style.minWidth = "";
    });
    return;
  }
  let total = 0;
  ths.forEach((th, i) => {
    const w = widths[String(i)];
    if (w) {
      th.style.width = `${w}px`;
      th.style.minWidth = `${w}px`;
      total += w;
    } else {
      total += th.offsetWidth || MIN_COL_WIDTH;
    }
  });
  table.style.tableLayout = "fixed";
  table.style.minWidth = "0";
  table.style.width = `${Math.round(total)}px`;
}

function isStacked(table: HTMLTableElement): boolean {
  return window.getComputedStyle(table).display === "block";
}

function enhanceTable(table: HTMLTableElement, pathname: string) {
  if (table.hasAttribute("data-no-resize")) return;
  const ths = headerCells(table);
  if (ths.length === 0) return;
  const id = tableId(table, pathname);
  const state = table as HTMLTableElement & { __colw?: { id: string; widths: Widths; init: boolean } };
  if (!state.__colw || state.__colw.id !== id) {
    state.__colw = { id, widths: loadWidths(id), init: false };
  }
  const st = state.__colw;

  ths.forEach((th, index) => {
    if (th.querySelector(`[${HANDLE_ATTR}]`)) return;
    if (window.getComputedStyle(th).position === "static") th.style.position = "relative";

    const handle = document.createElement("span");
    handle.setAttribute(HANDLE_ATTR, "");
    handle.setAttribute("role", "separator");
    handle.setAttribute("aria-orientation", "vertical");
    handle.setAttribute("aria-label", `Resize column ${(th.textContent || String(index + 1)).trim()}`);
    handle.tabIndex = 0;
    handle.className = "col-resize-handle";
    handle.style.cssText =
      "position:absolute;top:0;right:0;bottom:0;width:6px;cursor:col-resize;touch-action:none;user-select:none;z-index:2;";

    const freezeAll = () => {
      // First manual resize: freeze every column at its current rendered width.
      ths.forEach((t, i) => {
        if (!st.widths[String(i)]) st.widths[String(i)] = Math.max(MIN_COL_WIDTH, Math.round(t.getBoundingClientRect().width));
      });
    };
    const setWidth = (w: number, persist: boolean) => {
      if (Object.keys(st.widths).length === 0) freezeAll();
      st.widths[String(index)] = Math.max(MIN_COL_WIDTH, Math.round(w));
      applyWidths(table, ths, st.widths);
      if (persist) saveWidths(st.id, st.widths);
    };

    handle.addEventListener("click", (e) => {
      e.stopPropagation();
      e.preventDefault();
    });
    handle.addEventListener("pointerdown", (e) => {
      if (e.button !== undefined && e.button > 0) return;
      e.stopPropagation();
      e.preventDefault();
      const startX = e.clientX;
      const startW = th.getBoundingClientRect().width || th.offsetWidth;
      try {
        handle.setPointerCapture?.(e.pointerId);
      } catch {
        /* ignore */
      }
      const move = (ev: PointerEvent) => setWidth(startW + (ev.clientX - startX), false);
      const up = () => {
        handle.removeEventListener("pointermove", move);
        handle.removeEventListener("pointerup", up);
        handle.removeEventListener("pointercancel", up);
        saveWidths(st.id, st.widths);
      };
      handle.addEventListener("pointermove", move);
      handle.addEventListener("pointerup", up);
      handle.addEventListener("pointercancel", up);
    });
    handle.addEventListener("dblclick", (e) => {
      e.stopPropagation();
      e.preventDefault();
      delete st.widths[String(index)];
      th.style.width = "";
      th.style.minWidth = "";
      // Only the auto columns remain unfixed; if none are fixed any more, drop fixed layout entirely.
      applyWidths(table, ths, st.widths);
      saveWidths(st.id, st.widths);
    });
    handle.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.stopPropagation();
      e.preventDefault();
      const current = st.widths[String(index)] ?? th.getBoundingClientRect().width ?? th.offsetWidth;
      setWidth(current + (e.key === "ArrowRight" ? KEY_STEP : -KEY_STEP), true);
    });
    th.appendChild(handle);
  });

  if (!st.init) {
    st.init = true;
    if (Object.keys(st.widths).length > 0) applyWidths(table, ths, st.widths);
  }
}

export function enhanceAllTables(root: ParentNode, pathname: string) {
  root.querySelectorAll("table").forEach((table) => {
    if (isStacked(table)) return;
    enhanceTable(table, pathname);
  });
}

export function ResizableColumns() {
  const pathname = usePathname() || "";
  useEffect(() => {
    let frame = 0;
    const run = () => {
      frame = 0;
      enhanceAllTables(document, pathname);
    };
    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(run);
    };
    run();
    const observer = new MutationObserver(schedule);
    observer.observe(document.body, { childList: true, subtree: true });
    return () => {
      observer.disconnect();
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [pathname]);
  return null;
}
