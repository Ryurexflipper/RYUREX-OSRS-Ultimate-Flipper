"use client";

import { ItemIconImg } from "@/components/shared/ItemIconImg";
import Link from "next/link";
import { ArrowLeftRight } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { itemHref } from "@/components/shared/ItemLink";
import { useLivePrices } from "@/features/live-prices/useLivePrices";
import { cn } from "@/lib/utils/cn";
import { useTickerSpeed } from "@/lib/tickerSpeed";
import { formatGP } from "@/lib/utils/format";
import { pickDipItems, pickTickerItems, TICKER_ROTATION_SEC, type DipItem, type TickerItem } from "./tickerPicks";

/** Same centred column as the page content (see Shell), so the strip lines up with everything below it. */
const TICKER_FRAME = "mx-auto w-full max-w-[calc(var(--page-maxw)*var(--container-scale))] px-[var(--gutter)] pt-3";

const GRADE_STYLES: Record<string, string> = {
  S: "border-[#d7b900] bg-[rgba(215,185,0,0.12)] text-[#d7b900]",
  A: "border-ok bg-[rgba(0,210,110,0.1)] text-ok",
  B: "border-accent bg-[rgba(77,163,255,0.12)] text-accent",
};

function TickerChip({ item }: { item: TickerItem }) {
  return (
    <Link
      href={itemHref(item.name)}
      className="mx-1.5 inline-flex h-8 shrink-0 items-center gap-2 rounded-full border border-border bg-panel2/70 px-3 text-xs transition hover:border-accent"
      title={`${item.name}: buy ${item.buy.toLocaleString()} gp, sell ${item.sell.toLocaleString()} gp, +${item.netProfit.toLocaleString()} gp after tax (${item.roiPct.toFixed(1)}% ROI), quality ${item.grade} (${item.score}/100)`}
    >
      <ItemIconImg itemId={item.itemId} size={20} className="image-render-pixel h-5 w-5 shrink-0 object-contain" />
      <span className="max-w-[11rem] truncate font-semibold text-rytext">{item.name}</span>
      <span className="mono text-muted">
        {formatGP(item.buy)} <span aria-hidden>→</span> {formatGP(item.sell)}
      </span>
      <span className="mono font-semibold text-ok">+{formatGP(item.netProfit)}</span>
      <span className={cn("inline-flex h-5 w-6 items-center justify-center rounded border text-[10px] font-bold", GRADE_STYLES[item.grade] ?? "border-border text-muted")}>
        {item.grade}
      </span>
    </Link>
  );
}

function DipChip({ item }: { item: DipItem }) {
  return (
    <Link
      href={itemHref(item.name)}
      className="mx-1.5 inline-flex h-8 shrink-0 items-center gap-2 rounded-full border border-border bg-panel2/70 px-3 text-xs transition hover:border-bad/60"
      title={`${item.name}: buy ${item.buy.toLocaleString()} gp now, ${item.dropPct.toFixed(1)}% below its 24h average of ${Math.round(item.avgMid).toLocaleString()} gp, sells at ${item.sell.toLocaleString()} gp (${item.netProfit >= 0 ? "+" : ""}${item.netProfit.toLocaleString()} gp after tax)`}
    >
      <ItemIconImg itemId={item.itemId} size={20} className="image-render-pixel h-5 w-5 shrink-0 object-contain" />
      <span className="max-w-[11rem] truncate font-semibold text-rytext">{item.name}</span>
      <span className="mono text-rytext">{formatGP(item.buy)}</span>
      <span className="mono font-semibold text-bad">▼ {item.dropPct.toFixed(1)}%</span>
      <span className="mono text-muted">avg {formatGP(item.avgMid)}</span>
    </Link>
  );
}

