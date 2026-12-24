import type { Metadata } from "next";
import Link from "next/link";
import { Shell } from "@/components/layout/Shell";
import { METHODOLOGY_CONTENTS, MethodologyDetails } from "./MethodologyDetails";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Methodology",
  description: "How Ryurexflipper calculates profit, confidence, freshness, buy limits, chart indicators, scans, trade grades and market indexes — a plain-language explanation of every signal.",
  path: "/methodology",
});

export default function MethodologyPage() {
  return (
    <Shell>
      <div className="space-y-5">

        {/* Hero */}
        <section className="rounded-2xl border border-border bg-panel p-6">
          <h1 className="text-2xl font-extrabold tracking-tight text-rytext">How We Calculate Things</h1>
          <p className="mt-2 text-sm text-muted">
            Every number on this site comes from the{" "}
            <a
              href="https://prices.runescape.wiki/api/v1/osrs"
              target="_blank"
              rel="noopener noreferrer"
              className="text-accent underline-offset-2 hover:underline"
            >
              OSRS Wiki Prices API
            </a>
            {" "}
            (stored and processed on the server). Below is how each figure is worked out, with the formulas, so you can check them
            yourself. Where something is only an estimate, it says so.
          </p>
        </section>

        {/* Contents */}
        <nav aria-label="On this page" className="rounded-2xl border border-border bg-panel p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">Charts, scans and grades</p>
          <ul className="mt-3 flex flex-wrap gap-2 text-xs">
            {METHODOLOGY_CONTENTS.map((entry) => (
              <li key={entry.id}>
                <a href={`#${entry.id}`} className="rounded-lg border border-border bg-panel2 px-3 py-1.5 text-muted transition hover:border-accent hover:text-rytext">
                  {entry.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        {/* Tax */}
        <section className="rounded-2xl border border-border bg-panel p-6">
          <h2 className="text-lg font-bold text-rytext">GE Tax (2% of the sell price, capped at 5M)</h2>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            Jagex applies a Grand Exchange tax when you sell an item. The actual rate is{" "}
            <strong className="text-rytext">2% of the sell price, capped at 5,000,000 GP</strong>, with no tax on items
            that sell for under 50 GP.
          </p>
          <div className="mt-4 rounded-xl border border-border bg-panel2 p-4 font-mono text-xs text-muted">
            <p className="text-rytext font-semibold mb-1">Formula used in all profit fields:</p>
            <p>tax = min(floor(sell_price × 0.02), 5_000_000)</p>
            <p>profit_per_unit = sell_price − buy_price − tax</p>
          </div>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            Every profit figure shown — margin, potential profit, and estimated profit — uses this formula.
          </p>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            <strong className="text-rytext">Old school bonds</strong> pay no tax, but a bond bought on the Grand Exchange must be converted
            before you can sell it again. That costs 10% of its Grand Exchange value, so the bond&apos;s margin and trade grade count that
            fee instead of the tax.
          </p>
        </section>

        {/* Buy limit */}
        <section className="rounded-2xl border border-border bg-panel p-6">
          <h2 className="text-lg font-bold text-rytext">Buy Limits</h2>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            The GE enforces per-item buy limits every 4 hours. Ryurexflipper reads these limits from the OSRS Wiki
            and uses them to cap position size. When a potential profit figure is shown, it is bounded by{" "}
            <strong className="text-rytext">min(buy_limit, daily_volume_on_the_thinner_side)</strong> —
            i.e., we never assume you can fill more than the market can actually clear or your limit allows.
          </p>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            Items with no recorded buy limit show a dash or zero. These are typically non-tradeable or
            wiki-unlisted items and are excluded from opportunity scans.
          </p>
        </section>

        {/* Profit potential */}
        <section className="rounded-2xl border border-border bg-panel p-6">
          <h2 className="text-lg font-bold text-rytext">Potential Profit vs. Estimated Profit</h2>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-border bg-panel2 p-4 text-sm">
              <p className="font-semibold text-rytext mb-1">Potential Profit (K GP)</p>
              <p className="text-muted leading-relaxed">
                profit_per_unit × min(buy_limit, min_daily_volume) ÷ 1000. Represents the ceiling
                of what a single buy-limit window could yield if fully filled.
              </p>
            </div>
            <div className="rounded-xl border border-border bg-panel2 p-4 text-sm">
              <p className="font-semibold text-rytext mb-1">Margin (GP per unit)</p>
              <p className="text-muted leading-relaxed">
                sell_price − buy_price − tax, for a single unit. The raw per-item return before
                quantity scaling.
              </p>
            </div>
          </div>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            Neither figure guarantees you will achieve those prices — the instabuy and instasell
            values are the latest transaction ticks from the wiki feed, not guaranteed fill prices.
          </p>
        </section>

        {/* Freshness */}
        <section className="rounded-2xl border border-border bg-panel p-6">
          <h2 className="text-lg font-bold text-rytext">Data Freshness</h2>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            Price data comes from the OSRS Wiki <code className="font-mono text-xs">/latest</code> and{" "}
            <code className="font-mono text-xs">/timeseries</code> endpoints, which update approximately
            every 1 minute. The age label on each row shows how long ago the wiki last recorded a
            trade for that item, derived directly from the API timestamp.
          </p>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            Items that haven&apos;t traded in over 1 hour are flagged as stale in orange. Items over 6 hours
            are flagged as very stale in red. Opportunities surfaced by scans enforce a maximum age
            filter — by default items with no trade in the last 12 hours are excluded.
          </p>
          <div className="mt-4 grid gap-2 sm:grid-cols-3 text-xs">
            <div className="rounded-lg border border-border bg-panel2 px-3 py-2">
              <span className="text-rytext font-semibold">Fresh</span>
              <span className="ml-2 text-muted">≤ 1 h since last trade</span>
            </div>
            <div className="rounded-lg border border-border bg-panel2 px-3 py-2">
              <span className="text-[#d97706] font-semibold">Stale</span>
              <span className="ml-2 text-muted">1 – 6 h since last trade</span>
            </div>
            <div className="rounded-lg border border-border bg-panel2 px-3 py-2">
              <span className="text-bad font-semibold">Very stale</span>
              <span className="ml-2 text-muted">&gt; 6 h since last trade</span>
            </div>
          </div>
        </section>

        {/* Confidence + signals */}
        <section className="rounded-2xl border border-border bg-panel p-6">
          <h2 className="text-lg font-bold text-rytext">Confidence and Signal Language</h2>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            Where Ryurexflipper shows confidence percentages or trend labels, they come from statistical
            signals — Z-scores against rolling baselines, buy/sell volume imbalances, and
            mean-reversion indicators — not machine-learning black boxes.
          </p>
          <ul className="mt-3 space-y-2 text-sm text-muted">
            <li className="flex items-start gap-2">
              <span className="mt-0.5 text-rytext">▸</span>
              <span><strong className="text-rytext">Z-score</strong> — how many standard deviations the current price is from its rolling mean. High Z-score means the price is far from typical; a mean-reversion bet assumes it returns.</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-0.5 text-rytext">▸</span>
              <span><strong className="text-rytext">Trend labels</strong> (Bull / Bear / Side) — compare today&apos;s quotes with the 24-hour averages; the exact rule is in <a href="#trend-label" className="text-accent hover:underline underline-offset-2">Bull / Bear / Side</a> below.</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-0.5 text-rytext">▸</span>
              <span><strong className="text-rytext">Volume confidence</strong> — items with fewer than ~50 daily trades on either side are marked low-confidence regardless of spread, since thin markets are easy to misread.</span>
            </li>
          </ul>
          <p className="mt-3 text-sm text-muted leading-relaxed">
            No model here predicts the future. These signals describe past and current state; you
            decide whether the pattern is likely to continue.
          </p>
        </section>

        {/* Chart, indicators, scans, grades, indexes, analytics, slot advisor */}
        <MethodologyDetails />

        <p className="text-sm text-muted">
          Ryurexflipper is an independent fan project — not affiliated with or endorsed by Jagex.
          No guaranteed trading outcomes.
        </p>

        {/* Back links */}
        <div className="flex flex-wrap gap-3 pt-1 text-sm">
          <Link href="/dashboard" className="rounded-lg border border-border bg-panel2 px-3 py-2 text-muted transition hover:border-accent hover:text-rytext">
            ← Live Prices
          </Link>
          <Link href="/dashboard" className="rounded-lg border border-border bg-panel2 px-3 py-2 text-muted transition hover:border-accent hover:text-rytext">
            ← Dashboard
          </Link>
          <Link href="/about" className="rounded-lg border border-border bg-panel2 px-3 py-2 text-muted transition hover:border-accent hover:text-rytext">
            About Ryurexflipper
          </Link>
        </div>

      </div>
    </Shell>
  );
}
