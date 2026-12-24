"use client";

import { useSyncExternalStore } from "react";

/** Game economy: the main game, or Hardcore Worlds (their own Grand Exchange, so their own prices). */
export type World = "main" | "hc";

/**
 * HCW master switch. Set NEXT_PUBLIC_HCW=0 at build time (see docs/14-hardcore-worlds.md) and the whole Hardcore feature
 * disappears: no switch in the header, every call stays on the main game, saved choices are ignored.
 */
export const HCW_ENABLED = process.env.NEXT_PUBLIC_HCW !== "0";

export const WORLD_STORAGE_KEY = "ryurex_world";
const WORLD_PARAM = "world";

export function parseWorld(value: unknown): World {
  if (!HCW_ENABLED) return "main";
  const v = String(value ?? "").trim().toLowerCase();
  return v === "hc" || v === "hcw" || v === "hardcore" ? "hc" : "main";
}

/** "?world=hc" style query for a world, empty for the main game so existing URLs and caches stay unchanged. */
export function worldQuery(world: World): string {
  return world === "hc" ? `${WORLD_PARAM}=hc` : "";
}

/** Add the world to a path that may already have a query string. Main game paths are returned untouched. */
export function withWorld(path: string, world: World): string {
  if (world !== "hc" || !HCW_ENABLED) return path;
  const hash = path.indexOf("#");
  const base = hash >= 0 ? path.slice(0, hash) : path;
  const tail = hash >= 0 ? path.slice(hash) : "";
  if (new RegExp(`[?&]${WORLD_PARAM}=`).test(base)) return path;
  return `${base}${base.includes("?") ? "&" : "?"}${worldQuery(world)}${tail}`;
}

function safeStorage(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.localStorage : null;
  } catch {
    return null;
  }
}

/** The URL wins (so a shared link opens in the right economy), then what this browser last chose. */
export function readWorld(): World {
  if (typeof window === "undefined") return "main";
  const fromUrl = new URLSearchParams(window.location.search).get(WORLD_PARAM);
  if (fromUrl !== null) return parseWorld(fromUrl);
  return parseWorld(safeStorage()?.getItem(WORLD_STORAGE_KEY));
}

const listeners = new Set<() => void>();
let current: World | null = null;

function snapshot(): World {
  if (current === null) current = readWorld();
  return current;
}

export function setWorld(world: World): void {
  current = world;
  try {
    safeStorage()?.setItem(WORLD_STORAGE_KEY, world);
  } catch {
    // private mode: the choice just lasts for this page
  }
  if (typeof window !== "undefined") {
    // keep the address bar shareable: ?world=hc for Hardcore, nothing for the main game
    const url = new URL(window.location.href);
    if (world === "hc") url.searchParams.set(WORLD_PARAM, "hc");
    else url.searchParams.delete(WORLD_PARAM);
    window.history.replaceState(window.history.state, "", url.toString());
  }
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Test helper: forget the in-memory choice so the next read comes from the URL/storage again. */
export function resetWorldForTests(): void {
  current = null;
}

/** The world the visitor picked. Renders "main" on the server, then switches on the client after hydration. */
export function useWorld(): World {
  return useSyncExternalStore(subscribe, snapshot, () => "main");
}