/** One scrolling strip: two identical halves so the loop is seamless; `reverse` makes it slide right instead of left. */
function TickerStrip<T extends { itemId: number }>({
  items,
  label,
  testId,
  reverse = false,
  render,
}: {
  items: T[];
  label: string;
  testId: string;
  reverse?: boolean;
  render: (item: T) => React.ReactNode;
}) {
  // Constant speed: duration = width of one half / pixels per second, so both strips move at the same pace
  // no matter how many items or how wide the chips are. The speed is the user's Theme setting.
  const speed = useTickerSpeed();
  const halfRef = useRef<HTMLDivElement | null>(null);
  const [halfWidth, setHalfWidth] = useState(0);
  useEffect(() => {
    const el = halfRef.current;
    if (!el) return undefined;
    const measure = () => setHalfWidth(el.getBoundingClientRect().width);
    measure();
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [items]);
  // Until measured, estimate from the item count (about 300px per chip) so the first paint already moves.
  const width = halfWidth > 0 ? halfWidth : items.length * 300;
  const duration = Math.max(5, Math.round((width / speed) * 10) / 10);
  return (
    <div
      className="ticker group relative h-11 min-w-0 flex-1 overflow-hidden rounded-xl border border-border bg-panel/40 [mask-image:linear-gradient(to_right,transparent,#000_3%,#000_97%,transparent)]"
      role="region"
      aria-label={label}
      data-testid={testId}
    >
      <div className={cn("ticker-track flex h-full w-max items-center", reverse && "ticker-track-reverse")} style={{ animationDuration: `${duration}s` }}>
        {[0, 1].map((copy) => (
          <div key={copy} ref={copy === 0 ? halfRef : undefined} className="flex shrink-0 items-center" aria-hidden={copy === 1 ? true : undefined}>
            {items.map((item) => (
              <span key={`${copy}-${item.itemId}`} className="contents">{render(item)}</span>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

/** Sits between the two strips so they read as separate feeds: a divider line with a small badge, vertical on wide screens. */
function TickerDivider() {
  return (
    <div className="flex shrink-0 items-center justify-center md:w-9 md:flex-col" role="separator" aria-orientation="vertical" data-testid="ticker-divider">
      <span aria-hidden className="h-px flex-1 bg-gradient-to-r from-transparent via-border to-border md:h-auto md:w-px md:bg-gradient-to-b md:from-transparent md:via-border md:to-border" />
      <span aria-hidden className="mx-2 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-border bg-panel text-muted md:mx-0 md:my-2" title="Profit picks scroll left, price drops scroll right">
        <ArrowLeftRight size={12} />
      </span>
      <span aria-hidden className="h-px flex-1 bg-gradient-to-l from-transparent via-border to-border md:h-auto md:w-px md:bg-gradient-to-t md:from-transparent md:via-border md:to-border" />
    </div>
  );
}

/**
 * Scrolling market strips under the toolbar, side by side on one row: liquid, decent-quality items with good
 * profit (scrolls left), and items trading well under their 24h average that are worth a look to buy low
 * (scrolls right). Each chip links to its item page. The profit picks reshuffle every few minutes from the live
 * feed; the dips follow the market directly.
 */
export function MarketTicker() {
  const { data: rows } = useLivePrices();
  const [now, setNow] = useState(() => Math.floor(Date.now() / 1000));

  useEffect(() => {
    const id = window.setInterval(() => setNow(Math.floor(Date.now() / 1000)), 30_000);
    return () => window.clearInterval(id);
  }, []);

  // Keep the chosen set stable within a rotation (no flicker on every 60s price refresh); only the numbers move.
  const bucket = Math.floor(now / TICKER_ROTATION_SEC);
  const chosenRef = useRef<{ bucket: number; ids: number[] }>({ bucket: -1, ids: [] });
  // The ref is a deliberate cache across renders (which items are on show this rotation); it never drives a render itself.
  /* eslint-disable react-hooks/refs */
  const items = useMemo(() => {
    const list = rows ?? [];
    const fresh = pickTickerItems(list, now);
    const chosen = chosenRef.current;
    if (chosen.bucket !== bucket || chosen.ids.length === 0) {
      chosenRef.current = { bucket, ids: fresh.map((item) => item.itemId) };
      return fresh;
    }
    // Same rotation: refresh the prices of the items already on show, drop any that stopped qualifying.
    const byId = new Map(pickTickerItems(list, now, 400).map((item) => [item.itemId, item]));
    const kept = chosen.ids.map((id) => byId.get(id)).filter((item): item is TickerItem => Boolean(item));
    return kept.length >= 4 ? kept : fresh;
  }, [rows, now, bucket]);
  /* eslint-enable react-hooks/refs */

  const dips = useMemo(() => pickDipItems(rows ?? [], now), [rows, now]);

  if (items.length === 0 && dips.length === 0) {
    return (
      <div className={TICKER_FRAME} aria-hidden>
        <div className="h-11 rounded-xl border border-border bg-panel/40" />
      </div>
    );
  }

  return (
    <div className={TICKER_FRAME}>
      <div className="flex flex-col items-stretch gap-2 md:flex-row">
        {items.length > 0 ? (
          <TickerStrip items={items} label="Market opportunities" testId="market-ticker" render={(item) => <TickerChip item={item} />} />
        ) : null}
        {items.length > 0 && dips.length > 0 ? <TickerDivider /> : null}
        {dips.length > 0 ? (
          <TickerStrip items={dips} label="Items dropping in price" testId="dip-ticker" reverse render={(item) => <DipChip item={item} />} />
        ) : null}
      </div>
    </div>
  );
}
