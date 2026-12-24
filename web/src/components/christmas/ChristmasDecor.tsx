"use client";

import { Snowflake } from "lucide-react";
import { useEffect, useState } from "react";

import { CHRISTMAS_SNOW_KEY } from "@/lib/christmasTheme";

/*
 * Everything here is always in the page and shown by CSS only while html[data-theme="christmas"] is set
 * (styles/christmas.css). That keeps the server HTML the same for every theme, and other themes load none of the pictures.
 */

type Bulb = { x: number; y: number; color: string };

function Bulbs({ bulbs }: { bulbs: Bulb[] }) {
  return bulbs.map(({ x, y, color }) => (
    <g key={x}>
      <rect x={x - 6} y={y - 2} width="12" height="16" fill={color} opacity=".22" />
      <rect x={x - 2} y={y - 4} width="4" height="4" fill="#050d0a" />
      <rect x={x - 4} y={y} width="8" height="12" fill={color} />
      <rect x={x - 2} y={y + 2} width="2" height="4" fill="#fff" />
    </g>
  ));
}

const WIRE = [[0, 0, 12], [12, 4, 20], [32, 8, 24], [56, 12, 48], [104, 8, 24], [128, 4, 20], [148, 0, 12]];

/** The string of lights under the toolbar. */
export function ChristmasLights() {
  return (
    <svg aria-hidden="true" data-testid="christmas-lights" className="christmas-only block" width="100%" height="36" shapeRendering="crispEdges">
      <defs>
        <pattern id="christmas-lights-a" width="160" height="36" patternUnits="userSpaceOnUse">
          {WIRE.map(([x, y, width]) => (
            <rect key={x} x={x} y={y} width={width} height="2" fill="#5e8a74" />
          ))}
          <Bulbs bulbs={[{ x: 20, y: 8, color: "#ff3b45" }, { x: 100, y: 16, color: "#3dff9a" }]} />
        </pattern>
        <pattern id="christmas-lights-b" width="160" height="36" patternUnits="userSpaceOnUse">
          <Bulbs bulbs={[{ x: 60, y: 16, color: "#ffe94a" }, { x: 140, y: 8, color: "#6fd0ff" }]} />
        </pattern>
      </defs>
      <rect className="christmas-twinkle" width="100%" height="36" fill="url(#christmas-lights-a)" />
      <rect className="christmas-twinkle christmas-twinkle-late" width="100%" height="36" fill="url(#christmas-lights-b)" />
    </svg>
  );
}

/** Santa hat over the round toolbar logo; it lies on top of the 1024 x 1024 mascot picture. */
export function SantaHat() {
  return (
    <svg aria-hidden="true" viewBox="0 0 1024 1024" className="christmas-only pointer-events-none absolute inset-0 h-full w-full">
      <path d="M398 296C420 180 500 92 600 96C690 100 742 170 752 262C716 214 680 196 646 204C640 236 634 266 630 296Z" fill="#c8242f" />
      <path d="M600 96C690 100 742 170 752 262C716 214 680 196 646 204C650 166 636 126 600 96Z" fill="#8f1620" />
      <circle cx="754" cy="284" r="42" fill="#fff" />
      <rect x="368" y="270" width="290" height="68" rx="34" fill="#fff" />
    </svg>
  );
}

/** Snow along the top edge of a panel. The panel needs position: relative. */
export function SnowCap() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 1400 30"
      preserveAspectRatio="none"
      className="christmas-only pointer-events-none absolute -left-0.5 -top-[13px] z-[2] h-[30px] w-[calc(100%+4px)]"
    >
      <path
        d="M6 16Q10 3 60 6Q220 0 420 6T820 4T1180 6T1350 5Q1394 4 1394 17Q1380 26 1352 17Q1310 12 1286 20Q1262 30 1236 18Q1120 10 1030 16Q1004 27 978 16Q800 12 640 15Q610 24 586 16Q500 11 400 16Q376 30 350 18Q250 10 150 16Q124 28 98 17Q50 12 32 22Q12 26 6 16Z"
        fill="#f1f7f5"
      />
    </svg>
  );
}

/** The same snow along the top of every page; hidden by CSS where a panel already has its own (the dashboard). */
export function PageSnow() {
  return (
    <div data-testid="page-snow" className="christmas-only christmas-page-snow relative h-1">
      <SnowCap />
    </div>
  );
}

/** Turns the falling snow and coins on the dashboard banner on or off; remembered on this device. */
export function SnowToggle() {
  const [snow, setSnow] = useState(true);
  useEffect(() => {
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- hydrate from localStorage after mount so the first client render matches the SSR HTML
      if (window.localStorage.getItem(CHRISTMAS_SNOW_KEY) === "0") setSnow(false);
    } catch {
      // ignore storage errors
    }
  }, []);

  function toggle() {
    const next = !snow;
    setSnow(next);
    if (next) delete document.documentElement.dataset.snow;
    else document.documentElement.dataset.snow = "off";
    try {
      window.localStorage.setItem(CHRISTMAS_SNOW_KEY, next ? "1" : "0");
    } catch {
      // ignore storage errors
    }
  }

  const label = snow ? "Snow on" : "Snow off";
  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={snow}
      aria-label="Falling snow"
      title={label}
      className="christmas-only inline-flex h-9 w-9 items-center justify-center gap-1 rounded-lg border border-border bg-panel text-[11px] text-muted transition-colors hover:text-rytext sm:h-6 sm:w-auto sm:rounded-full sm:px-2"
    >
      <Snowflake size={12} />
      {/* Icon only on narrower screens: the text would push the toolbar menu onto two lines. */}
      <span className="hidden min-[1920px]:inline">{label}</span>
    </button>
  );
}
