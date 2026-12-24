import type { Metadata } from "next";
import Link from "next/link";
import { Shell } from "@/components/layout/Shell";
import { ItemLink } from "@/components/shared/ItemLink";
import { ItemTagBrowser } from "@/features/items/ItemTagBrowser";
import { IndexStat, ItemMid, MarketWatchOverview } from "@/features/items/MarketWatchOverview";
import { MARKET_INDEXES } from "@/lib/market-indexes";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Market Watch",
  description: "OSRS GE market indexes — browse item categories, track the most profitable flip targets across raids, consumables, runes, and more.",
  path: "/items",
});

export default function MarketWatchPage() {
  return (
    <Shell>
      <div className="w-full py-3 text-rytext">
      <div className="mb-8">
        <h1 className="text-3xl font-extrabold tracking-tight">Market Watch</h1>
        <p className="mt-2 max-w-3xl text-sm text-muted">
          OSRS GE market indexes — curated item groups for broader discovery and trend tracking.
          Each index covers a distinct economic segment with its own supply, demand, and volatility profile.
        </p>
      </div>

      <MarketWatchOverview />

      <div className="grid gap-6 md:grid-cols-2 min-[1500px]:grid-cols-3">
        {MARKET_INDEXES.map((index) => (
          <section
            key={index.id}
            className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_8px_24px_rgba(0,0,0,0.18)]"
          >
            <div className="mb-3 flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Link href={`/dashboard?index=${encodeURIComponent(index.id)}`} className="text-base font-bold text-rytext transition hover:text-accent">
                    {index.title}
                  </Link>
                  {index.badge && (
                    <span className="rounded-full bg-[rgba(77,163,255,0.15)] px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-accent">
                      {index.badge}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs text-muted leading-relaxed">{index.description}</p>
              </div>
            </div>
            <IndexStat indexId={index.id} />
            <div className="flex flex-wrap gap-1.5">
              <Link
                href={`/dashboard?index=${encodeURIComponent(index.id)}`}
                className="rounded-lg border border-accent bg-[rgba(77,163,255,0.12)] px-2.5 py-1 text-xs font-semibold text-accent transition hover:brightness-110"
              >
                Open {index.title} in Live Prices
              </Link>
              {index.items.map((name) => (
                <ItemLink
                  key={name}
                  name={name}
                  className="rounded-lg border border-border bg-panel2 px-2.5 py-1 text-xs font-medium text-rytext transition hover:border-accent hover:bg-[rgba(77,163,255,0.08)] hover:text-accent hover:no-underline"
                >
                  {name}
                  <ItemMid indexId={index.id} name={name} />
                </ItemLink>
              ))}
            </div>
          </section>
        ))}
      </div>

      <ItemTagBrowser />
      </div>
    </Shell>
  );
}
